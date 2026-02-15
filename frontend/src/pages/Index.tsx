import { useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";

const Index = () => {
  const navigate = useNavigate();

  return (
    <div className="app-shell">
      <Card className="surface-card max-w-4xl text-center">
        <div className="space-y-6">
          <p className="text-sm font-medium text-muted-foreground">Proctored Examination Portal</p>
          <h1 className="section-title">Secure Exam Access</h1>
          <p className="section-subtitle">
            Start your monitored exam flow, verify permissions, and launch your test in fullscreen.
          </p>
          <Button onClick={() => navigate("/student/welcome")} className="px-10 py-6 text-base">
            Begin
          </Button>
        </div>
      </Card>
    </div>
  );
};

export default Index;
