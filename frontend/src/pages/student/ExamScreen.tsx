// ExamScreen.tsx
import { useEffect, useState, useRef } from "react";
import { useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { AlertCircle } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/utils/api";

// MAP OF CLEAN ALERT TEXTS
const MESSAGE_MAP: Record<string, string> = {
  phone_detected: "Mobile phone detected.",
  multi_person: "Multiple people detected.",
  no_person: "Face not visible.",
  no_face: "Face not visible.",
  gaze_warning: "You looked away from the screen.",
  gaze_unavailable: "Face not tracked.",
  gaze_flag: "Repeated off-screen behavior detected.",
  silent_mouthing_warning: "Lip movement detected.",
  audio_no_mouth_warning: "Background speech detected.",
  speaking_warning: "Speaking detected.",
  continuous_speaking_flag: "Continuous speaking detected!",
  window_switched: "Window switched.",
  left_exam_window: "You left the exam window.",
  suspicious_window: "Suspicious application detected.",
  external_browser_opened: "External browser opened.",
  monitor_changed: "Monitor configuration changed.",
  forbidden_shortcut: "Forbidden shortcut detected.",
  screenshot_hotkey: "Screenshot attempt detected!",
  screenshot_file_created: "Screenshot detected.",
  clipboard_image: "Screenshot detected.",
  recorder_detected: "Screen recorder detected!",
  blacklisted_process_running: "Prohibited app running.",
  remote_access_detected: "Remote access detected.",
};

export default function ExamScreen() {
  const navigate = useNavigate();

  const [testLink] = useState(() => localStorage.getItem("testLink") || "");
  const [time, setTime] = useState(0);
  const [alerts, setAlerts] = useState(0);
  const [popups, setPopups] = useState<Array<{ id: string; msg: string }>>([]);
  const lastAlertRef = useRef<Record<string, number>>({});
  const popupTimeoutsRef = useRef<NodeJS.Timeout[]>([]);

  // ---------------------------------------------------
  //  SSE EVENT STREAM
  // ---------------------------------------------------
  useEffect(() => {
    const roll = localStorage.getItem("roll");
    if (!roll) return;

    const es = new EventSource(
      `http://localhost:5002/events/stream?roll=${encodeURIComponent(roll)}`
    );

    es.onmessage = (e) => {
      if (!e.data) return;
      try {
        const ev = JSON.parse(e.data);
        const type = ev.type || "";
        const msg = MESSAGE_MAP[type] || "Suspicious activity detected.";

        // Debounce same message (prevent continuous flagging)
        const now = Date.now();
        const last = lastAlertRef.current[msg];
        if (last && now - last < 5000) return;
        lastAlertRef.current[msg] = now;

        // TOAST ALWAYS
        toast.warning(msg);
        setAlerts((prev) => prev + 1);

        // SHOW STACKED POPUPS FOR ALL ALERTS
        const id = `${now}-${Math.random().toString(36).slice(2, 7)}`;
        setPopups((prev) => [...prev, { id, msg }].slice(-5));
        const t = setTimeout(() => {
          setPopups((prev) => prev.filter((p) => p.id !== id));
        }, 3000);
        popupTimeoutsRef.current.push(t);
      } catch (err) {
        console.error("Event parse error:", err);
      }
    };

    return () => {
      es.close();
      popupTimeoutsRef.current.forEach((t) => clearTimeout(t));
      popupTimeoutsRef.current = [];
    };
  }, []);

  // ---------------------------------------------------
  // TIMER
  // ---------------------------------------------------
  useEffect(() => {
    const id = setInterval(() => setTime((t) => t + 1), 1000);
    return () => clearInterval(id);
  }, []);

  const formatTime = (seconds: number) => {
    const h = Math.floor(seconds / 3600);
    const m = Math.floor((seconds % 3600) / 60);
    const s = seconds % 60;
    return `${h.toString().padStart(2, "0")}:${m
      .toString()
      .padStart(2, "0")}:${s.toString().padStart(2, "0")}`;
  };

  // ---------------------------------------------------
  // STOP EXAM
  // ---------------------------------------------------
  const handleFinish = async () => {
    try {
      await api.stopExam();
    } catch {}

    try {
      await document.exitFullscreen();
    } catch {}

    navigate("/student/finish");
  };

  // ---------------------------------------------------
  return (
    <div className="fixed inset-0 bg-background">

      {/* POPUP — BOTTOM RIGHT, SLIDE IN / SLIDE OUT */}
      {popups.length > 0 && (
        <div className="fixed bottom-6 right-6 z-[9999] flex flex-col gap-2 items-end pointer-events-none">
          {popups.map((p) => (
            <div
              key={p.id}
              className="popup-animate"
              style={{
                backgroundColor: "#dc2626",
                color: "white",
                padding: "12px 18px",
                borderRadius: "10px",
                fontWeight: 600,
                fontSize: "15px",
                maxWidth: "260px",
                boxShadow: "0 8px 20px rgba(0,0,0,0.35)",
              }}
            >
              {p.msg}
            </div>
          ))}
        </div>
      )}

      {/* POPUP ANIMATION */}
      <style>
        {`
          .popup-animate {
            animation: popupSlideIn 0.35s ease-out,
                       popupSlideOut 0.35s ease-in 1.9s forwards;
          }

          @keyframes popupSlideIn {
            from {
              opacity: 0;
              transform: translateX(40px);
            }
            to {
              opacity: 1;
              transform: translateX(0);
            }
          }

          @keyframes popupSlideOut {
            from {
              opacity: 1;
              transform: translateX(0);
            }
            to {
              opacity: 0;
              transform: translateX(40px);
            }
          }
        `}
      </style>

      {/* TOP BAR */}
      <div className="absolute top-0 left-0 right-0 h-12 bg-card border-b flex items-center justify-between px-4 z-50">
        <div className="text-sm font-medium">{formatTime(time)}</div>

        <div className="flex items-center gap-2">
          {alerts > 0 && (
            <div className="flex items-center gap-1 text-warning">
              <AlertCircle className="h-4 w-4" />
              <span className="text-sm font-medium">{alerts}</span>
            </div>
          )}

          <Button size="sm" variant="destructive" onClick={handleFinish}>
            Finish Exam
          </Button>
        </div>
      </div>

      {/* EXAM FRAME */}
      <iframe
        src={testLink}
        className="w-full h-full pt-12"
        title="Exam"
        sandbox="allow-same-origin allow-scripts allow-forms"
      />
    </div>
  );
}
