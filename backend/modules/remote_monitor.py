# modules/remote_monitor.py
"""
Remote + Blacklist Monitor (CLEAN MODE-C VERSION)
-------------------------------------------------
- Detect remote desktop tools
- Detect screen-sharing apps
- Detect blacklisted background apps
- Detect suspicious network ports
- AI fallback only for unknown network-active processes
- Unified event format:
    {
      "type": "...",
      "source": "remote_monitor",
      "timestamp": "HH:MM:SS",
      "details": {...}
    }
"""

import time
import threading
import subprocess
import psutil
from datetime import datetime

# Optional Gemini
try:
    import google.generativeai as genai
except:
    genai = None

GENAI_API_KEY = ""   # put key ONLY if you want AI fallback


# -------------------------
# CONFIG
# -------------------------
SCAN_INTERVAL = 7 * 60   # deep scan every 7 mins
QUICK_INTERVAL = 5       # quick network scan

# Remote desktop tools
REMOTE_TOOL_NAMES = {
    "mstsc.exe", "rdpclip.exe", "quickassist.exe",
    "teamviewer.exe", "tv_x64.exe",
    "anydesk.exe", "anydesk_service.exe",
    "rcclient.exe", "rcservice.exe",
    "anyviewer.exe", "anyviewer_service.exe", "anyviewer_agent.exe",
    "chrome_remote_desktop_host.exe",
    "rustdesk.exe",
    "winvnc.exe", "ultravnc.exe", "tightvnc.exe",
    "parsec.exe", "splashtop.exe", "ammyy.exe", "zoomer.exe"
}

# Blacklisted apps
BLACKLISTED_APPS = {
    "discord.exe", "discordcanary.exe",
    "obs64.exe", "obs32.exe",
    "vlc.exe",
    "telegram.exe", "telegramdesktop.exe",
    "skype.exe",
    "zoom.exe", "zoomlauncher.exe",
    "teamviewer.exe", "anydesk.exe",
    "chrome_remote_desktop_host.exe", "remmina.exe"
}

# Suspicious ports
REMOTE_PORTS = {3389, 5938, 6568, 27036, 7457}

# Whitelist
WHITELIST = {
    "system", "svchost.exe", "explorer.exe",
    "chrome.exe", "msedge.exe",
    "python.exe", "conhost.exe", "services.exe","exam-proctor.exe", "electron.exe"

}


# -------------------------
# Helpers
# -------------------------
def ts():
    return time.strftime("%H:%M:%S", time.localtime())


def get_process_table():
    table = {}
    try:
        out = subprocess.check_output("tasklist /v", shell=True,
                                      encoding="utf-8", errors="ignore")
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[0].lower().endswith(".exe"):
                table[parts[1]] = parts[0].lower()
    except:
        for p in psutil.process_iter(["pid", "name"]):
            try:
                name = (p.info["name"] or "").lower()
                table[str(p.pid)] = name
            except:
                pass
    return table


def get_connections():
    out = []
    try:
        for c in psutil.net_connections():
            if c.status == psutil.CONN_ESTABLISHED and c.pid:
                lp = c.laddr.port if c.laddr else None
                rp = c.raddr.port if c.raddr else None
                out.append((str(c.pid), lp, rp))
    except:
        pass
    return out


def ask_ai(pname):
    if not GENAI_API_KEY or genai is None:
        return {"classification": "UNKNOWN", "reason": "no_api"}

    try:
        genai.configure(api_key=GENAI_API_KEY)
        model = genai.GenerativeModel("models/gemini-2.5-flash")

        prompt = f"""
Is '{pname}' a remote desktop / remote control / RAT / screen sharing tool?
Reply JSON only:
{{"classification":"REMOTE" or "SAFE","reason":"..."}}
"""
        r = model.generate_content(prompt)
        return eval(r.text)
    except:
        return {"classification": "ERROR", "reason": "AI_failure"}


# -------------------------
# CLEAN REMOTE MONITOR
# -------------------------
class RemoteMonitor(threading.Thread):
    def __init__(self, callback_event):
        super().__init__(daemon=True)
        self.callback = callback_event
        self.running = True
        self.last_deep_scan = 0

    # Emit unified event format
    def _emit(self, etype, **details):
        event = {
            "type": etype,
            "source": "remote_monitor",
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
                proc_table = get_process_table()
                conns = get_connections()

                # QUICK PASS ------------------------------------------------
                for pid_s, lport, rport in conns:
                    pname = proc_table.get(pid_s, "unknown.exe").lower()

                    # 1) known remote tool
                    if pname in REMOTE_TOOL_NAMES:
                        self._emit("remote_access_detected",
                                   process=pname, pid=pid_s,
                                   reason="local_signature")
                        continue

                    # 2) blacklisted app
                    if pname in BLACKLISTED_APPS:
                        self._emit("blacklisted_process_running",
                                   process=pname, pid=pid_s,
                                   reason="blacklist_match")
                        continue

                    # 3) suspicious port
                    if (lport in REMOTE_PORTS) or (rport in REMOTE_PORTS):
                        self._emit("suspicious_network",
                                   process=pname, pid=pid_s,
                                   ports=f"{lport}->{rport}")
                        continue

                # DEEP PASS -------------------------------------------------
                now = time.time()
                if now - self.last_deep_scan >= SCAN_INTERVAL:
                    self.deep_scan(proc_table, conns)
                    self.last_deep_scan = now

            except:
                pass

            time.sleep(QUICK_INTERVAL)

    # Deep scan (rare)
    def deep_scan(self, proc_table, conns):
        # 1) blacklisted but not network-active
        for pid_s, pname in proc_table.items():
            if pname in BLACKLISTED_APPS:
                self._emit("blacklisted_process_running",
                           process=pname, pid=pid_s,
                           reason="blacklist_no_net")

        # 2) AI fallback for unknown network-active
        for pid_s, lport, rport in conns:
            pname = proc_table.get(pid_s, "unknown.exe").lower()

            if pname in REMOTE_TOOL_NAMES or pname in WHITELIST or pname in BLACKLISTED_APPS:
                continue

            result = ask_ai(pname)
            if result.get("classification") == "REMOTE":
                self._emit("remote_access_detected",
                           process=pname, pid=pid_s,
                           reason="ai_confirmed")

    def stop(self):
        self.running = False
