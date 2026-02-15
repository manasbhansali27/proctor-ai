#!/usr/bin/env python3
"""
server.py — unified backend with SSE event streaming and clean stop flag
- /start_exam, /stop_exam, /status
- /log_events (batch)
- /push_event (main.py -> server live push)
- /events_stream?roll=... (SSE for frontend)
- record/event file serving
"""
import os
import time
import json
import sys
import signal
import subprocess
from datetime import datetime
from threading import Thread
from queue import Queue, Empty
from collections import defaultdict

from flask import Flask, request, jsonify, Response, send_from_directory
from flask_cors import CORS

BASE = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(BASE, "models")
PROFILE_DIR = os.path.join(BASE, "profiles")
RECORD_DIR = os.path.join(BASE, "recordings")
EVENT_DIR = os.path.join(BASE, "events")
STOP_FLAG = os.path.join(BASE, "STOP_FLAG")

for d in (MODEL_DIR, PROFILE_DIR, RECORD_DIR, EVENT_DIR):
    os.makedirs(d, exist_ok=True)

app = Flask(__name__)
CORS(app)

# exam process control
exam_process = None
exam_roll = None

# in-memory event queues for SSE streaming per roll
EVENT_QUEUES = defaultdict(Queue)

# ---------------------------------------------------------
# Calibration endpoints (unchanged)
# ---------------------------------------------------------
def remove_existing(uid):
    for f in [
        os.path.join(MODEL_DIR, f"{uid}_gx.pkl"),
        os.path.join(MODEL_DIR, f"{uid}_gy.pkl"),
        os.path.join(PROFILE_DIR, f"{uid}_meta.json"),
    ]:
        if os.path.exists(f):
            try: os.remove(f)
            except: pass

@app.route("/calibration/start", methods=["POST"])
def calibration_start():
    data = request.json or {}
    uid = str(data.get("userId"))
    camera = data.get("camera", 0)
    remove_existing(uid)
    script = os.path.join(BASE, "calibrator.py")
    python = sys.executable
    subprocess.Popen([python, script, "--user", uid, "--camera", str(camera)], cwd=BASE)
    return {"ok": True, "start_time": time.time()}

@app.route("/check_profile", methods=["GET"])
def check_profile():
    uid = str(request.args.get("userId"))
    pf = os.path.join(PROFILE_DIR, f"{uid}_meta.json")
    if not os.path.exists(pf):
        return {"ok": True, "profile": None}
    try:
        with open(pf, "r") as fh:
            return {"ok": True, "profile": json.load(fh)}
    except:
        return {"ok": False, "error": "read_error"}

# ---------------------------------------------------------
# Start / stop / status
# ---------------------------------------------------------
@app.route("/start_exam", methods=["POST"])
def start_exam():
    global exam_process, exam_roll

    if exam_process:
        return {"ok": False, "error": "Exam already running"}

    data = request.json or {}
    roll = str(data.get("roll"))
    camera = int(data.get("camera", 0))

    if not roll:
        return {"ok": False, "error": "roll missing"}

    profile_path = os.path.join(PROFILE_DIR, f"{roll}_meta.json")
    if not os.path.exists(profile_path):
        return {"ok": False, "error": "Calibration missing for this roll"}

    main_py = os.path.join(BASE, "main.py")
    python = sys.executable
    cmd = [python, main_py, "--roll", roll, "--camera", str(camera)]

    # remove old STOP_FLAG
    if os.path.exists(STOP_FLAG):
        try: os.remove(STOP_FLAG)
        except: pass

    # start main.py (let its stdout/stderr stream to terminal)
    exam_process = subprocess.Popen(
        cmd,
        cwd=BASE,
        stdout=sys.stdout,
        stderr=sys.stderr,
        text=True,
    )
    exam_roll = roll

    # small wait to detect immediate crash
    time.sleep(0.7)
    if exam_process.poll() is not None:
        return {"ok": False, "error": "main.py crashed at startup"}

    print(f"✅ main.py started successfully (PID={exam_process.pid})")
    return {"ok": True, "pid": exam_process.pid, "roll": roll}

@app.route("/stop_exam", methods=["POST"])
def stop_exam():
    global exam_process, exam_roll

    if not exam_process:
        return {"ok": False, "error": "No active exam"}

    # write STOP_FLAG for graceful shutdown
    with open(STOP_FLAG, "w") as f:
        f.write("stop")

    print("🛑 STOP FLAG CREATED. Waiting for main.py to shutdown…")

    # wait for a short time for graceful exit
    for _ in range(10):
        time.sleep(0.5)
        if exam_process.poll() is not None:
            break

    # If still alive, terminate then hard kill if needed
    if exam_process.poll() is None:
        print("⚠️ Force-killing main.py…")
        try:
            exam_process.terminate()
        except:
            pass
        for _ in range(6):
            time.sleep(0.5)
            if exam_process.poll() is not None:
                break
        if exam_process.poll() is None:
            try:
                exam_process.kill()
            except:
                pass

    # cleanup stop flag if main.py didn't
    try:
        if os.path.exists(STOP_FLAG):
            os.remove(STOP_FLAG)
    except:
        pass

    exam_process = None
    ended = exam_roll
    exam_roll = None

    return {"ok": True, "stopped": ended}

@app.route("/status")
def status():
    if not exam_process:
        return {"ok": True, "running": False}
    return {"ok": True, "running": exam_process.poll() is None, "pid": exam_process.pid, "roll": exam_roll}

# ---------------------------------------------------------
# Event logging: batch append (existing) and single push for live
# ---------------------------------------------------------
def _safe_event_fname(roll):
    return f"events_{roll}_{int(time.time())}.json"

@app.route("/log_events", methods=["POST"])
def log_events():
    data = request.json or {}
    roll = data.get("roll")
    events = data.get("events")
    if not roll or not isinstance(events, list):
        return {"ok": False, "error": "invalid request"}, 400
    files = sorted([f for f in os.listdir(EVENT_DIR) if f.startswith(f"events_{roll}_")])
    if files:
        latest = files[-1]
        path = os.path.join(EVENT_DIR, latest)
        try:
            payload = json.load(open(path))
        except:
            payload = {"roll": roll, "events": []}
    else:
        latest = _safe_event_fname(roll)
        path = os.path.join(EVENT_DIR, latest)
        payload = {"roll": roll, "events": []}
    payload["events"].extend(events)
    with open(path, "w") as fh:
        json.dump(payload, fh, indent=2)
    # push events to SSE queues as well
    q = EVENT_QUEUES[roll]
    for ev in events:
        q.put(ev)
    return {"ok": True, "file": latest}

@app.route("/push_event", methods=["POST"])
def push_event():
    """
    main.py calls this endpoint to push single events for immediate streaming.
    Body: { "roll": "...", "event": {...} }
    """
    data = request.json or {}
    roll = data.get("roll")
    ev = data.get("event")
    if not roll or not isinstance(ev, dict):
        return {"ok": False, "error": "invalid"}, 400

    # append to latest events file for roll (or create one)
    files = sorted([f for f in os.listdir(EVENT_DIR) if f.startswith(f"events_{roll}_")])
    if files:
        latest = files[-1]
        path = os.path.join(EVENT_DIR, latest)
        try:
            payload = json.load(open(path))
        except:
            payload = {"roll": roll, "events": []}
    else:
        latest = _safe_event_fname(roll)
        path = os.path.join(EVENT_DIR, latest)
        payload = {"roll": roll, "events": []}

    payload.setdefault("events", []).append(ev)
    with open(path, "w") as fh:
        json.dump(payload, fh, indent=2)

    # push to in-memory queue for SSE
    EVENT_QUEUES[roll].put(ev)
    return {"ok": True}

# ---------------------------------------------------------
# Server-Sent Events stream: /events/stream?roll=<roll>
# ---------------------------------------------------------
def sse_format(data: dict):
    # data: python dict -> JSON string
    return f"data: {json.dumps(data)}\n\n"

@app.route("/events/stream")
def events_stream():
    """
    SSE endpoint. Client connects with /events/stream?roll=32344
    """
    roll = request.args.get("roll")
    if not roll:
        return jsonify({"ok": False, "error": "roll required"}), 400

    q = EVENT_QUEUES[roll]

    def gen():
        # send an initial heartbeat
        yield ": connected\n\n"
        while True:
            try:
                ev = q.get(timeout=5.0)  # wait
                yield sse_format(ev)
            except Empty:
                # send keep-alive comment to prevent timeouts
                yield ": keep-alive\n\n"
                continue

    return Response(gen(), mimetype="text/event-stream")

# ---------------------------------------------------------
# Static file serving
# ---------------------------------------------------------
@app.route("/recordings/<path:filename>")
def recordings_file(filename):
    return send_from_directory(RECORD_DIR, filename)

@app.route("/events/<path:filename>")
def events_file(filename):
    return send_from_directory(EVENT_DIR, filename)

@app.route("/recordings_list")
def recordings_list():
    return {"ok": True, "files": sorted(os.listdir(RECORD_DIR))}

@app.route("/events_list")
def events_list():
    return {"ok": True, "files": sorted(os.listdir(EVENT_DIR))}

# ---------------------------------------------------------
# Run
# ---------------------------------------------------------
if __name__ == "__main__":
    print("🚀 PROCTOR.AI Backend running at http://localhost:5002")
    app.run(host="0.0.0.0", port=5002, debug=False)
