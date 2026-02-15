# Proctor AI

A proctored examination platform that combines real-time monitoring, evidence capture, and post-exam review. The goal is to make technical rounds fair by discouraging cheating and giving deserving candidates a level playing field.

## Story / Inspiration

During my placement season (on-campus and off-campus), companies ran technical rounds for initial shortlisting. I saw strong candidates get filtered out while some candidates who rarely coded still advanced by exploiting loopholes. That experience led to this project: a proctoring system focused on integrity so the deserving candidates get what they deserve.

## What This Project Does

Exam Sync Pro provides:
- Live proctoring signals (tab switches, forbidden shortcuts, suspicious apps, screen recorders, etc.)
- Automated AI-assisted detections (gaze, audio + lip activity, phone/person in frame)
- Continuous evidence capture (screen + webcam recording)
- Event logging and review for post-exam auditing

## Key Features

### Proctoring & Security Signals
- **Fullscreen enforcement** with violation logging
- **Window/tab switches** detection
- **Suspicious window / external browser detection**
- **Remote access detection**
- **Screen sharing / monitor change detection**
- **Forbidden shortcut detection** (ALT+TAB, WIN key, CTRL+SHIFT+I, etc.)
- **Screenshot attempts**
  - Hotkey detection (PrintScreen / Win+Shift+S)
  - Screenshot file creation detection (Desktop / Pictures / Screenshots)
  - Clipboard image detection
- **Screen recorder detection** (common recorder processes)

### AI-Assisted Monitoring
- **Gaze tracking** to detect looking away from the screen
- **Phone detection** in camera view
- **Multiple people / no face detection**
- **Audio + lip movement detection**
  - Speaking warnings
  - Audio without mouth movement
  - Silent mouthing detection

### Evidence Capture
- **Screen recording** (with ffmpeg fallback and OpenCV fallback)
- **Webcam recording**
- **Event stream + logs** for review

## Architecture Overview

```
frontend/  -> student UI flow
backend/   -> calibration, proctoring engine, event server
```

### Backend Highlights
- `backend/server.py`
  - REST endpoints: start/stop exam, status, SSE event stream
  - Event logging and storage
- `backend/main.py`
  - Orchestrates detectors and recorders
  - Pushes events to server for live updates
- `backend/calibrator.py`
  - Eye-tracking calibration using MediaPipe + Tkinter
- `backend/modules/*`
  - Gaze detector
  - Lip/audio detector
  - Phone/person detector
  - Screen monitor
  - Remote monitor
  - System security monitor (shortcuts, screenshots, recorders)

### Frontend Highlights
- Student onboarding flow
- Permissions + environment checks
- Calibration flow
- Exam screen with live warnings
- Finish screen

## Event Types Tracked (examples)

- `gaze_warning`, `gaze_unavailable`, `gaze_flag`
- `phone_detected`, `multi_person`, `no_face`
- `speaking_warning`, `silent_mouthing_warning`, `audio_no_mouth_warning`
- `window_switched`, `left_exam_window`, `suspicious_window`
- `external_browser_opened`, `monitor_changed`
- `forbidden_shortcut`, `screenshot_hotkey`, `screenshot_file_created`, `clipboard_image`
- `recorder_detected`, `remote_access_detected`

## Recordings and Logs

- **Screen recordings**: `backend/recordings/`
- **Webcam recordings**: `backend/recordings/`
- **Event logs**: `backend/events/`

These assets can be reviewed after the exam to verify suspicious behavior.

⚠️ **Note:** AI-based remote access fallback requires setting your own `GENAI_API_KEY` environment variable.

## Future Improvements

- **Dual-device angle**: ask candidates to place a phone camera facing the laptop so both angles are monitored.
- **Dual-monitor enforcement**: detect and restrict multi-monitor usage with stricter policies.
- **Improved browser integration**: dedicated kiosk or lockdown browser mode.
- **Enhanced ML models**: more robust gaze and object detection.

## Setup (High Level)

1. Start the backend server
2. Start the frontend
3. Run calibration
4. Start exam (modules activate only after the exam URL is entered)

## Installation

### Prerequisites
- Python 3.10+ (backend)
- Node.js 18+ (frontend)
- ffmpeg on PATH (recommended for screen recording)

### Backend
```bash
cd backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python server.py
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

## Usage

1. Open the frontend in your browser (default: `http://localhost:8080`).
2. Complete the student flow:
   - Personal Details
   - Permissions
   - Environment Check
   - Calibration
   - Enter Exam URL
3. The proctoring engine starts after you submit the exam URL.
4. During the exam, warnings appear in the UI and events are logged.
5. After finishing, review:
   - `backend/events/` for event logs
   - `backend/recordings/` for screen/webcam recordings

## Disclaimer

No proctoring system is perfect. This platform reduces cheating opportunities and improves fairness, but motivated candidates can still attempt to bypass checks. Continuous improvements and layered enforcement reduce risk over time.

---

If you want, I can add detailed installation steps, environment variables, or deployment instructions.
