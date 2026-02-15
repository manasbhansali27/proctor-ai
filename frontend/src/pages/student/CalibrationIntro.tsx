// frontend/src/pages/student/CalibrationIntro.tsx
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useNavigate } from "react-router-dom";
import { useEffect } from "react";

export default function CalibrationIntro() {
  const navigate = useNavigate();

  useEffect(() => {
    const vids = document.querySelectorAll("video");
    vids.forEach((v) => {
      const el = v as HTMLVideoElement;
      if (el.srcObject) {
        try {
          (el.srcObject as MediaStream).getTracks().forEach((t) => t.stop());
        } catch {}
        el.srcObject = null;
      }
    });
  }, []);

  return (
    <div className="app-shell">
      <Card className="surface-card max-w-3xl text-center">
        <div className="space-y-6">
          <p className="text-sm font-medium text-muted-foreground">Step 4 of 5</p>
          <h1 className="section-title">Eye Tracking Calibration</h1>
          <p className="section-subtitle">
            A fullscreen calibration window will open. Keep your head steady and follow the moving
            dot with your eyes only.
          </p>
          <div className="info-strip">
            Calibration takes about 30 seconds. Please avoid moving out of frame.
          </div>
          <Button
            onClick={() => navigate("/student/calibration-run")}
            className="w-full py-6 text-base"
          >
            Start Calibration
          </Button>
        </div>
      </Card>
    </div>
  );
}
