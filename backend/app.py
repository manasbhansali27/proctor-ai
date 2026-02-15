#!/usr/bin/env python3
"""
app.py — PROCTOR.AI Backend API
--------------------------------
✔ Start Exam (launch main.py silently)
✔ Stop Exam
✔ Status
✔ Upload recordings
✔ NOW includes:
    ✔ /push_event  (main.py -> backend)
    ✔ /events/stream (backend -> frontend via SSE)
--------------------------------
"""

import os
import sys
import subprocess
import signal
import time
from flask import Flask, request, jsonify, Response
from flask_cors import CORS

# NEW IMPORTS FOR EVENTS (MINIMAL ADD)
import json, queue, threading

BASE = os.path.dirname(os.path.abspath(__file__))

# --- PATHS FOR CALIBRATION ---
MODEL_DIR = os.path.join(BASE, "models")
PROFILE_DIR = os.path.join(BASE, "profiles")
os.makedirs(MODEL_DIR, exist_ok=True)
os.makedirs(PROFILE_DIR, exist_ok=True)

app = Flask(__name__)
CORS(app)

exam_process = None
exam_roll = None

# ==============================
#  EVENT STREAM QUEUES (ADDED)
# ==============================
EVENT_QUEUES = {}
LOCK = threading.Lock()

def get_queue(roll):
    with LOCK:
        if roll not in EVENT_QUEUES:
            EVENT_QUEUES[roll] = queue.Queue(maxsize=200)
        return EVENT_QUEUES[roll]

def remove_existing_for_user(user_id: str):
    """Remove old models/profiles for the user to avoid stale results."""
    # models
    gx = os.path.join(MODEL_DIR, f"{user_id}_gx.pkl")
    gy = os.path.join(MODEL_DIR, f"{user_id}_gy.pkl")
    pf = os.path.join(PROFILE_DIR, f"{user_id}_meta.json")
    for p in (gx, gy, pf):
        try:
            if os.path.exists(p):
                os.remove(p)
        except Exception:
            pass

# ------------------------------
# HOME
# ------------------------------
@app.route("/")
def home():
    return {"ok": True, "message": "PROCTOR.AI Backend Running"}

# ------------------------------
# START EXAM
# ------------------------------
@app.route("/start_exam", methods=["POST"])
def start_exam():
    global exam_process, exam_roll

    data = request.json or {}
    roll = data.get("roll")
    camera = data.get("camera", 0)

    if not roll:
        return {"ok": False, "error": "roll missing"}

    if exam_process:
        return {"ok": False, "error": "Exam already running"}

    exe = sys.executable
    main_py = os.path.join(BASE, "main.py")

    if not os.path.exists(main_py):
        return {"ok": False, "error": "main.py not found"}

    cmd = [exe, main_py, "--roll", str(roll), "--camera", str(camera), "--port", "5002"]

    try:
        exam_process = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        )
        exam_roll = roll
        return {"ok": True, "roll": roll, "pid": exam_process.pid}
    except Exception as e:
        return {"ok": False, "error": str(e)}

# ------------------------------
# STOP EXAM
# ------------------------------
@app.route("/stop_exam", methods=["POST"])
def stop_exam():
    global exam_process, exam_roll

    if not exam_process:
        return {"ok": False, "error": "No exam running"}

    try:
        if os.name == "nt":
            exam_process.terminate()
        else:
            os.kill(exam_process.pid, signal.SIGTERM)
        exam_process = None
        r = exam_roll
        exam_roll = None
        return {"ok": True, "stopped": r}
    except Exception as e:
        return {"ok": False, "error": str(e)}

# ------------------------------
# EXAM STATUS
# ------------------------------
@app.route("/status", methods=["GET"])
def status():
    if not exam_process:
        return {"ok": True, "running": False}

    running = exam_process.poll() is None
    return {
        "ok": True,
        "running": running,
        "pid": exam_process.pid,
        "roll": exam_roll
    }

# ------------------------------
# UPLOAD RECORDING
# ------------------------------
@app.route("/upload_recording", methods=["POST"])
def upload_recording():
    file = request.files.get("file")
    if not file:
        return {"ok": False, "msg": "no file"}

    save_dir = os.path.join(BASE, "recordings")
    os.makedirs(save_dir, exist_ok=True)

    filename = f"uploaded_{int(time.time()*1000)}.webm"
    file.save(os.path.join(save_dir, filename))

    return {"ok": True, "filename": filename}

# ======================================================
#   CALIBRATION ENDPOINTS (Merged from calib_service.py)
# ======================================================

@app.route("/calibration/start", methods=["POST"])
def start_calibration():
    data = request.json or {}
    user_id = str(data.get("userId") or "anon")

    # Remove stale outputs BEFORE launching
    remove_existing_for_user(user_id)

    # record server start time (float seconds)
    start_time = time.time()

    python_exec = sys.executable
    script_path = os.path.join(BASE, "calibrator.py")

    try:
        # Launch calibrator asynchronously
        subprocess.Popen([python_exec, script_path, "--user", user_id], cwd=BASE)
        return jsonify({"ok": True, "start_time": start_time})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500

@app.route("/check_profile", methods=["GET"])
def check_profile():
    user_id = str(request.args.get("userId") or "anon")
    pf = os.path.join(PROFILE_DIR, f"{user_id}_meta.json")
    if not os.path.exists(pf):
        return jsonify({"ok": True, "profile": None})
    try:
        with open(pf, "r") as f:
            data = json.load(f)
        return jsonify({"ok": True, "profile": data})
    except Exception:
        return jsonify({"ok": False, "error": "read_error"}), 500

# ======================================================
#   REAL-TIME EVENTS (ADDED, MINIMAL, DO NOT MODIFY)
# ======================================================

# RECEIVE EVENTS FROM main.py
@app.route("/push_event", methods=["POST"])
def push_event():
    data = request.json or {}
    roll = str(data.get("roll") or "unknown")
    event = data.get("event") or {}

    try:
        q = get_queue(roll)
        try:
            q.put_nowait(json.dumps(event))
        except queue.Full:
            pass
        return {"ok": True}
    except Exception as e:
        return {"ok": False, "error": str(e)}, 500


# FRONTEND SUBSCRIBES HERE (SSE)
@app.route("/events/stream")
def events_stream():
    roll = request.args.get("roll") or "unknown"
    q = get_queue(roll)

    def generator():
        while True:
            try:
                ev = q.get(timeout=20)
                yield f"data: {ev}\n\n"
            except queue.Empty:
                yield ": ping\n\n"
            except GeneratorExit:
                break

    return Response(generator(), mimetype="text/event-stream")


# ------------------------------
# ENTRY
# ------------------------------
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5002, debug=False)
