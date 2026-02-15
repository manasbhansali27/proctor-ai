#!/usr/bin/env python3
"""
ScreenRecorder — PROCTOR.AI (fixed)
-----------------------------------
- Creates mss() inside the thread (avoids thread-local srcdc errors on Windows)
- Creates VideoWriter after obtaining monitor resolution
- Graceful stop + release
- Lightweight, no UI
"""

import threading
import time
import os
import cv2
import numpy as np
from mss import mss
import sounddevice as sd
import wave
import shutil
import subprocess

class ScreenRecorder(threading.Thread):
    def __init__(self, output_path, fps=20, use_ffmpeg=True):
        # do not initialize mss() or the writer here
        super().__init__(daemon=True)
        self.output_path = output_path
        self.fps = fps
        self._running = False
        self.use_ffmpeg = use_ffmpeg

        # these will be initialized inside run()
        self.sct = None
        self.monitor = None
        self.width = None
        self.height = None
        self.writer = None
        self._ffmpeg_proc = None
        self._ffmpeg_ok = False
        self._ffmpeg_failures = 0
        self._ffmpeg_log = os.path.splitext(output_path)[0] + "_ffmpeg.log"
        
        # Audio
        self.audio_path = os.path.splitext(output_path)[0] + ".wav"
        self.audio_fs = 44100
        self.audio_channels = 1
        self.audio_buffer = []
        self.stream = None

    def _audio_callback(self, indata, frames, time, status):
        if status:
            print(f"[ScreenRecorder] Audio status: {status}")
        self.audio_buffer.append(indata.copy())

    def _init_capture(self):
        # Create mss instance inside the thread (important on Windows)
        self.sct = mss()

        # primary monitor info
        mon = self.sct.monitors[1]
        self.width = mon["width"]
        self.height = mon["height"]
        self.monitor = {
            "top": mon["top"],
            "left": mon["left"],
            "width": self.width,
            "height": self.height
        }
        # Writer will be initialized on first frame to ensure correct dimensions
        # ffmpeg will be initialized on first frame to ensure correct dimensions
        
        # Start Audio
        try:
            self.stream = sd.InputStream(
                samplerate=self.audio_fs,
                channels=self.audio_channels,
                callback=self._audio_callback
            )
            self.stream.start()
        except Exception as e:
            print(f"[ScreenRecorder] Audio init failed: {e}")

    def _start_ffmpeg(self, w, h):
        if not self.use_ffmpeg:
            return False
        if shutil.which("ffmpeg") is None:
            print("[ScreenRecorder] ffmpeg not found on PATH, falling back to OpenCV writer")
            return False
        cmd = [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel", "error",
            "-f", "rawvideo",
            "-pix_fmt", "bgr24",
            "-s", f"{w}x{h}",
            "-r", str(self.fps),
            "-i", "-",
            "-an",
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-crf", "23",
            "-pix_fmt", "yuv420p",
            self.output_path,
        ]
        try:
            log_fh = open(self._ffmpeg_log, "ab")
            self._ffmpeg_proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=log_fh,
            )
            self._ffmpeg_ok = True
            print("[ScreenRecorder] ffmpeg writer started")
            return True
        except Exception as e:
            print(f"[ScreenRecorder] ffmpeg start failed: {e}")
            self._ffmpeg_proc = None
            self._ffmpeg_ok = False
            return False

    def _fallback_to_opencv(self, w, h):
        tried = []
        for fourcc_str in ("XVID", "MJPG", "mp4v"):
            fourcc = cv2.VideoWriter_fourcc(*fourcc_str)
            writer = cv2.VideoWriter(self.output_path, fourcc, self.fps, (w, h))
            tried.append(fourcc_str)
            if writer.isOpened():
                self.writer = writer
                print(f"[ScreenRecorder] Writer opened (codec={fourcc_str})")
                return True
            writer.release()
        print(f"[ScreenRecorder] Failed to open writer (tried: {tried})")
        return False

    def run(self):
        # Initialize capture objects here (in the thread)
        try:
            self._init_capture()
        except Exception as e:
            print("[ScreenRecorder] INIT ERROR:", e)
            print("[ScreenRecorder] Exiting thread...")
            return

        self._running = True
        frame_interval = 1.0 / float(max(1, self.fps))

        print(f"[ScreenRecorder] Started ({self.width}x{self.height}) -> {self.output_path}")

        prev = time.time()
        try:
            while self._running:
                now = time.time()
                if now - prev < frame_interval:
                    # small sleep to yield CPU
                    time.sleep(0.001)
                    continue
                prev = now

                # grab screen
                img = self.sct.grab(self.monitor)
                frame = np.array(img)
                if frame.shape[2] == 4:
                    frame = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)

                # Initialize writer on first frame to match actual grab dimensions
                if self.writer is None and self._ffmpeg_proc is None:
                    h, w = frame.shape[:2]
                    if not self._start_ffmpeg(w, h):
                        if not self._fallback_to_opencv(w, h):
                            break

                # if ffmpeg died mid-recording, fallback to OpenCV
                if self._ffmpeg_proc is not None and self._ffmpeg_proc.poll() is not None:
                    self._ffmpeg_failures += 1
                    print(f"[ScreenRecorder] ffmpeg exited (code={self._ffmpeg_proc.returncode}); falling back")
                    self._ffmpeg_proc = None
                    self._ffmpeg_ok = False
                    h, w = frame.shape[:2]
                    if not self._fallback_to_opencv(w, h):
                        break

                # write frame (ffmpeg or opencv)
                if self._ffmpeg_proc is not None and self._ffmpeg_proc.stdin:
                    try:
                        self._ffmpeg_proc.stdin.write(frame.tobytes())
                    except Exception as e:
                        print("[ScreenRecorder] FFMPEG WRITE ERROR:", e)
                        self._ffmpeg_failures += 1
                        self._ffmpeg_proc = None
                        self._ffmpeg_ok = False
                        h, w = frame.shape[:2]
                        if not self._fallback_to_opencv(w, h):
                            break
                elif self.writer is not None:
                    try:
                        self.writer.write(frame)
                    except Exception as e:
                        print("[ScreenRecorder] WRITE ERROR:", e)
                        # if writer fails, stop recording to avoid infinite noisy loop
                        break
        except Exception as e:
            print("[ScreenRecorder] ERROR:", e)

        # cleanup
        if self.stream:
            try:
                self.stream.stop()
                self.stream.close()
            except: pass
            self._save_audio()

        try:
            if self.writer is not None:
                self.writer.release()
                self.writer = None
        except Exception:
            pass
        try:
            if self._ffmpeg_proc is not None:
                try:
                    if self._ffmpeg_proc.stdin:
                        self._ffmpeg_proc.stdin.close()
                except:
                    pass
                try:
                    self._ffmpeg_proc.wait(timeout=2)
                except:
                    try:
                        self._ffmpeg_proc.terminate()
                    except:
                        pass
                self._ffmpeg_proc = None
        except:
            pass

        try:
            if self.sct is not None:
                # mss doesn't require explicit close, but delete reference
                self.sct = None
        except:
            pass

        print("[ScreenRecorder] Exiting thread.")

    def stop(self):
        self._running = False
        # writer will be released in run() cleanup
        print("[ScreenRecorder] Stopped.")

    def _save_audio(self):
        if not self.audio_buffer:
            return
        print(f"[ScreenRecorder] Saving audio -> {self.audio_path}")
        try:
            data = np.concatenate(self.audio_buffer, axis=0)
            # float32 -> int16
            data = (data * 32767).astype(np.int16)
            with wave.open(self.audio_path, 'wb') as wf:
                wf.setnchannels(self.audio_channels)
                wf.setsampwidth(2)
                wf.setframerate(self.audio_fs)
                wf.writeframes(data.tobytes())
        except Exception as e:
            print(f"[ScreenRecorder] Audio save error: {e}")
