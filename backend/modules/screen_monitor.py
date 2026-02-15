"""
modules/screen_monitor.py
--------------------------
Screen Monitor — PROCTOR.AI Secure Exam Version

Monitors:
  • Window switching
  • Active application changes
  • Suspicious apps (WhatsApp, Discord, Anydesk, OBS, etc.)
  • External browsers opened
  • Leaving the PROCTOR.AI exam window
  • Monitor plug/unplug

This version supports:
  ✔ Dynamic exam window title (set at runtime)
  ✔ Clean callback events
  ✔ No false positives during testing (unless exam title mismatch)
"""

import time
import threading
import psutil
import win32gui
import win32api
import win32process


# -------------------------
# CONFIG
# -------------------------
CHECK_INTERVAL = 1            # fast check
PERIODIC_INTERVAL = 10        # deep periodic check

# Apps considered suspicious
SUSPICIOUS_KEYWORDS = [
    "whatsapp", "telegram", "discord", "snapchat",
    "facebook", "instagram",
    "obs", "record",
    "teamviewer", "anydesk", "anyviewer",
    "vnc", "rustdesk", "remote",
    "zoom", "skype"
]

# Browsers students should NOT open
BLOCKED_BROWSERS = {
    "chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe"
}


# -------------------------
# UTILS
# -------------------------
def ts():
    return time.strftime("%H:%M:%S", time.localtime())


def get_active_title():
    """Return the foreground window's title."""
    try:
        hwnd = win32gui.GetForegroundWindow()
        if hwnd:
            return win32gui.GetWindowText(hwnd) or ""
    except:
        pass
    return ""


def get_active_process():
    """Return .exe name of active window."""
    try:
        hwnd = win32gui.GetForegroundWindow()
        if hwnd == 0:
            return ""
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        p = psutil.Process(pid)
        return (p.name() or "").lower()
    except:
        return ""


def monitor_count():
    """Return number of connected monitors."""
    try:
        return win32api.GetSystemMetrics(80)
    except:
        return 1


# -------------------------
# Screen Monitor CLASS
# -------------------------
class ScreenMonitor(threading.Thread):
    def __init__(self, callback_event, exam_window_title=None):
        """
        exam_window_title:
            The EXACT title of the secure exam window.
            If None → left_exam_window will not be triggered.
        """
        super().__init__(daemon=True)
        self.callback = callback_event
        self.exam_title = exam_window_title.lower() if exam_window_title else None

        self.running = True
        self.last_title = ""
        self.last_monitor_count = monitor_count()
        self.last_periodic = 0

    # allow orchestrator/app to update exam window title dynamically
    def set_exam_window_title(self, title: str):
        self.exam_title = title.lower() if title else None

    # unified event structure
    def _emit(self, etype, **details):
        event = {
            "type": etype,
            "source": "screen_monitor",
            "timestamp": ts(),
            "details": details
        }
        try:
            self.callback(event)
        except:
            pass

    def run(self):
        while self.running:
            try:
                title = get_active_title()
                pname = get_active_process()
                mcount = monitor_count()

                # ---------------------------------------------------
                # 1) WINDOW SWITCH
                # ---------------------------------------------------
                if title != self.last_title:
                    self._emit(
                        "window_switched",
                        old_title=self.last_title,
                        new_title=title,
                        process=pname
                    )
                    self.last_title = title

                # ---------------------------------------------------
                # 2) MONITOR COUNT CHANGE (plug/unplug)
                # ---------------------------------------------------
                if mcount != self.last_monitor_count:
                    self._emit(
                        "monitor_changed",
                        old_count=self.last_monitor_count,
                        new_count=mcount
                    )
                    self.last_monitor_count = mcount

                # ---------------------------------------------------
                # 3) Suspicious active window
                # ---------------------------------------------------
                lowtitle = title.lower()
                if any(kw in lowtitle or kw in pname for kw in SUSPICIOUS_KEYWORDS):
                    self._emit(
                        "suspicious_window",
                        process=pname,
                        title=title
                    )

                # ---------------------------------------------------
                # 4) Periodic exam-window safety check
                # ---------------------------------------------------
                now = time.time()
                if now - self.last_periodic >= PERIODIC_INTERVAL:
                    self._periodic_check(title, pname)
                    self.last_periodic = now

            except Exception as e:
                # prevent full thread crash
                print("[ScreenMonitor] Error:", e)

            time.sleep(CHECK_INTERVAL)

    # periodic safety checks
    def _periodic_check(self, title, pname):
        # --------------- EXAM WINDOW CHECK ---------------
        if self.exam_title:
            # check exact match OR contains
            if not title or self.exam_title not in title.lower():
                self._emit(
                    "left_exam_window",
                    title=title,
                    process=pname
                )

        # --------------- EXTERNAL BROWSER CHECK ---------------
        if pname in BLOCKED_BROWSERS:
            self._emit(
                "external_browser_opened",
                process=pname,
                title=title
            )

    def stop(self):
        self.running = False
