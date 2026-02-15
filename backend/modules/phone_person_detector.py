#!/usr/bin/env python3
"""
modules/phone_person_detector.py

Production-ready: PERSON + PHONE only.

Events produced:
 - "multi_person"
 - "no_person"
 - "phone_detected"

Overlay produced:
 - ("person_box", x1,y1,x2,y2)
 - ("phone_box", x1,y1,x2,y2)

This module is designed to be called per-frame from orchestrator:

    det = PhonePersonDetector()
    out = det.update(frame, elapsed_seconds)

Returns:
{
   "events": [...],
   "overlay": [...],
   "persons": [...],
   "phones": [...],
}
"""

import time
import cv2
import numpy as np
import os
from typing import List, Tuple, Dict, Any

# ---------------- YOLO Loader ----------------
class YOLOModel:
    def __init__(self, model_path: str):
        if not os.path.exists(model_path):
            raise FileNotFoundError(f"YOLO model not found: {model_path}")
        try:
            from ultralytics import YOLO
        except ImportError:
            raise RuntimeError("ultralytics not installed")
        self.model = YOLO(model_path)

    def detect(self, frame):
        """
        Run model and return a single Results object (first result).
        This wraps common ultralytics API variations.
        """
        try:
            res = self.model(frame)          # common usage
        except Exception:
            # fallback to predict if available
            if hasattr(self.model, "predict"):
                res = self.model.predict(frame)
            else:
                raise

        # res can be a list or a Results object; normalize to one Results-like object
        if isinstance(res, (list, tuple)) and len(res) > 0:
            return res[0]
        return res

# ---------------- Main Detector ----------------
class PhonePersonDetector:
    def __init__(
        self,
        yolo_person="models/yolo11s.pt",
        yolo_phone="models/yolo11n.pt",
        multi_person_seconds=2.0,
        no_person_seconds=2.0,
        phone_confirm_frames=6,
        event_cooldown=3.0,
        debug=False
    ):
        self.debug = debug

        # Load YOLO models (may raise)
        self.det_person = YOLOModel(yolo_person)
        self.det_phone  = YOLOModel(yolo_phone)

        # Timers
        self.multi_person_sec = multi_person_seconds
        self.no_person_sec = no_person_seconds
        self.phone_confirm_frames = phone_confirm_frames
        self.cooldown = event_cooldown

        # State
        self.last_single_person_time = time.time()
        self.last_person_present_time = time.time()
        self.phone_streak = 0

        # Cooldown timestamps
        self.last_multi_person_flag = 0
        self.last_no_person_flag = 0
        self.last_phone_flag = 0

    # -----------------------------------------------------
    # Utility method — cooldown check
    # -----------------------------------------------------
    def _ready(self, last_time: float) -> bool:
        return (time.time() - last_time) >= self.cooldown

    # -----------------------------------------------------
    # Helper to safely extract xyxy coords from a box object
    # -----------------------------------------------------
    def _box_to_xy(self, box) -> Tuple[int,int,int,int]:
        """
        Convert a box (from ultralytics Results.boxes iteration) to ints x1,y1,x2,y2.
        Handles a few shapes (torch tensor, numpy array, list).
        """
        # Try .xyxy attribute first
        xy = getattr(box, "xyxy", None)
        if xy is None:
            # maybe box itself is a tensor/array-like
            xy = box

        try:
            # if torch tensor, move to cpu then numpy
            if hasattr(xy, "cpu"):
                arr = np.array(xy.cpu().numpy()).reshape(-1)
            else:
                # some ultralytics versions expose .xyxy as a list-like of arrays
                arr = np.array(xy).reshape(-1)
        except Exception:
            # last resort: attempt to read as python list
            arr = np.array(list(xy)).reshape(-1)

        # Take first four numbers
        if arr.size >= 4:
            x1, y1, x2, y2 = arr[:4]
        else:
            # fallback zero box if unknown shape
            x1 = y1 = x2 = y2 = 0

        return int(x1), int(y1), int(x2), int(y2)

    # -----------------------------------------------------
    # Core per-frame update
    # -----------------------------------------------------
    def update(self, frame, elapsed: float) -> Dict[str, Any]:
        events = []
        overlay = []

        # ---------------- PERSON DETECTION ----------------
        try:
            pres = self.det_person.detect(frame)
        except Exception as e:
            if self.debug:
                print("[PhonePersonDetector] person detect error:", e)
            pres = None

        persons = []
        if pres is not None:
            try:
                # Results.boxes is iterable; iterate safely
                for box in pres.boxes:
                    # Some YOLO versions store .cls as tensor; index as int
                    try:
                        cls_idx = int(getattr(box, "cls")[0])
                    except Exception:
                        # fallback: use a names list if available on results
                        cls_idx = None

                    # if we can't get cls index here, try reading class name from pres
                    # Use names mapping if available
                    cls_name = None
                    try:
                        if cls_idx is not None and hasattr(pres, "names"):
                            cls_name = pres.names[cls_idx].lower()
                    except Exception:
                        cls_name = None

                    # treat as person if class name indicates person or cls_idx == 0
                    is_person = False
                    if cls_name is not None:
                        if "person" in cls_name:
                            is_person = True
                    elif cls_idx == 0:
                        is_person = True

                    if is_person:
                        x1, y1, x2, y2 = self._box_to_xy(box.xyxy if hasattr(box, "xyxy") else box)
                        persons.append((x1, y1, x2, y2))
            except Exception as e:
                if self.debug:
                    print("[PhonePersonDetector] Error parsing person boxes:", e)

        # Draw detected persons
        for (x1,y1,x2,y2) in persons:
            overlay.append(("person_box", x1,y1,x2,y2))

        # Count logic
        person_count = len(persons)

        # ---------------- MULTI-PERSON LOGIC ----------------
        if person_count > 1:
            # start timing since multi-person condition started
            if time.time() - self.last_single_person_time >= self.multi_person_sec:
                if self._ready(self.last_multi_person_flag):
                    events.append({
                        "type": "multi_person",
                        "elapsed": elapsed,
                        "details": {"count": person_count}
                    })
                    self.last_multi_person_flag = time.time()
        else:
            # reset timer when back to single person or zero persons
            self.last_single_person_time = time.time()

        # ---------------- NO-PERSON LOGIC ----------------
        if person_count == 0:
            if time.time() - self.last_person_present_time >= self.no_person_sec:
                if self._ready(self.last_no_person_flag):
                    events.append({
                        "type": "no_person",
                        "elapsed": elapsed,
                        "details": {}
                    })
                    self.last_no_person_flag = time.time()
        else:
            # reset when at least 1 person seen
            self.last_person_present_time = time.time()

        # ---------------- PHONE DETECTION ----------------
        try:
            ph = self.det_phone.detect(frame)
        except Exception as e:
            if self.debug:
                print("[PhonePersonDetector] phone detect error:", e)
            ph = None

        phones = []
        if ph is not None:
            try:
                for box in ph.boxes:
                    # class name extraction
                    try:
                        cls_idx = int(getattr(box, "cls")[0])
                        clsname = ph.names[cls_idx].lower().strip()
                    except Exception:
                        # fallback: try reading names via box.cls if possible
                        clsname = ""
                    if "phone" in clsname or "cell" in clsname or "mobile" in clsname:
                        x1, y1, x2, y2 = self._box_to_xy(box.xyxy if hasattr(box, "xyxy") else box)
                        phones.append((x1, y1, x2, y2))
            except Exception as e:
                if self.debug:
                    print("[PhonePersonDetector] Error parsing phone boxes:", e)

        # Draw phones
        for (x1,y1,x2,y2) in phones:
            overlay.append(("phone_box", x1,y1,x2,y2))

        # Multi-frame confirmation for phone
        if len(phones) > 0:
            self.phone_streak += 1
            if self.phone_streak >= self.phone_confirm_frames:
                if self._ready(self.last_phone_flag):
                    events.append({
                        "type": "phone_detected",
                        "elapsed": elapsed,
                        "details": {
                            "count": len(phones),
                            "boxes": phones
                        }
                    })
                    self.last_phone_flag = time.time()
        else:
            self.phone_streak = 0

        # ---------------- RETURN ----------------
        return {
            "events": events,
            "overlay": overlay,
            "persons": persons,
            "phones": phones
        }
