import { useEffect, useState } from "react";
import { Maximize } from "lucide-react";

export default function FullscreenGuard({
  children,
  stage = "unknown"
}: {
  children: React.ReactNode;
  stage?: string;
}) {
  const [active, setActive] = useState(!!document.fullscreenElement);
  const [violated, setViolated] = useState(false);

  useEffect(() => {
    function handleFsChange() {
      if (!document.fullscreenElement) {
        setActive(false);
        setViolated(true);

        // log to backend
        fetch("http://localhost:5002/log_events", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            type: "fullscreen_exit",
            stage,
            ts: Date.now(),
          }),
        });
      } else {
        setActive(true);
        setViolated(false);
      }
    }

    document.addEventListener("fullscreenchange", handleFsChange);
    return () =>
      document.removeEventListener("fullscreenchange", handleFsChange);
  }, [stage]);

  async function restoreFullscreen() {
    try {
      await document.documentElement.requestFullscreen();
    } catch (e) {
      console.warn("Unable to restore fullscreen", e);
    }
  }

  return (
    <div className="w-full h-full">
      {/* Show violation banner */}
      {violated && (
        <div className="w-full bg-red-600 text-white p-3 text-center flex items-center justify-center gap-2">
          <Maximize size={18} />
          <span>Fullscreen is required. Press below to return.</span>
          <button
            onClick={restoreFullscreen}
            className="ml-3 px-3 py-1 bg-white text-black font-semibold rounded"
          >
            Re-enter Fullscreen
          </button>
        </div>
      )}
      {/* Wrap page content */}
      <div className={`${violated ? "opacity-50 pointer-events-none" : ""}`}>
        {children}
      </div>
    </div>
  );
}
