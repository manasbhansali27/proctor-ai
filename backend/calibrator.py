#!/usr/bin/env python3
"""
backend/calibrator_clean_tk.py

Clean, production-ready Tkinter calibrator with an intro text screen.
Usage:
    python calibrator.py --user 32344

Behavior:
 - Shows a short instruction screen (3s) with text
 - Then hides all text and shows only a fullscreen black canvas + glowing dot moving through 9 points
 - Collects samples, filters outliers, trains Ridge models
 - Saves:
     backend/models/<user>_gx.pkl
     backend/models/<user>_gy.pkl
     backend/profiles/<user>_meta.json
 - Exits when done (or on ESC)
"""
import os
import sys
import time
import json
import math
import pickle
import argparse
import threading
from math import pi

import numpy as np
import cv2
from sklearn.linear_model import Ridge

# MediaPipe
try:
    import mediapipe as mp
    mp_face_mesh = mp.solutions.face_mesh
except Exception as e:
    mp = None
    mp_face_mesh = None

# Tkinter
import tkinter as tk
from tkinter import Canvas

# ---------------- CONFIG ----------------
BALL_RADIUS = 22
SAMPLES_PER_POINT = 30
STABILIZE_SECONDS = 0.6
MAX_FRAME_WAIT = 4.0

FEATURE_LANDMARKS = [
    33,133,160,159,158,157,144,145,153,
    263,362,387,386,385,384,373,374,380,
    468,469,470,471,473,474,475,476,
    1,6,197,168,13,14,61,291,50,280,234,454
]

NORM_POINTS = [
    (0.12, 0.12), (0.50, 0.12), (0.88, 0.12),
    (0.12, 0.50), (0.50, 0.50), (0.88, 0.50),
    (0.12, 0.88), (0.50, 0.88), (0.88, 0.88)
]

# base directories (absolute)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(BASE_DIR, "models")
PROFILE_DIR = os.path.join(BASE_DIR, "profiles")
os.makedirs(MODEL_DIR, exist_ok=True)
os.makedirs(PROFILE_DIR, exist_ok=True)

# ---------------- Utilities ----------------
def ease_in_out(t):
    t = max(0.0, min(1.0, t))
    return 0.5 * (1 - math.cos(t * pi))

def ensure_dirs():
    os.makedirs(MODEL_DIR, exist_ok=True)
    os.makedirs(PROFILE_DIR, exist_ok=True)

# ---------------- Feature extraction ----------------
def compute_feature_vector(landmark_map, frame_w, frame_h):
    if 1 not in landmark_map or 33 not in landmark_map or 263 not in landmark_map:
        return None

    nose_x, nose_y = landmark_map[1]
    left_eye_corner = landmark_map[33]
    right_eye_corner = landmark_map[263]
    iod = np.linalg.norm(np.array(left_eye_corner) - np.array(right_eye_corner))
    if iod < 1e-3:
        iod = 1.0

    feats = []

    def cluster_centroid(indices):
        pts = [landmark_map[i] for i in indices if i in landmark_map]
        if not pts:
            return None
        arr = np.array(pts)
        return float(arr[:,0].mean()), float(arr[:,1].mean())

    left_iris = cluster_centroid([468,469,470,471])
    right_iris = cluster_centroid([473,474,475,476])

    # Left iris relative to inner corner
    if left_iris and 133 in landmark_map and 33 in landmark_map:
        eye_width = abs(landmark_map[33][0] - landmark_map[133][0]) + 1e-6
        feats.append((left_iris[0] - landmark_map[133][0]) / eye_width)
        feats.append((left_iris[1] - nose_y) / iod)
    else:
        feats.extend([0.5, 0.0])

    # Right iris relative to inner corner
    if right_iris and 362 in landmark_map and 263 in landmark_map:
        eye_width = abs(landmark_map[263][0] - landmark_map[362][0]) + 1e-6
        feats.append((right_iris[0] - landmark_map[362][0]) / eye_width)
        feats.append((right_iris[1] - nose_y) / iod)
    else:
        feats.extend([0.5, 0.0])

    # Iris vs nose
    if left_iris:
        lx, ly = left_iris
        feats.extend([(lx - nose_x) / iod, (ly - nose_y) / iod])
    else:
        feats.extend([0.0, 0.0])

    if right_iris:
        rx, ry = right_iris
        feats.extend([(rx - nose_x) / iod, (ry - nose_y) / iod])
    else:
        feats.extend([0.0, 0.0])

    # Other landmarks normalized
    for idx in FEATURE_LANDMARKS:
        if idx in [468,469,470,471,473,474,475,476]:
            continue
        if idx not in landmark_map:
            feats.extend([0.0, 0.0])
            continue
        x, y = landmark_map[idx]
        nx = (x - nose_x) / iod
        ny = (y - nose_y) / iod
        feats.extend([nx, ny])

    return np.array(feats, dtype=np.float32)

def read_frame_and_landmarks(cap, mp_face, timeout=1.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        ret, frame = cap.read()
        if not ret:
            time.sleep(0.01)
            continue
        frame = cv2.flip(frame, 1)
        h, w = frame.shape[:2]
        try:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            res = mp_face.process(rgb)
        except Exception:
            time.sleep(0.01)
            continue
        if not res.multi_face_landmarks:
            time.sleep(0.01)
            continue
        lm = res.multi_face_landmarks[0]
        lm_map = {}
        for i, p in enumerate(lm.landmark):
            lm_map[i] = (p.x * w, p.y * h)
        return lm_map, w, h
    return None, None, None

# ---------------- Calibrator class ----------------
class CleanTkCalibrator:
    def __init__(self, user_id, camera_index=0):
        ensure_dirs()
        self.user_id = str(user_id)
        self.camera_index = int(camera_index)
        self.samples = []
        self.cap = None
        self.mp = None

        # Tkinter setup
        self.root = tk.Tk()
        self.root.title("")
        self.root.attributes("-fullscreen", True)
        self.root.configure(bg="#0f111f")
        self.root.bind("<Escape>", lambda e: self._on_cancel())

        # screen size
        self.root.update_idletasks()
        self.sw = self.root.winfo_screenwidth()
        self.sh = self.root.winfo_screenheight()

        # Canvas
        self.canvas = Canvas(self.root, width=self.sw, height=self.sh, bg="#0f111f", highlightthickness=0)
        self.canvas.pack()

        # Intro text variables (visible only before start)
        self.intro_items = []
        self.countdown = 3

        # Ball properties
        self.ball = None
        self.ball_x = int(self.sw * NORM_POINTS[0][0])
        self.ball_y = int(self.sh * NORM_POINTS[0][1])

        self.step_ms = 10
        self.move_duration_ms = 800
        self.move_steps = max(1, int(self.move_duration_ms / self.step_ms))

        self._killed = False

    def _on_cancel(self):
        self._killed = True
        try:
            self.root.destroy()
        except:
            pass

    def start_camera(self, camera_index=0):
        try:
            self.cap = cv2.VideoCapture(int(camera_index), cv2.CAP_DSHOW)
        except:
            self.cap = cv2.VideoCapture(int(camera_index))
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        self.cap.set(cv2.CAP_PROP_FPS, 30)
        time.sleep(0.25)
        if not self.cap or not self.cap.isOpened():
            raise RuntimeError("Camera failed to open")
        if mp_face_mesh is None:
            raise RuntimeError("MediaPipe not available")
        self.mp = mp_face_mesh.FaceMesh(refine_landmarks=True, max_num_faces=1,
                                        min_detection_confidence=0.5, min_tracking_confidence=0.5)

    def stop_camera(self):
        try:
            if self.cap:
                self.cap.release()
        except:
            pass
        try:
            if self.mp:
                self.mp.close()
        except:
            pass

    # ---------- UI helpers ----------
    def draw_screen_boundary(self):
        margin = 36
        self.canvas.create_rectangle(margin, margin, self.sw - margin, self.sh - margin,
                                     outline="#2d2f4a", width=3, tags="boundary")
        corner_size = 22
        for x in [margin, self.sw - margin]:
            for y in [margin, self.sh - margin]:
                self.canvas.create_line(x - corner_size, y, x + corner_size, y,
                                        fill="#3b3f63", width=2, tags="boundary")
                self.canvas.create_line(x, y - corner_size, x, y + corner_size,
                                        fill="#3b3f63", width=2, tags="boundary")

    def draw_ball(self, x, y):
        # single ball with glow
        self.canvas.delete("ball")
        r = BALL_RADIUS
        # glow (outer)
        self.canvas.create_oval(x - int(r*1.7), y - int(r*1.7), x + int(r*1.7), y + int(r*1.7),
                                fill="#2d2a55", outline="", tags="ball")
        # core
        self.canvas.create_oval(x - r, y - r, x + r, y + r, fill="#6b4bc2", outline="", tags="ball")
        self.canvas.update()

    # ---------- intro screen ----------
    def show_intro(self):
        # Centered instructions (visible only before calibration starts)
        cx, cy = self.sw // 2, self.sh // 2
        title = self.canvas.create_text(cx, cy - 60, text="Eye Tracking Calibration", fill="#f2f4f9",
                                        font=("Arial", 30, "bold"), tags="intro")
        inst = self.canvas.create_text(cx, cy - 10,
                                      text="Keep your head still. Follow the moving dot with your EYES only.",
                                      fill="#c8cde0", font=("Arial", 18), tags="intro", width=int(self.sw*0.7))
        waiting = self.canvas.create_text(cx, cy + 50, text=f"Starting in {self.countdown}...", fill="#aab2cc",
                                          font=("Arial", 16), tags="intro")
        self.intro_items = [title, inst, waiting]
        self.canvas.update()

    def update_countdown(self):
        # update the countdown text
        for item in self.intro_items:
            try:
                # find the "starting in" item and update it
                self.canvas.itemconfigure(self.intro_items[-1], text=f"Starting in {self.countdown}...")
            except:
                pass

    def clear_intro(self):
        for item in self.intro_items:
            try:
                self.canvas.delete(item)
            except:
                pass
        self.intro_items = []
        # draw boundary once intro cleared
        self.draw_screen_boundary()
        self.canvas.update()

    # ---------- stability & sampling ----------
    def wait_for_stable_face(self, stability_seconds=STABILIZE_SECONDS, max_wait=MAX_FRAME_WAIT):
        t0 = time.time()
        prev_vec = None
        stable_start = None
        checks = 0
        while time.time() - t0 < max_wait:
            checks += 1
            lm_map, w, h = read_frame_and_landmarks(self.cap, self.mp, timeout=0.5)
            if lm_map is None:
                stable_start = None
                continue
            v = []
            for idx in [1, 33, 263, 468, 469, 470, 471, 473, 474, 475, 476]:
                if idx in lm_map:
                    v.extend([lm_map[idx][0], lm_map[idx][1]])
                else:
                    v.extend([0.0, 0.0])
            v = np.array(v)
            if prev_vec is None:
                prev_vec = v
                stable_start = time.time()
                continue
            diff = np.linalg.norm(v - prev_vec)
            prev_vec = v
            if diff < 3.0:
                if stable_start is None:
                    stable_start = time.time()
                elapsed = time.time() - stable_start
                if elapsed >= stability_seconds:
                    return True
            else:
                stable_start = None
            time.sleep(0.02)
        return False

    def collect_samples_for_point(self, idx, px, py):
        collected = []
        t0 = time.time()
        attempts = 0
        while len(collected) < SAMPLES_PER_POINT and time.time() - t0 < MAX_FRAME_WAIT * 3:
            attempts += 1
            if self._killed:
                break
            lm_map, w, h = read_frame_and_landmarks(self.cap, self.mp, timeout=0.6)
            if lm_map is None:
                continue
            fv = compute_feature_vector(lm_map, w, h)
            if fv is None:
                continue
            left_upper = lm_map.get(159)
            left_lower = lm_map.get(145)
            if left_upper and left_lower:
                eye_height = abs(left_upper[1] - left_lower[1])
                if eye_height < 3:
                    continue
            nx = NORM_POINTS[idx][0]; ny = NORM_POINTS[idx][1]
            collected.append((fv, nx, ny))
            if len(collected) % 5 == 0:
                # small terminal feedback
                print(".", end="", flush=True)
            time.sleep(0.04)
        print(f" ({len(collected)}/{attempts})")
        if len(collected) < 5:
            return collected[:SAMPLES_PER_POINT]
        farr = np.stack([c[0] for c in collected], axis=0)
        med = np.median(farr, axis=0)
        mad = np.median(np.abs(farr - med), axis=0) + 1e-6
        keep = []
        for fv, nx, ny in collected:
            z = np.abs(fv - med) / mad
            if np.max(z) < 5.0:
                keep.append((fv, nx, ny))
        if len(keep) < max(5, int(0.5 * len(collected))):
            keep = collected[:SAMPLES_PER_POINT]
        return keep[:SAMPLES_PER_POINT]

    # ---------- main animation & collection ----------
    def run_calibration_sequence(self):
        # camera init
        try:
            self.start_camera(self.camera_index)
        except Exception as e:
            print("Camera init error:", e)
            self.save_fallback()
            try:
                self.root.destroy()
            except:
                pass
            return

        # show intro and countdown
        self.show_intro()
        for s in range(self.countdown, 0, -1):
            if self._killed:
                break
            self.countdown = s
            self.update_countdown()
            self.canvas.update()
            time.sleep(1)
        if self._killed:
            try:
                self.root.destroy()
            except:
                pass
            return

        # clear intro and start the dot-only view
        self.clear_intro()
        prev_px, prev_py = self.ball_x, self.ball_y
        all_samples = []

        for idx, (nx, ny) in enumerate(NORM_POINTS):
            if self._killed:
                break
            px = int(nx * self.sw)
            py = int(ny * self.sh)

            # animate movement
            steps = self.move_steps
            for i in range(steps + 1):
                if self._killed:
                    break
                t = i / steps
                et = ease_in_out(t)
                x = int(prev_px + (px - prev_px) * et)
                y = int(prev_py + (py - prev_py) * et)
                self.draw_ball(x, y)
                self.root.update()
                time.sleep(self.step_ms / 1000.0)

            # wait for small stabilization then collect
            _ = self.wait_for_stable_face()
            keep = self.collect_samples_for_point(idx, px, py)
            for fv, nxn, nyn in keep:
                all_samples.append({"feature": fv.tolist(), "x": nxn, "y": nyn, "point_idx": idx})
            prev_px, prev_py = px, py
            time.sleep(0.15)

        # Train & save
        self.samples = all_samples
        self.train_and_save()

        # cleanup and exit
        self.stop_camera()
        try:
            # show final success briefly
            self.canvas.delete("all")
            self.canvas.create_text(self.sw//2, self.sh//2, text="✓ Calibration Complete", fill="#7ce3b1",
                                    font=("Arial", 36, "bold"), tags="final")
            self.canvas.create_text(self.sw//2, self.sh//2 + 60,
                                     text=f"Collected {len(all_samples)} samples", fill="#f2f4f9",
                                     font=("Arial", 18), tags="final")
            self.canvas.update()
            time.sleep(1.6)
        except:
            pass
        try:
            self.root.destroy()
        except:
            pass

    def train_and_save(self):
        if not self.samples:
            self.save_fallback()
            return
        try:
            X = np.stack([np.array(s["feature"]) for s in self.samples], axis=0)
            yx = np.array([s["x"] for s in self.samples], dtype=np.float32)
            yy = np.array([s["y"] for s in self.samples], dtype=np.float32)

            model_x = Ridge(alpha=2.0)
            model_y = Ridge(alpha=2.0)
            model_x.fit(X, yx)
            model_y.fit(X, yy)

            raw_pred_x = model_x.predict(X)
            raw_pred_y = model_y.predict(X)

            cx = np.median(yx)
            cy = np.median(yy)
            px = (raw_pred_x - np.median(raw_pred_x)) + cx
            py = (raw_pred_y - np.median(raw_pred_y)) + cy

            px = np.clip(px, 0.05, 0.95)
            py = np.clip(py, 0.05, 0.95)
            py = 0.7 * py + 0.3 * np.interp(py, (np.min(py), np.max(py)), (0.1, 0.9))

            resid_x = np.abs(px - yx)
            resid_y = np.abs(py - yy)
            mean_err_x = float(np.mean(resid_x))
            mean_err_y = float(np.mean(resid_y))
            std_err_x = float(np.std(resid_x))
            std_err_y = float(np.std(resid_y))
            # ---- QUALITY CLASSIFICATION (new threshold) ----
            mx = mean_err_x
            my = mean_err_y
            avg = (mx + my) / 2.0

            if avg <= 0.18:
                quality = "good"
            elif avg <= 0.28:
                quality = "moderate"
            else:
                quality = "bad"


            model_x_path = os.path.join(MODEL_DIR, f"{self.user_id}_gx.pkl")
            model_y_path = os.path.join(MODEL_DIR, f"{self.user_id}_gy.pkl")
            with open(model_x_path, "wb") as f:
                pickle.dump(model_x, f)
            with open(model_y_path, "wb") as f:
                pickle.dump(model_y, f)

            profile = {
                "user_id": self.user_id,
                "timestamp": time.time(),
                "n_samples": len(self.samples),
                "model_x": model_x_path,
                "model_y": model_y_path,
                "mean_error_x": mean_err_x,
                "mean_error_y": mean_err_y,
                "std_error_x": std_err_x,
                "std_error_y": std_err_y,
                "quality": quality,     # <--- ADD THIS
                "screen_size": [self.sw, self.sh],
                "sample_details": [{"point_idx": s["point_idx"]} for s in self.samples]
            }
            
            profile_path = os.path.join(PROFILE_DIR, f"{self.user_id}_meta.json")
            with open(profile_path, "w") as f:
                json.dump(profile, f, indent=2)

            print(f"✓ Model saved: {model_x_path}")
            print(f"✓ Model saved: {model_y_path}")
            print(f"✓ Profile saved: {profile_path}")
            print(f"Calibration quality: mean x={mean_err_x:.4f}, mean y={mean_err_y:.4f}")
        except Exception as e:
            print("Training error:", e)
            self.save_fallback()

    def save_fallback(self):
        profile_path = os.path.join(PROFILE_DIR, f"{self.user_id}_meta.json")
        fallback = {
            "user_id": self.user_id,
            "timestamp": time.time(),
            "model_x": None,
            "model_y": None,
            "mean_error_x": 1.5,
            "mean_error_y": 1.5,
            "note": "fallback"
        }
        with open(profile_path, "w") as f:
            json.dump(fallback, f, indent=2)
        print("Fallback profile saved:", profile_path)

    def run(self):
        # run calibration sequence in a thread and keep Tk mainloop responsive
        t = threading.Thread(target=self.run_calibration_sequence, daemon=True)
        t.start()
        try:
            self.root.mainloop()
        except Exception:
            pass

# ---------------- main ----------------
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--user", dest="user", default="anon")
    parser.add_argument("--camera", dest="camera", default=0)
    args = parser.parse_args()
    cal = CleanTkCalibrator(args.user, camera_index=args.camera)
    cal.run()

if __name__ == "__main__":
    main()
