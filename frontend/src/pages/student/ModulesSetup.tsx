import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { CheckCircle2, Loader2, AlertCircle } from "lucide-react";
import FullscreenGuard from "@/components/FullscreenGuard";
import { api } from "@/utils/api";

export default function ModulesSetup() {
  const navigate = useNavigate();

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [ready, setReady] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string>("Preparing...");

  const roll = localStorage.getItem("roll");

  useEffect(() => {
    if (!roll) {
      setError("Roll ID missing. Please redo calibration.");
      return;
    }

    async function init() {
      setBusy(true);
      try {
        const p = await api.checkProfile(roll);
        if (!p.ok || !p.profile) {
          setError("Calibration not found. Please redo calibration.");
          return;
        }
        setReady(true);
        setStatusMsg("Calibration found. Ready to start exam.");
      } catch (e) {
        setError("Initialization failed");
      }
      setBusy(false);
    }

    init();
  }, [roll]);

  async function handleStart() {
    if (!roll) return;

    setBusy(true);
    setStatusMsg("Starting exam...");
    const res = await api.startExam(roll, 0);

    if (!res.ok) {
      setError(res.error);
      setBusy(false);
      return;
    }

    setStatusMsg("Exam started.");
    setTimeout(() => navigate("/student/test-link"), 600);
  }

  return (
    <FullscreenGuard stage="modules">
      <div className="app-shell">
        <Card className="surface-card max-w-3xl">
          <div className="space-y-6">
            <div>
              <p className="text-sm font-medium text-muted-foreground">Step 5 of 6</p>
              <h1 className="section-title">Proctor Engine</h1>
              <p className="section-subtitle">
                We will verify your calibration and start the proctoring services.
              </p>
            </div>

            {error && (
              <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700 flex items-center gap-2">
                <AlertCircle size={18} /> {error}
              </div>
            )}

            <div className="rounded-2xl border bg-white/80 p-5">
              <div className="flex items-center justify-between">
                <div>
                  <div className="font-medium">Proctor Engine</div>
                  <div className="text-sm text-muted-foreground">
                    Backend will record and monitor your session.
                  </div>
                </div>
                <div>
                  {busy ? (
                    <Loader2 className="animate-spin text-primary" />
                  ) : (
                    <CheckCircle2 className="text-green-600" />
                  )}
                </div>
              </div>

              <div className="mt-4 text-sm text-muted-foreground">
                <strong>Status:</strong> {statusMsg}
              </div>
            </div>

            <div className="flex flex-col gap-3 md:flex-row">
              <div className="info-strip md:flex-1">
                Starting the exam will open the test in fullscreen with monitoring enabled.
              </div>
              <Button disabled={!ready || busy} onClick={handleStart} className="md:w-56 py-6 text-base">
                {busy ? "Starting..." : "Start Exam"}
              </Button>
            </div>
          </div>
        </Card>
      </div>
    </FullscreenGuard>
  );
}
