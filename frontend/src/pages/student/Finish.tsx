import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { CheckCircle2 } from "lucide-react";

export default function Finish() {
  return (
    <div className="app-shell">
      <Card className="surface-card max-w-3xl text-center">
        <div className="space-y-6">
          <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-full bg-green-100 text-green-700">
            <CheckCircle2 className="h-8 w-8" />
          </div>
          <h1 className="section-title">Exam Completed</h1>
          <p className="section-subtitle">
            Your session has ended. You may now close this window.
          </p>
          <div className="rounded-2xl border bg-white/70 p-5 text-left">
            <h3 className="text-base font-semibold">Session summary</h3>
            <ul className="mt-3 list-disc space-y-2 pl-5 text-sm text-muted-foreground">
              <li>Your responses were submitted successfully</li>
              <li>Proctoring data has been saved</li>
              <li>Results will be shared by your institution</li>
            </ul>
          </div>
          <Button onClick={() => (window.location.href = "/")} className="w-full py-6 text-base">
            Return to Home
          </Button>
        </div>
      </Card>
    </div>
  );
}
