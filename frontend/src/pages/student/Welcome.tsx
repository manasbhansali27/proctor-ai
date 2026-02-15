import { useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ShieldCheck } from "lucide-react";

export default function Welcome() {
  const navigate = useNavigate();

  return (
    <div className="app-shell">
      <Card className="surface-card max-w-5xl">
        <div className="grid gap-8 md:grid-cols-[1.1fr_0.9fr] md:items-start">
          <div className="space-y-5">
            <div className="inline-flex items-center gap-2 rounded-full border bg-white/80 px-3 py-1 text-xs font-medium text-muted-foreground">
              <ShieldCheck className="h-4 w-4 text-primary" />
              Secure Session
            </div>
            <h1 className="section-title">Proctored Exam Session</h1>
            <p className="section-subtitle">
              This session is monitored for integrity. Stay in a quiet, well lit space and keep the
              exam window focused at all times.
            </p>
            <div className="rounded-2xl border bg-white/70 p-5">
              <h3 className="text-base font-semibold">Before you begin</h3>
              <ul className="mt-3 list-disc space-y-2 pl-5 text-muted-foreground">
                <li>Use a stable internet connection</li>
                <li>Close extra apps and browser tabs</li>
                <li>Ensure your face is clearly visible to the camera</li>
                <li>Do not leave the exam window once it starts</li>
              </ul>
            </div>
          </div>
          <div className="rounded-2xl border bg-white/80 p-6 shadow-lg">
            <div className="space-y-4">
              <div>
                <p className="text-sm font-medium text-muted-foreground">Up next</p>
                <h2 className="mt-2 text-2xl font-semibold">Confirm your details</h2>
                <p className="mt-2 text-sm text-muted-foreground">
                  We will request permissions for camera, microphone, screen, and fullscreen before
                  starting the exam.
                </p>
              </div>
              <Button onClick={() => navigate("/student/personal-details")} className="w-full py-6 text-base">
                Continue
              </Button>
              <p className="text-xs text-muted-foreground">
                By continuing, you agree to be monitored for exam integrity.
              </p>
            </div>
          </div>
        </div>
      </Card>
    </div>
  );
}
