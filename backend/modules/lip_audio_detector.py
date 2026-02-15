#!/usr/bin/env python3
"""
modules/lip_audio_detector.py  (Option A)
Minimal proctor-friendly Lip + Audio detector.
- No mouth box drawing (text-only overlay)
- Keeps all detection logic: speaking, silent mouthing, audio_no_mouth, continuous speaking
- API unchanged: AudioWorker, LipAudioDetector
"""

import time
import math
import threading
import queue
import os
from typing import Dict, Any, List, Tuple, Optional

import numpy as np

# Try to import sounddevice; if not present, audio features will be disabled.
try:
    import sounddevice as sd
except Exception:
    sd = None

# ---------------- Config / thresholds (tuneable) ----------------
AUDIO_SAMPLE_RATE = 16000
AUDIO_CHUNK_SEC = 0.25

# RMS thresholds (linear domain, tuned conservatively)
AUDIO_RMS_SILENT = 0.0030     # below: silence
AUDIO_RMS_WHISPER_MAX = 0.010 # threshold between silent and low speech - merged into speaking
AUDIO_RMS_SPEECH_MIN = 0.018  # above: likely speech

# Spectral flatness threshold (to distinguish tonal noise vs speech)
FLATNESS_MIN = 0.35

# Lip thresholds
MOUTH_OPEN_THRESHOLD = 0.045   # mouth openness normalized by eye-distance -> moving
MIN_EYE_DIST = 1e-6

# Detection windows and cooldowns
SPEECH_CONTINUOUS_SEC = 3.0     # continuous speech -> long_speaking flag
AUDIO_ALERT_COOLDOWN = 4.0     # seconds between same audio alerts
SILENT_MOUTH_DURATION = 1.0    # seconds of mouth movement without audio to flag
AUDIO_NO_LIP_COOLDOWN = 4.0

# Keep small buffer lengths
AUDIO_HISTORY_SEC = 6.0

# Visual scaling
LOG_RMS_SCALE = True  # convert RMS to a log-like dB scale for UI

# ---------------- Utilities ----------------
def compute_rms_int16(chunk: np.ndarray) -> float:
    """Compute RMS of int16 array chunk (single-channel)."""
    arr = chunk.astype(np.float32).flatten() / 32768.0
    return float(np.sqrt(np.mean(arr**2) + 1e-12))

def compute_flatness(chunk: np.ndarray) -> float:
    arr = chunk.astype(np.float32).flatten() / 32768.0
    if len(arr) < 256:
        return 0.0
    spec = np.abs(np.fft.rfft(arr))
    g = np.exp(np.mean(np.log(spec + 1e-12)))
    a = np.mean(spec + 1e-12)
    return float(g / a)

def rms_to_db_like(rms: float) -> float:
    """Convert small RMS (0..~0.1) to a 0..1 perceptual scale using log mapping."""
    # avoid log(0)
    if rms <= 1e-8:
        return 0.0
    # map RMS to dB-ish: 20 * log10(rms)
    db = 20.0 * math.log10(rms)
    # clamp realistic range (-60 dB .. -6 dB)
    db = max(-60.0, min(db, -6.0))
    # normalize to 0..1
    return (db + 60.0) / 54.0

# ---------------- AudioWorker ----------------
class AudioWorker:
    """
    Background audio capture & soft-VAD worker.
    - start(): starts audio capture thread (non-blocking)
    - stop(): stops worker
    - recent_stats(window): returns (avg_rms, speech_frac)
    """

    def __init__(self, sample_rate=AUDIO_SAMPLE_RATE, chunk_sec=AUDIO_CHUNK_SEC):
        self.sample_rate = sample_rate
        self.chunk_sec = chunk_sec
        self.block = int(self.sample_rate * self.chunk_sec)
        self.q = queue.Queue(maxsize=128)
        self.history: List[Tuple[float, float, str]] = []  # (ts, rms, cls)
        self._run = False
        self.thread = None
        self.stream = None
        self.lock = threading.Lock()
        self.available = False

    def _soft_vad(self, chunk: np.ndarray) -> Tuple[str, float]:
        rms = compute_rms_int16(chunk)
        flat = compute_flatness(chunk)
        # Merge whisper into speaking category (W2)
        if rms > AUDIO_RMS_SPEECH_MIN:
            return "speech", rms
        elif rms > AUDIO_RMS_SILENT and flat > FLATNESS_MIN:
            # treat as low-level speech (merged)
            return "speech", rms
        else:
            return "silence", rms

    def _callback(self, indata, frames, time_info, status):
        try:
            # ensure int16
            self.q.put_nowait(np.copy(indata))
        except queue.Full:
            pass

    def start(self):
        """Start audio thread and input stream (if sounddevice available)."""
        if sd is None:
            # audio disabled
            self.available = False
            return
        if self._run:
            return
        self._run = True
        self.thread = threading.Thread(target=self._worker, daemon=True)
        self.thread.start()
        try:
            self.stream = sd.InputStream(callback=self._callback,
                                         blocksize=self.block,
                                         samplerate=self.sample_rate,
                                         channels=1, dtype='int16')
            self.stream.start()
            self.available = True
            time.sleep(0.05)
        except Exception:
            self.available = False

    def _worker(self):
        while self._run:
            try:
                chunk = self.q.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                cls, rms = self._soft_vad(chunk)
            except Exception:
                cls, rms = "silence", 0.0
            with self.lock:
                self.history.append((time.time(), float(rms), cls))
                cutoff = time.time() - AUDIO_HISTORY_SEC
                while self.history and self.history[0][0] < cutoff:
                    self.history.pop(0)

    def stop(self):
        self._run = False
        try:
            if self.stream:
                self.stream.stop()
                self.stream.close()
        except Exception:
            pass
        if self.thread:
            self.thread.join(timeout=0.5)

    def recent_stats(self, window: float = 0.4) -> Tuple[float, float]:
        """
        Return (avg_rms, speech_frac) over the last 'window' seconds.
        """
        now = time.time()
        rms_vals = []
        speech = total = 0
        with self.lock:
            for ts, rms, cls in reversed(self.history):
                if now - ts <= window:
                    total += 1
                    rms_vals.append(rms)
                    if cls == "speech":
                        speech += 1
                else:
                    break
        avg = float(np.mean(rms_vals)) if rms_vals else 0.0
        return avg, (speech / total if total else 0.0)

# ---------------- LipAudioDetector ----------------
class LipAudioDetector:
    """
    Uses landmarks (lm_map) plus audio_worker to classify mouth/audio behavior.

    API:
        lad = LipAudioDetector(audio_worker=aw, debug=False)
        out = lad.update(lm_map, elapsed_seconds)

    Returns:
        {
          'class': one of ['idle','speaking','silent_mouthing','audio_no_mouth'],
          'rms': float,
          'events': [ {type, elapsed, details}, ...],
          'overlay': [ ('audio', class, rms) ]
        }
    """

    def __init__(self, audio_worker: Optional[AudioWorker] = None, debug: bool = False):
        self.aw = audio_worker
        self.debug = debug

        # per-event cooldown timers
        self.last_silent_mouth_alert = 0.0
        self.last_audio_no_mouth_alert = 0.0
        self.last_speaking_alert = 0.0
        self.last_continuous_speaking_alert = 0.0

        # speaking continuous detection
        self.speaking_start: Optional[float] = None

    def _mouth_open_ratio(self, lm_map: Dict[int, Tuple[float, float]]) -> float:
        """
        Compute mouth opening normalized by eye distance.
        Uses landmarks 13 (upper lip center) and 14 (lower lip center).
        Normalizer: distance between eye corners 33 and 263.
        """
        try:
            if not lm_map:
                return 0.0
            if 13 not in lm_map or 14 not in lm_map:
                return 0.0
            ux, uy = lm_map[13]
            lx, ly = lm_map[14]
            if 33 in lm_map and 263 in lm_map:
                ex1, ey1 = lm_map[33]
                ex2, ey2 = lm_map[263]
                eye_dist = math.hypot(ex2 - ex1, ey2 - ey1)
                if eye_dist < MIN_EYE_DIST:
                    eye_dist = MIN_EYE_DIST
            else:
                eye_dist = max(abs(ly - uy), MIN_EYE_DIST)
            mouth_open = max(0.0, (ly - uy) / eye_dist)
            return float(mouth_open)
        except Exception:
            return 0.0

    def update(self, lm_map: Dict[int, Tuple[float, float]], elapsed: float) -> Dict[str, Any]:
        """
        Per-frame update.
        - lm_map: mediapipe landmark map (pixel coords)
        - elapsed: seconds since session start
        """
        avg_rms = 0.0
        speech_frac = 0.0
        if self.aw and getattr(self.aw, "available", False):
            avg_rms, speech_frac = self.aw.recent_stats()
        else:
            # audio disabled: keep avg_rms zero
            avg_rms, speech_frac = 0.0, 0.0

        mouth_open = self._mouth_open_ratio(lm_map)
        mouth_moving = mouth_open > MOUTH_OPEN_THRESHOLD

        # ---- FIX: Ignore tiny RMS to avoid false alerts ----
        if avg_rms < 0.05:   # recommended higher threshold
            return {
                "class": "idle",
                "rms": float(avg_rms),
                "events": [],
                "overlay": [("audio", "idle", float(avg_rms))]
            }

        # classification rules (W2 - whisper merged into speaking)
        classification = "idle"
        if mouth_moving and (speech_frac > 0.25 or avg_rms > AUDIO_RMS_SPEECH_MIN):
            classification = "speaking"
        elif mouth_moving and not (speech_frac > 0.25 or avg_rms > AUDIO_RMS_SPEECH_MIN):
            # mouth moving but no audio -> possible silent mouthing
            classification = "silent_mouthing"
        elif (speech_frac > 0.25 or avg_rms > AUDIO_RMS_SPEECH_MIN) and not mouth_moving:
            classification = "audio_no_mouth"
        else:
            classification = "idle"

        events: List[Dict[str, Any]] = []
        overlay: List[Tuple] = []

        # NOTE: mouth box is computed but NOT appended to overlay in this Option A.
        mouth_box = None
        try:
            xs, ys = [], []
            for i in (61, 291, 13, 14):
                if i in lm_map:
                    x, y = lm_map[i]
                    xs.append(x); ys.append(y)
            if xs and ys:
                x1 = int(max(0, min(xs) - 6))
                y1 = int(max(0, min(ys) - 6))
                x2 = int(max(xs) + 6)
                y2 = int(max(ys) + 6)
                mouth_box = (x1, y1, x2, y2)
                # intentionally DO NOT append ("mouth_box", ...) to overlay
        except Exception:
            mouth_box = None

        # convert RMS to UI-friendly scalar
        rms_display = float(avg_rms)
        if LOG_RMS_SCALE:
            rms_bar = rms_to_db_like(rms_display)
        else:
            # linear clamp
            rms_bar = float(min(1.0, rms_display / (AUDIO_RMS_SPEECH_MIN * 2.0)))

        # overlay audio indicator (text-only: classification + numeric RMS)
        overlay.append(("audio", classification, float(rms_display)))

        # Small debug overlay if requested
        if self.debug:
            overlay.append(("audio_debug", {"rms": rms_display, "speech_frac": speech_frac, "mouth_open": mouth_open}))

        # Event generation with separate cooldowns
        now = time.time()

        # 1) Silent mouthing -> mouth moving but audio low for a duration
        if classification == "silent_mouthing":
            last = getattr(self, "_silent_mouth_start", None)
            if last is None:
                self._silent_mouth_start = now
            elif now - self._silent_mouth_start >= SILENT_MOUTH_DURATION:
                if now - self.last_silent_mouth_alert >= AUDIO_ALERT_COOLDOWN:
                    events.append({
                        "type": "silent_mouthing_warning",
                        "elapsed": elapsed,
                        "details": {"mouth_open": mouth_open, "rms": rms_display, "source": "audio"}
                    })
                    self.last_silent_mouth_alert = now
        else:
            if hasattr(self, "_silent_mouth_start"):
                try:
                    delattr(self, "_silent_mouth_start")
                except Exception:
                    try:
                        del self._silent_mouth_start
                    except Exception:
                        pass

        # 2) Audio without mouth
        if classification == "audio_no_mouth":
            if now - self.last_audio_no_mouth_alert >= AUDIO_NO_LIP_COOLDOWN:
                events.append({
                    "type": "audio_no_mouth_warning",
                    "elapsed": elapsed,
                    "details": {"rms": rms_display, "speech_frac": speech_frac, "source": "audio"}
                })
                self.last_audio_no_mouth_alert = now

        # 3) Speaking events (short warnings & continuous speaking flag)
        if classification == "speaking":
            # short per-occurrence speaking warning (throttled)
            if now - self.last_speaking_alert >= AUDIO_ALERT_COOLDOWN:
                events.append({
                    "type": "speaking_warning",
                    "elapsed": elapsed,
                    "details": {"rms": rms_display, "source": "audio"}
                })
                self.last_speaking_alert = now

            # continuous speaking -> long_speaking flag
            if self.speaking_start is None:
                self.speaking_start = now
            else:
                if now - self.speaking_start >= SPEECH_CONTINUOUS_SEC:
                    if now - self.last_continuous_speaking_alert >= AUDIO_ALERT_COOLDOWN:
                        events.append({
                            "type": "continuous_speaking_flag",
                            "elapsed": elapsed,
                            "details": {"duration": now - self.speaking_start, "rms": rms_display, "source": "audio"}
                        })
                        self.last_continuous_speaking_alert = now
                        # reset speaking start to avoid repeated flags quickly
                        self.speaking_start = now
        else:
            self.speaking_start = None

        # Debug prints
        if self.debug:
            print(f"[LipAudio] cls={classification} rms={rms_display:.4f} rms_bar={rms_bar:.3f} mouth_open={mouth_open:.3f} speech_frac={speech_frac:.2f}")

        return {
            "class": classification,
            "rms": float(rms_display),
            "events": events,
            "overlay": overlay
        }

# ---------------- Example (not to run on import) ----------------
if __name__ == "__main__":
    print("LipAudioDetector module — not intended to be run stand-alone.")
