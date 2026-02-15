// frontend/src/pages/student/EnvironmentCheck.tsx

import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Camera, Mic, CheckCircle, XCircle, Dot } from "lucide-react";
import { openCamera, openMic, stopStream } from "@/utils/media";
import { useNavigate } from "react-router-dom";
import FullscreenGuard from "@/components/FullscreenGuard";

export default function EnvironmentCheck() {
  const navigate = useNavigate();

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const camStreamRef = useRef<MediaStream | null>(null);
  const micStreamRef = useRef<MediaStream | null>(null);

  const [cameraStatus, setCameraStatus] = useState<"idle" | "ok" | "fail">("idle");
  const [micStatus, setMicStatus] = useState<"idle" | "ok" | "fail">("idle");

  const [fullscreenOK, setFullscreenOK] = useState(true);

  useEffect(() => {
    startCamera();
    startMic();
    return () => cleanup();
  }, []);

  async function startCamera() {
    try {
      const stream = await openCamera({ video: true });
      if (stream) {
        camStreamRef.current = stream;
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          await videoRef.current.play().catch(() => {});
        }
      }
    } catch {}
  }

  async function startMic() {
    try {
      const stream = await openMic({ audio: true });
      if (stream) {
        micStreamRef.current = stream;
      }
    } catch {}
  }

  function cleanup() {
    stopStream(camStreamRef.current);
    stopStream(micStreamRef.current);
    if (videoRef.current) videoRef.current.srcObject = null;
  }

  async function runCheck() {
    setCameraStatus(camStreamRef.current ? "ok" : "fail");
    setMicStatus(micStreamRef.current ? "ok" : "fail");
  }

  const allGood = cameraStatus === "ok" && micStatus === "ok" && fullscreenOK;

  return (
    <FullscreenGuard stage="environment-check">
      <div className="app-shell">
        <Card className="surface-card max-w-5xl">
          <div className="space-y-8">
            <div className="flex flex-col gap-3">
              <p className="text-sm font-medium text-muted-foreground">Step 3 of 5</p>
              <h1 className="section-title">Environment Check</h1>
              <p className="section-subtitle">
                Confirm your camera and microphone are working before the exam starts.
              </p>
            </div>

            <div className="info-strip">
              Keep your face visible and your microphone clear of background noise.
            </div>

            <div className="grid gap-5 md:grid-cols-[1.1fr_0.9fr]">
              <div className="space-y-4">
                <div className="flex items-center justify-between rounded-2xl border bg-white/80 p-5 shadow-sm">
                  <div className="flex items-center gap-3">
                    <Camera size={28} className="text-primary" />
                    <div>
                      <p className="font-medium">Camera Test</p>
                      <p className="text-sm text-muted-foreground">Live preview below</p>
                    </div>
                  </div>

                  {cameraStatus === "idle" && <Dot size={26} className="text-muted-foreground" />}
                  {cameraStatus === "ok" && (
                    <div className="flex items-center gap-1 text-green-600">
                      <CheckCircle size={20} /> OK
                    </div>
                  )}
                  {cameraStatus === "fail" && (
                    <div className="flex items-center gap-1 text-red-600">
                      <XCircle size={20} /> Fail
                    </div>
                  )}
                </div>

                <video
                  ref={videoRef}
                  className="h-64 w-full rounded-2xl border bg-black object-cover shadow-inner"
                  autoPlay
                  muted
                />
              </div>

              <div className="space-y-4">
                <div className="flex items-center justify-between rounded-2xl border bg-white/80 p-5 shadow-sm">
                  <div className="flex items-center gap-3">
                    <Mic size={28} className="text-primary" />
                    <div>
                      <p className="font-medium">Microphone Test</p>
                      <p className="text-sm text-muted-foreground">Audio check</p>
                    </div>
                  </div>

                  {micStatus === "idle" && <Dot size={26} className="text-muted-foreground" />}
                  {micStatus === "ok" && (
                    <div className="flex items-center gap-1 text-green-600">
                      <CheckCircle size={20} /> OK
                    </div>
                  )}
                  {micStatus === "fail" && (
                    <div className="flex items-center gap-1 text-red-600">
                      <XCircle size={20} /> Fail
                    </div>
                  )}
                </div>

                <div className="info-strip">
                  Run the check to confirm your devices are active. If anything fails, refresh and
                  grant permissions again.
                </div>
              </div>
            </div>

            <div className="flex flex-col gap-3 md:flex-row">
              <Button className="md:flex-1 py-6 text-base" variant="outline" onClick={runCheck}>
                Run Environment Check
              </Button>

              <Button
                className="md:flex-1 py-6 text-base"
                disabled={!allGood}
                onClick={() => {
                  cleanup();
                  navigate("/student/calibration-intro");
                }}
              >
                Continue
              </Button>
            </div>
          </div>
        </Card>
      </div>
    </FullscreenGuard>
  );
}
