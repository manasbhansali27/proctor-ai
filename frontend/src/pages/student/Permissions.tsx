// frontend/src/pages/student/Permissions.tsx

import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Camera, Mic, Monitor, Maximize } from "lucide-react";
import { openCamera, openMic, stopStream } from "@/utils/media";
import { usePermissions } from "@/hooks/usePermissions";

export default function Permissions() {
  const navigate = useNavigate();

  const {
    camera,
    microphone,
    screen,
    fullscreen,
    requestCamera,
    requestMicrophone,
    requestScreen,
    requestFullscreen,
  } = usePermissions();

  const camStreamRef = useRef<MediaStream | null>(null);
  const micStreamRef = useRef<MediaStream | null>(null);

  const [cameraGranted, setCameraGranted] = useState(false);
  const [micGranted, setMicGranted] = useState(false);
  const [screenGranted, setScreenGranted] = useState(false);
  const [fullscreenGranted, setFullscreenGranted] = useState(false);

  const [fullscreenActive, setFullscreenActive] = useState(
    document.fullscreenElement ? true : false
  );
  const [fullscreenViolated, setFullscreenViolated] = useState(false);

  useEffect(() => {
    cleanup();
  }, []);

  async function handleCameraGrant() {
    const stream = await openCamera({ video: true });
    if (stream) {
      camStreamRef.current = stream;
      setCameraGranted(true);
      requestCamera();
    } else {
      alert("Failed to access camera. Please check your device permissions.");
    }
  }

  async function handleMicGrant() {
    const stream = await openMic({ audio: true });
    if (stream) {
      micStreamRef.current = stream;
      setMicGranted(true);
      requestMicrophone();
    } else {
      alert("Failed to access microphone. Please check your device permissions.");
    }
  }

  async function handleScreenGrant() {
    if (requestScreen) {
      requestScreen();
      setScreenGranted(true);
    }
  }

  async function enableFullscreen() {
    try {
      await document.documentElement.requestFullscreen();
      requestFullscreen();
      setFullscreenGranted(true);
      setFullscreenActive(true);
      setFullscreenViolated(false);
    } catch (err) {
      console.warn("Fullscreen request failed", err);
    }
  }

  useEffect(() => {
    function handleFsChange() {
      if (!document.fullscreenElement) {
        setFullscreenActive(false);
        setFullscreenViolated(true);

        fetch("http://localhost:5002/log_events", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            type: "fullscreen_exit",
            ts: Date.now(),
            stage: "permissions",
          }),
        });
      } else {
        setFullscreenActive(true);
        setFullscreenViolated(false);
      }
    }

    document.addEventListener("fullscreenchange", handleFsChange);
    return () => document.removeEventListener("fullscreenchange", handleFsChange);
  }, []);

  function cleanup() {
    stopStream(camStreamRef.current);
    stopStream(micStreamRef.current);
    camStreamRef.current = null;
    micStreamRef.current = null;
  }

  const allGranted =
    cameraGranted &&
    micGranted &&
    screenGranted &&
    fullscreenGranted &&
    fullscreenActive &&
    !fullscreenViolated;

  const permissionItem = (
    icon: ReactNode,
    title: string,
    description: string,
    granted: boolean,
    actionLabel: string,
    onClick: () => void,
    disabled: boolean
  ) => (
    <div className="flex items-center justify-between rounded-2xl border bg-white/80 p-5 shadow-sm transition hover:shadow-md">
      <div className="flex items-center gap-4">
        <div className={granted ? "text-primary" : "text-muted-foreground"}>{icon}</div>
        <div>
          <p className="font-medium">{title}</p>
          <p className="text-sm text-muted-foreground">{description}</p>
        </div>
      </div>
      <Button onClick={onClick} disabled={disabled} variant={granted ? "secondary" : "default"}>
        {granted ? "Granted" : actionLabel}
      </Button>
    </div>
  );

  return (
    <div className="app-shell">
      <Card className="surface-card max-w-5xl">
        <div className="space-y-8">
          <div className="flex flex-col gap-3">
            <p className="text-sm font-medium text-muted-foreground">Step 2 of 5</p>
            <h1 className="section-title">System Permissions</h1>
            <p className="section-subtitle">
              These permissions are required to run the proctoring checks during the exam.
            </p>
          </div>

          {fullscreenViolated && (
            <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
              Fullscreen was exited. Please re-enter fullscreen to continue.
            </div>
          )}

          <div className="grid gap-4">
            {permissionItem(
              <Camera size={26} />,
              "Camera",
              "Used to verify presence and attention",
              cameraGranted,
              "Grant",
              handleCameraGrant,
              cameraGranted
            )}
            {permissionItem(
              <Mic size={26} />,
              "Microphone",
              "Used to detect prohibited audio",
              micGranted,
              "Grant",
              handleMicGrant,
              micGranted
            )}
            {permissionItem(
              <Monitor size={26} />,
              "Screen Recording",
              "Captures the exam window during the session",
              screenGranted,
              "Grant",
              handleScreenGrant,
              screenGranted
            )}
            {permissionItem(
              <Maximize size={26} />,
              "Fullscreen",
              "Must remain active throughout the exam",
              fullscreenGranted && fullscreenActive,
              "Enable",
              enableFullscreen,
              fullscreenGranted && fullscreenActive
            )}
          </div>

          <div className="flex flex-col gap-3 md:flex-row">
            <div className="info-strip md:flex-1">
              Grant all permissions to proceed. You can retry any permission if it fails.
            </div>
            <Button
              className="md:w-64 py-6 text-base"
              disabled={!allGranted}
              onClick={() => {
                cleanup();
                navigate("/student/environment-check");
              }}
            >
              Continue
            </Button>
          </div>
        </div>
      </Card>
    </div>
  );
}
