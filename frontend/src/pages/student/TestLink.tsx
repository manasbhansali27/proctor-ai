// TestLink.tsx
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ExternalLink } from "lucide-react";
import { api } from "@/utils/api";

export default function TestLink() {
  const navigate = useNavigate();
  const [testLink, setTestLink] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const isValid = testLink.startsWith("http://") || testLink.startsWith("https://");

  const handleSubmit = async () => {
    if (!isValid || busy) return;
    setBusy(true);
    setError(null);

    const roll = localStorage.getItem("roll");
    if (!roll) {
      setError("Roll ID missing. Please redo calibration.");
      setBusy(false);
      return;
    }

    const res = await api.startExam(roll, 0);
    if (!res.ok) {
      setError(res.error || "Failed to start exam");
      setBusy(false);
      return;
    }

    localStorage.setItem("testLink", testLink);
    setBusy(false);
    navigate("/student/exam");
  };

  return (
    <div className="app-shell">
      <Card className="surface-card max-w-3xl">
        <div className="grid gap-8 md:grid-cols-[1fr_1fr]">
          <div className="space-y-4">
            <p className="text-sm font-medium text-muted-foreground">Step 5 of 5</p>
            <h1 className="section-title">Exam Link</h1>
            <p className="section-subtitle">
              Paste the exam URL provided by your institution. The exam will open in fullscreen.
            </p>
            <div className="info-strip">
              Double-check the URL before you start. You cannot change it during the exam.
            </div>
          </div>

          <div className="space-y-4">
            {error && (
              <div className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">
                {error}
              </div>
            )}
            <div className="space-y-2">
              <Label htmlFor="testLink">Exam URL *</Label>
              <div className="relative">
                <Input
                  id="testLink"
                  type="url"
                  placeholder="https://example.com/exam"
                  value={testLink}
                  onChange={(e) => setTestLink(e.target.value)}
                  className="pr-10"
                />
                <ExternalLink className="absolute right-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
              </div>
            </div>

            <Button onClick={handleSubmit} disabled={!isValid || busy} className="w-full py-6 text-base">
              {busy ? "Starting..." : "Start Exam"}
            </Button>
          </div>
        </div>
      </Card>
    </div>
  );
}
