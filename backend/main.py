#!/usr/bin/env python3
"""
main.py — merged + small writer robustness fixes
Based on your uploaded main (keeps overlay/flows). See original uploaded file. :contentReference[oaicite:3]{index=3}
"""
import argparse
import os
import cv2
import time
import json
import threading
import requests
import signal

BASE = os.path.dirname(os.path.abspath(__file__))
STOP_FILE = os.path.join(BASE, "STOP_FLAG")
SAVE_DIR = os.path.join(BASE, "recordings")
EVENTS_DIR = os.path.join(BASE, "events")
DEBUG_FRAMES_DIR = os.path.join(BASE, "debug_frames")
os.makedirs(SAVE_DIR, exist_ok=True)
os.makedirs(EVENTS_DIR, exist_ok=True)
os.makedirs(DEBUG_FRAMES_DIR, exist_ok=True)

FPS = 20
FRAME_SIZE = (1280, 720)

def now_epoch(): return int(time.time())
def ts_str(): return time.strftime("%H:%M:%S", time.localtime())
def make_name(prefix, roll): return f"{prefix}_{roll}_{now_epoch()}.mp4"

def push_event_to_server(roll, ev):
    try:
        threading.Thread(target=lambda: requests.post(
            "http://localhost:5002/push_event",
            json={"roll": roll, "event": ev},
            timeout=1
        ), daemon=True).start()
    except:
        pass

# Local modules (must exist)
from modules.gaze_detector import GazeDetector
from modules.phone_person_detector import PhonePersonDetector
from modules.lip_audio_detector import AudioWorker, LipAudioDetector
from modules.remote_monitor import RemoteMonitor
from modules.screen_monitor import ScreenMonitor
from modules.key_monitor import SystemSecurityMonitor
from utils.screen_recorder import ScreenRecorder  # keep your working version

# ---------------- Orchestrator ----------------
class Orchestrator:
    def __init__(self, roll, camera=0, debug=False):
        self.roll = str(roll)
        self.camera_index = int(camera)
        self.debug = debug

        self.cap = None
        self.writer = None
        self.screen_recorder = None

        self.gaze = None
        self.lip = None
        self.phone = None
        self.audio_worker = None

        self.remote_mon = None
        self.screen_mon = None
        self.sec_mon = None

        self.events = []
        self.session_start = None
        self.stop_event = threading.Event()
        self.save_local_events = False

        # debug frame saver counter
        self._debug_frame_count = 0

    def start_camera(self):
        print("[MAIN] Initializing webcam...")
        try:
            self.cap = cv2.VideoCapture(self.camera_index, cv2.CAP_DSHOW)
        except:
            self.cap = cv2.VideoCapture(self.camera_index)

        time.sleep(0.25)
        if not self.cap or not self.cap.isOpened():
            raise RuntimeError("Camera failed to open.")

        ok, frame = self.cap.read()
        if not ok or frame is None:
            raise RuntimeError("Camera opened but cannot read frames.")

        try:
            frame = cv2.resize(frame, FRAME_SIZE)
        except:
            pass

        out_name = make_name("webcam", self.roll)
        out_path = os.path.join(SAVE_DIR, out_name)

        # Try multiple codecs if necessary to avoid corrupted files on different machines
        tried = []
        for fourcc_str in ("mp4v", "XVID", "MJPG"):
            fourcc = cv2.VideoWriter_fourcc(*fourcc_str)
            writer = cv2.VideoWriter(out_path, fourcc, FPS, FRAME_SIZE)
            tried.append(fourcc_str)
            if writer.isOpened():
                self.writer = writer
                print(f"[MAIN] Webcam recording -> {out_path} (codec={fourcc_str})")
                break
            else:
                writer.release()
        if not self.writer:
            # fallback: try without explicit size (some OpenCV builds accept this)
            fourcc = cv2.VideoWriter_fourcc(*"mp4v")
            self.writer = cv2.VideoWriter(out_path, fourcc, FPS, FRAME_SIZE)
            if not self.writer or not self.writer.isOpened():
                raise RuntimeError(f"Failed to open VideoWriter (tried: {tried})")

    def start_detectors(self):
        print("[MAIN] Starting detectors...")
        try:
            self.gaze = GazeDetector(self.roll, debug=self.debug)
        except Exception as e:
            print("[MAIN] Gaze init failed:", e); self.gaze = None

        try:
            self.audio_worker = AudioWorker(); self.audio_worker.start()
            self.lip = LipAudioDetector(audio_worker=self.audio_worker, debug=self.debug)
        except Exception as e:
            print("[MAIN] Lip init failed:", e); self.lip = None

        try:
            self.phone = PhonePersonDetector(debug=self.debug)
        except Exception as e:
            print("[MAIN] Phone init failed:", e); self.phone = None

    def start_monitors(self):
        try:
            self.remote_mon = RemoteMonitor(self.log_event); self.remote_mon.start()
        except Exception as e:
            print("[MAIN] RemoteMon failed:", e)
        try:
            self.screen_mon = ScreenMonitor(self.log_event); self.screen_mon.start()
        except Exception as e:
            print("[MAIN] ScreenMon failed:", e)
        try:
            self.sec_mon = SystemSecurityMonitor(self.log_event); self.sec_mon.start()
        except Exception as e:
            print("[MAIN] SecMon failed:", e)

    def start_screen_recorder(self):
        out_name = make_name("screen", self.roll)
        out_path = os.path.join(SAVE_DIR, out_name)
        self.screen_recorder = ScreenRecorder(out_path, fps=FPS, use_ffmpeg=True)
        self.screen_recorder.start()
        print("[MAIN] Screen recording ->", out_path)

    def _register_signal_handlers(self):
        def _handler(signum, frame):
            try:
                if self.debug:
                    print(f"[MAIN] Signal {signum} received, stopping...")
            except:
                pass
            self.stop_event.set()
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                signal.signal(sig, _handler)
            except:
                pass

    def log_event(self, ev):
        ev2 = {"type": ev.get("type"), "source": ev.get("source"), "details": ev.get("details", {}), "timestamp": ts_str()}
        self.events.append(ev2)
        push_event_to_server(self.roll, ev2)

    # ---------------------------------------------------------------------
    # DRAW OVERLAYS (kept same)
    # ---------------------------------------------------------------------
    def draw_overlays(self, frame, gaze_out, lip_out, phone_out):
        GAZE_COLOR = (0, 255, 255)
        PERSON_COLOR = (0, 255, 0)
        PHONE_COLOR = (0, 0, 255)
        MOUTH_COLOR = (255, 200, 0)
        w = FRAME_SIZE[0]
        h = FRAME_SIZE[1]

        try:
            for op in (gaze_out.get("overlay", []) if isinstance(gaze_out, dict) else []):
                tag = op[0]
                if tag == "gaze_point":
                    _, px, py = op
                    cv2.circle(frame, (px, py), 7, GAZE_COLOR, -1)
                elif tag == "boundary_box":
                    _, x1, y1, x2, y2 = op
                    cv2.rectangle(frame, (x1, y1), (x2, y2), (70, 70, 70), 1)
                elif tag == "zone_text":
                    _, hz, vz, px, py = op
                    cv2.putText(frame, f"{hz}/{vz}", (px + 10, py - 10),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.55, GAZE_COLOR, 2)
                elif tag == "status_text":
                    _, msg = op
                    cv2.putText(frame, msg, (20, 30),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.7, GAZE_COLOR, 2)
        except Exception:
            pass

        try:
            for op in (lip_out.get("overlay", []) if isinstance(lip_out, dict) else []):
                tag = op[0]
                if tag == "audio":
                    _, cls, rms = op[:3]
                    cv2.putText(frame, f"{cls} RMS:{rms:.2f}", (20, 60),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.6, MOUTH_COLOR, 2)
        except Exception:
            pass

        try:
            for op in (phone_out.get("overlay", []) if isinstance(phone_out, dict) else []):
                tag = op[0]
                if tag == "person_box":
                    try:
                        _, x1, y1, x2, y2 = op
                        cv2.rectangle(frame, (x1, y1), (x2, y2), PERSON_COLOR, 2)
                    except:
                        pass
                elif tag == "phone_box":
                    try:
                        _, x1, y1, x2, y2 = op
                        cv2.rectangle(frame, (x1, y1), (x2, y2), PHONE_COLOR, 2)
                    except:
                        pass
        except Exception:
            pass

        try:
            cv2.putText(frame, f"Roll:{self.roll}", (w - 260, 28),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.85, (255, 255, 255), 2)
        except:
            pass

        return frame

    def run_session(self):
        self._register_signal_handlers()
        self.start_camera()
        self.start_detectors()
        self.start_monitors()
        self.start_screen_recorder()

        self.session_start = time.time()
        print("[MAIN] Session started.")

        try:
            import mediapipe as mp
            face_mesh = mp.solutions.face_mesh.FaceMesh(refine_landmarks=True, max_num_faces=1,
                                                        min_detection_confidence=0.5, min_tracking_confidence=0.5)
        except Exception as e:
            face_mesh = None
            if self.debug: print("[MAIN] mediapipe not available:", e)

        try:
            while True:
                if self.stop_event.is_set():
                    if self.debug: print("[MAIN] stop_event set, breaking loop")
                    break
                if os.path.exists(STOP_FILE):
                    if self.debug: print("[MAIN] STOP_FLAG detected, breaking loop")
                    break

                ok, frame = self.cap.read()
                if not ok or frame is None:
                    time.sleep(0.01); continue

                try:
                    frame = cv2.resize(frame, FRAME_SIZE)
                except:
                    pass

                lm_map = {}
                if face_mesh:
                    try:
                        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                        res = face_mesh.process(rgb)
                        if res and res.multi_face_landmarks:
                            h_f, w_f = frame.shape[:2]
                            for i,p in enumerate(res.multi_face_landmarks[0].landmark):
                                lm_map[i] = (int(p.x*w_f), int(p.y*h_f))
                    except Exception:
                        pass

                gaze_out = {}
                lip_out = {}
                phone_out = {}

                try:
                    if self.gaze:
                        gaze_out = self.gaze.update(frame, lm_map, time.time()-self.session_start) or {}
                except Exception as e:
                    if self.debug: print("[MAIN] gaze.update error:", e); gaze_out = {}

                try:
                    if self.lip:
                        lip_out = self.lip.update(lm_map, time.time()-self.session_start) or {}
                except Exception as e:
                    if self.debug: print("[MAIN] lip.update error:", e); lip_out = {}

                try:
                    if self.phone:
                        phone_out = self.phone.update(frame, time.time()-self.session_start) or {}
                except Exception as e:
                    if self.debug: print("[MAIN] phone.update error:", e); phone_out = {}

                if self.debug:
                    def short(x, n=200):
                        try:
                            s = json.dumps(x, default=str)
                            return s[:n] + ("" if len(s) <= n else "...")
                        except Exception:
                            try: return str(x)[:200]
                            except: return "<unserializable>"
                    print("DEBUG FRAME: gaze_out:", short(gaze_out))
                    print("DEBUG FRAME: lip_out:", short(lip_out))
                    print("DEBUG FRAME: phone_out:", short(phone_out))

                for src, out in [("gaze", gaze_out), ("audio", lip_out), ("phone", phone_out)]:
                    try:
                        evs = out.get("events") if isinstance(out, dict) else []
                        for e in evs:
                            payload = {"type": e.get("type"), "source": src, "details": e.get("details", {})}
                            self.log_event(payload)
                    except Exception:
                        pass

                final = self.draw_overlays(frame.copy(), gaze_out, lip_out, phone_out)

                # save a few debug frames
                if self.debug and self._debug_frame_count < 6:
                    try:
                        debug_fn = os.path.join(DEBUG_FRAMES_DIR, f"dbg_{self.roll}_{self._debug_frame_count}.jpg")
                        cv2.imwrite(debug_fn, final)
                        print("[DEBUG] Saved frame:", debug_fn)
                        self._debug_frame_count += 1
                    except Exception as e:
                        print("[DEBUG] failed to write debug frame:", e)

                # ensure final matches FRAME_SIZE before writing (avoids writer corruption)
                try:
                    if final is not None:
                        if (final.shape[1], final.shape[0]) != FRAME_SIZE:
                            final = cv2.resize(final, FRAME_SIZE)
                        self.writer.write(final)
                except Exception as e:
                    print("[MAIN] writer error:", e)
                    continue

        except Exception as e:
            print("[MAIN] main loop error:", e)

        finally:
            try:
                if face_mesh: face_mesh.close()
            except: pass
            self.shutdown()

    def shutdown(self):
        print("[MAIN] Shutting down...")
        try:
            if self.cap: self.cap.release()
        except: pass
        try:
            if self.writer:
                print("[MAIN] Releasing webcam writer")
                try: self.writer.release()
                except: pass
        except Exception as e:
            print("[MAIN] writer release error:", e)
        try:
            if self.audio_worker:
                self.audio_worker.stop()
        except: pass
        for mon in (self.remote_mon, self.screen_mon, self.sec_mon):
            try:
                if mon: mon.stop(); mon.join(timeout=1)
            except: pass
        try:
            if self.screen_recorder:
                self.screen_recorder.stop()
                self.screen_recorder.join(timeout=3)
        except: pass
        try:
            if os.path.exists(STOP_FILE): os.remove(STOP_FILE)
        except: pass
        if self.save_local_events:
            try:
                out_path = os.path.join(EVENTS_DIR, f"events_{self.roll}_{now_epoch()}.json")
                json.dump({"roll": self.roll, "start": self.session_start, "events": self.events},
                          open(out_path, "w"), indent=2)
                print("[MAIN] Events saved ->", out_path)
            except Exception as e:
                print("[MAIN] failed to save events:", e)
        print("[MAIN] Session closed.")

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--roll", required=True)
    p.add_argument("--camera", default=0)
    p.add_argument("--debug", action="store_true")
    args = p.parse_args()

    o = Orchestrator(args.roll, camera=args.camera, debug=args.debug)
    o.run_session()

if __name__ == "__main__":
    main()
