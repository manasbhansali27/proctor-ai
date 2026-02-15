#!/usr/bin/env python3
"""
modules/gaze_detector.py

Converted from the user's working gaze tracker (preserves all ML logic).
Expose: GazeDetector(user_id, debug=False)
Method: update(frame, lm_map, elapsed) -> dict:
    {"events": [...], "overlay": [...], "gx": float|None, "gy": float|None, "zone": (hz,vz), "mode": "ml"}
"""

import time
import os
import json
import pickle
import math
from collections import deque
import numpy as np
import cv2
import mediapipe as mp

# ---------- Config (kept same as your script) ----------
LOG_DIR = "logs"
PROFILE_DIR = "profiles"
MODEL_DIR = "models"

WARNING_THRESHOLD = 4.0
WARNING_LIMIT = 5
SMOOTH_WINDOW = 7
SCREEN_MARGIN = 0.070

FEATURE_LANDMARKS = [
    33, 133, 160, 159, 158, 157, 144, 145, 153,
    263, 362, 387, 386, 385, 384, 373, 374, 380,
    468, 469, 470, 471, 473, 474, 475, 476,
    1, 6, 197, 168,
    13, 14, 61, 291,
    50, 280, 234, 454
]

mp_face_mesh = mp.solutions.face_mesh

# ---------- Utilities copied from your script ----------
def compute_feature_vector(lm_map):
    if 1 not in lm_map or 33 not in lm_map or 263 not in lm_map:
        return None

    nose_x, nose_y = lm_map[1]
    iod = np.linalg.norm(np.array(lm_map[33]) - np.array(lm_map[263])) + 1e-6

    def centroid(ids):
        pts = [lm_map[i] for i in ids if i in lm_map]
        if not pts:
            return None
        arr = np.array(pts)
        return float(arr[:,0].mean()), float(arr[:,1].mean())

    left_iris = centroid([468,469,470,471])
    right_iris = centroid([473,474,475,476])

    left_eye_outer = lm_map.get(33)
    left_eye_inner = lm_map.get(133)
    right_eye_inner = lm_map.get(362)
    right_eye_outer = lm_map.get(263)

    feats = []

    # Iris → eye-corner offsets
    if left_iris and left_eye_outer and left_eye_inner:
        eye_width = abs(left_eye_outer[0] - left_eye_inner[0]) + 1e-6
        feats.extend([(left_iris[0] - left_eye_inner[0]) / eye_width,
                      (left_iris[1] - nose_y) / iod])
    else:
        feats.extend([0.5, 0.0])

    if right_iris and right_eye_inner and right_eye_outer:
        eye_width = abs(right_eye_outer[0] - right_eye_inner[0]) + 1e-6
        feats.extend([(right_iris[0] - right_eye_inner[0]) / eye_width,
                      (right_iris[1] - nose_y) / iod])
    else:
        feats.extend([0.5, 0.0])

    # Iris → nose offset
    if left_iris:
        feats.extend([(left_iris[0] - nose_x) / iod, (left_iris[1] - nose_y) / iod])
    else:
        feats.extend([0.0, 0.0])

    if right_iris:
        feats.extend([(right_iris[0] - nose_x) / iod, (right_iris[1] - nose_y) / iod])
    else:
        feats.extend([0.0, 0.0])

    # Other landmarks
    for idx in FEATURE_LANDMARKS:
        if idx in [468,469,470,471,473,474,475,476]:
            continue
        if idx not in lm_map:
            feats.extend([0.0, 0.0])
            continue
        x, y = lm_map[idx]
        feats.extend([(x - nose_x) / iod, (y - nose_y) / iod])

    return np.array(feats, dtype=np.float32)


def compute_head_pose(lm_map, w, h):
    try:
        model_points = np.array([
            (0.0, 0.0, 0.0),
            (0.0, -63.6, -12.5),
            (-43.3, 32.7, -26.0),
            (43.3, 32.7, -26.0),
            (-28.9, -28.9, -24.1),
            (28.9, -28.9, -24.1)
        ], dtype=np.float64)

        required = [1, 152, 33, 263, 61, 291]
        if any(idx not in lm_map for idx in required):
            return None, None

        image_points = np.array([lm_map[i] for i in required], dtype=np.float64)

        focal = w
        center = (w/2, h/2)
        camera_matrix = np.array([
            [focal, 0, center[0]],
            [0, focal, center[1]],
            [0,    0,        1]
        ], dtype=np.float64)

        ok, rvec, tvec = cv2.solvePnP(model_points, image_points, camera_matrix, np.zeros((4,1)))
        if not ok:
            return None, None

        R, _ = cv2.Rodrigues(rvec)
        pitch = math.degrees(math.atan2(R[2,1], R[2,2]))
        yaw = math.degrees(math.atan2(-R[2,0], math.sqrt(R[0,0]**2 + R[1,0]**2)))
        return float(pitch), float(yaw)
    except Exception:
        return None, None

# ---------- GazeDetector module class (wrap of your working logic) ----------
class GazeDetector:
    def __init__(self, user_id, debug=False, log_internal=False):
        # user_id must correspond to files: profiles/{user_id}_meta.json and models/{user_id}_gx.pkl, _gy.pkl
        self.user_id = str(user_id)
        self.debug = False  # module runs silently by default
        self.log_internal = log_internal

        # Load profile meta (screen size)
        with open(os.path.join(PROFILE_DIR, f"{self.user_id}_meta.json"), "r") as f:
            meta = json.load(f)
        self.screen_w, self.screen_h = meta.get("screen_size", [1920, 1080])

        # Load user's ML models (same as your working code)
        with open(os.path.join(MODEL_DIR, f"{self.user_id}_gx.pkl"), "rb") as f:
            self.mx = pickle.load(f)
        with open(os.path.join(MODEL_DIR, f"{self.user_id}_gy.pkl"), "rb") as f:
            self.my = pickle.load(f)

        # Buffers and state (kept identical)
        self.fx_buf = deque(maxlen=SMOOTH_WINDOW)
        self.fy_buf = deque(maxlen=SMOOTH_WINDOW)

        self.warning_count = 0
        self.flag_cycle = 0
        self.flagged = False

        self.outside_since = None
        self.no_face_since = None
        self.face_missing_frames = 0
        self.face_required = 3

        # Logging (kept for parity; main.py will handle event persistence)
        self.session_start = time.time()
        self.events = []
        self.last_log_time = time.time()
        self.frame_count = 0
        if self.log_internal:
            os.makedirs(LOG_DIR, exist_ok=True)
            self.log_path = os.path.join(LOG_DIR, f"{self.user_id}_session_{int(self.session_start)}.json")
        else:
            self.log_path = None

        # mediapipe face mesh instance reused if needed within module (not actively used here because main provides landmarks)
        self.mp = mp_face_mesh.FaceMesh(
            refine_landmarks=True, max_num_faces=1,
            min_detection_confidence=0.6,
            min_tracking_confidence=0.6
        )

        self.mode = "ml"

    # helper to create an event and also keep module internal log (main orchestrator will also log)
    def _record_internal_event(self, etype, details):
        if not self.log_internal:
            return
        evt = {
            "timestamp": time.time(),
            "elapsed": time.time() - self.session_start,
            "frame": self.frame_count,
            "event": etype,
            "details": details
        }
        self.events.append(evt)
        # write internal log (non-blocking minimal)
        try:
            with open(self.log_path, "w") as f:
                json.dump({"events": self.events}, f, indent=2)
        except Exception:
            pass

    def is_outside_bounds(self, gx, gy):
        return (gx < SCREEN_MARGIN or gx > (1-SCREEN_MARGIN) or gy < SCREEN_MARGIN or gy > (1-SCREEN_MARGIN))

    def update(self, frame, lm_map, elapsed):
        """
        frame: BGR frame (used for head pose compute only)
        lm_map: dict {landmark_idx: (x_px, y_px)}
        elapsed: seconds since session start
        """
        events = []
        overlay = []
        self.frame_count += 1

        # Add boundary overlay (pixel coords)
        margin_x = int(SCREEN_MARGIN * self.screen_w)
        margin_y = int(SCREEN_MARGIN * self.screen_h)
        overlay.append(("boundary_box", margin_x, margin_y, self.screen_w - margin_x, self.screen_h - margin_y))

        # If landmarks missing or empty -> apply NO FACE / missing-face logic (keeps your original behavior)
        if not lm_map:
            self.face_missing_frames += 1
            if self.face_missing_frames >= self.face_required:
                if self.no_face_since is None:
                    self.no_face_since = time.time()
                else:
                    elapsed_no_face = time.time() - self.no_face_since
                    if elapsed_no_face >= WARNING_THRESHOLD:
                        self.warning_count += 1
                        events.append({"type": "gaze_unavailable", "elapsed": elapsed, "details": {"reason": "no_face", "duration": elapsed_no_face}})
                        self._record_internal_event("WARNING", {"reason":"no_face","duration":elapsed_no_face})
                        if self.warning_count >= WARNING_LIMIT:
                            self.flag_cycle += 1
                            events.append({"type": "gaze_flag", "elapsed": elapsed, "details": {"cycle": self.flag_cycle}})
                            self._record_internal_event("FLAGGED", {"cycle": self.flag_cycle})
                            self.warning_count = 0
                            self.no_face_since = None

            overlay.append(("status_text", "NO FACE"))
            return {"events": events, "overlay": overlay, "gx": None, "gy": None, "zone": ("?","?"), "mode": self.mode}

        # Reset missing-face counters when we have landmarks
        self.face_missing_frames = 0
        self.no_face_since = None

        # Compute feature vector (same code)
        fv = compute_feature_vector(lm_map)
        if fv is None:
            overlay.append(("status_text", "NO TRACK"))
            events.append({"type": "gaze_unavailable", "elapsed": elapsed, "details": {}})
            return {"events": events, "overlay": overlay, "gx": None, "gy": None, "zone": ("?","?"), "mode": self.mode}

        # ML predictions (identical)
        try:
            gx = float(self.mx.predict(fv.reshape(1, -1))[0])
            gy = float(self.my.predict(fv.reshape(1, -1))[0])
        except Exception:
            overlay.append(("status_text", "NO TRACK"))
            events.append({"type": "gaze_unavailable", "elapsed": elapsed, "details": {}})
            return {"events": events, "overlay": overlay, "gx": None, "gy": None, "zone": ("?","?"), "mode": self.mode}

        gx, gy = np.clip(gx, 0, 1), np.clip(gy, 0, 1)

        # smoothing buffers (median) — identical
        self.fx_buf.append(gx)
        self.fy_buf.append(gy)
        sgx = float(np.median(self.fx_buf))
        sgy = float(np.median(self.fy_buf))

        px = int(sgx * self.screen_w)
        py = int(sgy * self.screen_h)

        # overlay gaze point
        overlay.append(("gaze_point", px, py))

        # compute zone text (same thresholds)
        hz = "L" if sgx < 0.33 else ("C" if sgx < 0.66 else "R")
        vz = "T" if sgy < 0.33 else ("M" if sgy < 0.66 else "B")
        overlay.append(("zone_text", hz, vz, px, py))

        # status text
        outside = self.is_outside_bounds(sgx, sgy)
        overlay.append(("status_text", "OUTSIDE" if outside else "TRACKING"))

        # optionally compute head pose for completeness (safe)
        try:
            h, w = frame.shape[:2]
            pitch, yaw = compute_head_pose(lm_map, w, h)
        except Exception:
            pitch, yaw = None, None

        # outside / warning / flag logic (keeps same behavior)
        now = time.time()
        if outside:
            if self.outside_since is None:
                self.outside_since = now
            elapsed_out = now - self.outside_since

            if elapsed_out >= WARNING_THRESHOLD:
                self.warning_count += 1
                events.append({"type": "gaze_warning", "elapsed": elapsed, "details": {"duration": elapsed_out}})
                self._record_internal_event("WARNING", {"reason": "gaze_out", "duration": elapsed_out})
                # reset outside timer for next cycle as original script did
                self.outside_since = now

                if self.warning_count >= WARNING_LIMIT:
                    self.flag_cycle += 1
                    events.append({"type": "gaze_flag", "elapsed": elapsed, "details": {"cycle": self.flag_cycle}})
                    self._record_internal_event("FLAGGED", {"cycle": self.flag_cycle})
                    self.warning_count = 0
                    # introduce small buffer like original
                    self.outside_since = now + 0.30
        else:
            # clear outside timer after small stable inside period
            if self.outside_since is not None and (now - self.outside_since) >= 0.25:
                self.outside_since = None

        # Return exactly the structure main.py expects
        return {
            "events": events,
            "overlay": overlay,
            "gx": sgx,
            "gy": sgy,
            "zone": (hz, vz),
            "mode": self.mode
        }

    def close(self):
        try:
            self.mp.close()
        except Exception:
            pass
