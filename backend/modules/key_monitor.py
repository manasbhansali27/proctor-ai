"""
SystemSecurityMonitor — PROCTOR.AI
-----------------------------------
Merged Module:
    ✔ OLD KeyMonitor
    ✔ ScreenSecurityMonitor

Detects:
    • Forbidden shortcuts (ALT+TAB, WIN, ALT+F4, CTRL+SHIFT+I, etc.)
    • Screenshot hotkeys (PrintScreen, Win+Shift+S)
    • Clipboard image screenshots
    • Screenshot files created (Desktop / Pictures / Screenshots)
    • Snipping tool activation
    • Screen recording tools (OBS, Bandicam, ShareX, scrcpy, etc.)

Runs on ONE thread → lightweight.
"""

import time
import threading
import os
import psutil

try:
    import keyboard
except:
    keyboard = None

# pillow image test (clipboard)
try:
    from PIL import ImageGrab
except:
    ImageGrab = None


# ======================================================
# CONFIG
# ======================================================
CHECK_INTERVAL = 1.0   # periodic scan for screenshots/recorders

FORBIDDEN_SHORTCUTS = {
    "alt+tab": "Window Switch",
    "alt+esc": "Window Cycle",
    "windows": "WIN Key",
    "windows+tab": "Task View",
    "ctrl+shift+esc": "Task Manager",
    "alt+f4": "Close Window",
    "win+r": "Run Box",
    "f12": "DevTools",
    "ctrl+shift+i": "Inspect",
    "ctrl+shift+j": "Browser Console",
    "ctrl+n": "New Window",
    "ctrl+shift+n": "Incognito Window",
}

# screen recorders
RECORDER_PROCESSES = [
    "obs64.exe", "obs32.exe",
    "bandicam.exe",
    "sharex.exe",
    "camtasia.exe",
    "screenrecorder.exe",
    "scrcpy.exe",
]

# screenshot directories
WATCH_DIRS = [
    os.path.expanduser("~/Desktop"),
    os.path.expanduser("~/Pictures"),
    os.path.expanduser("~/Pictures/Screenshots")
]


# ======================================================
# HELPER FUNCTIONS
# ======================================================
def ts():
    return time.strftime("%H:%M:%S", time.localtime())


def list_files_safe(folder):
    try:
        return {os.path.join(folder, f) for f in os.listdir(folder)}
    except:
        return set()


# ======================================================
# MERGED SYSTEM SECURITY MONITOR
# ======================================================
class SystemSecurityMonitor(threading.Thread):

    def __init__(self, callback_event):
        super().__init__(daemon=True)
        self.callback = callback_event
        self.running = True

        # track last screenshot files
        self.last_files = set()
        for f in WATCH_DIRS:
            self.last_files |= list_files_safe(f)

        # hotkey cooldowns
        self.last_hotkey_ts = {}

        # clipboard image dedupe
        self._last_clipboard_sig = None
        self._clipboard_has_image = False

        # register forbidden shortcuts
        self._register_hotkeys()

    # --------------------------------------------------
    # Register hotkeys
    # --------------------------------------------------
    def _register_hotkeys(self):
        if keyboard is None:
            print("[SystemSecurityMonitor] keyboard module missing")
            return

        for combo, label in FORBIDDEN_SHORTCUTS.items():
            try:
                keyboard.add_hotkey(combo, lambda c=combo: self._trigger_forbidden_hotkey(c))
            except:
                pass

        # Screenshot hotkeys
        try:
            keyboard.add_hotkey("print_screen", lambda: self._trigger_screenshot_hotkey("PrintScreen"))
            keyboard.add_hotkey("alt+print_screen", lambda: self._trigger_screenshot_hotkey("Alt+PrintScreen"))
            keyboard.add_hotkey("shift+print_screen", lambda: self._trigger_screenshot_hotkey("Shift+PrintScreen"))
            keyboard.add_hotkey("win+shift+s", lambda: self._trigger_screenshot_hotkey("Win+Shift+S"))
        except:
            pass

    # --------------------------------------------------
    # Trigger forbidden shortcut
    # --------------------------------------------------
    def _trigger_forbidden_hotkey(self, combo):
        now = time.time()
        if now - self.last_hotkey_ts.get(combo, 0) < 2:
            return
        self.last_hotkey_ts[combo] = now

        self._emit("forbidden_shortcut", hotkey=combo, label=FORBIDDEN_SHORTCUTS.get(combo, combo))

    # --------------------------------------------------
    # Screenshot hotkey
    # --------------------------------------------------
    def _trigger_screenshot_hotkey(self, hotkey):
        self._emit("screenshot_hotkey", hotkey=hotkey)

    # --------------------------------------------------
    # Emit event
    # --------------------------------------------------
    def _emit(self, etype, **details):
        ev = {
            "type": etype,
            "source": "system_security_monitor",
            "timestamp": ts(),
            "details": details
        }
        try:
            self.callback(ev)
        except:
            pass

    # --------------------------------------------------
    # Check clipboard for image
    # --------------------------------------------------
    def check_clipboard_image(self):
        if ImageGrab is None:
            return
        try:
            img = ImageGrab.grabclipboard()
            if hasattr(img, "size"):
                sig = (img.size, getattr(img, "mode", None))
                if self._clipboard_has_image and self._last_clipboard_sig == sig:
                    return
                self._clipboard_has_image = True
                self._last_clipboard_sig = sig
                self._emit("clipboard_image", size=str(img.size))
            else:
                self._clipboard_has_image = False
                self._last_clipboard_sig = None
        except:
            pass

    # --------------------------------------------------
    # Check screenshot file creation
    # --------------------------------------------------
    def check_screenshot_files(self):
        current = set()
        for folder in WATCH_DIRS:
            current |= list_files_safe(folder)

        new_files = current - self.last_files
        if new_files:
            for f in new_files:
                self._emit("screenshot_file_created", path=f)

        self.last_files = current

    # --------------------------------------------------
    # Check screen recorders running
    # --------------------------------------------------
    def check_recorders(self):
        for proc in psutil.process_iter(['name']):
            try:
                name = proc.info['name'].lower()
                if name in RECORDER_PROCESSES:
                    self._emit("recorder_detected", process=name)
            except:
                pass

    # --------------------------------------------------
    # MAIN LOOP
    # --------------------------------------------------
    def run(self):
        while self.running:
            try:
                self.check_clipboard_image()
                self.check_screenshot_files()
                self.check_recorders()
            except Exception as e:
                print("[SystemSecurityMonitor] Error:", e)

            time.sleep(CHECK_INTERVAL)

    # --------------------------------------------------
    # STOP THREAD
    # --------------------------------------------------
    def stop(self):
        self.running = False
