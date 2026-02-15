import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { validators } from "@/utils/validators";

export default function PersonalDetails() {
  const navigate = useNavigate();
  const [form, setForm] = useState({
    name: "",
    roll: "",
    email: "",
    mobile: "",
  });

  const isValid =
    validators.name(form.name) &&
    validators.roll(form.roll) &&
    validators.email(form.email) &&
    validators.mobile(form.mobile);

  const handleSubmit = () => {
    if (isValid) {
      localStorage.setItem("studentDetails", JSON.stringify(form));
      navigate("/student/permissions");
    }
  };

  return (
    <div className="app-shell">
      <Card className="surface-card max-w-3xl">
        <div className="grid gap-8 md:grid-cols-[1fr_1fr]">
          <div className="space-y-4">
            <p className="text-sm font-medium text-muted-foreground">Step 1 of 5</p>
            <h1 className="section-title">Personal Details</h1>
            <p className="section-subtitle">
              Enter the details used for your exam registration so we can match your session.
            </p>
            <div className="info-strip">
              Your details are used only for exam verification.
            </div>
          </div>

          <div className="space-y-4">
            <div className="space-y-2">
              <Label htmlFor="name">Full Name *</Label>
              <Input
                id="name"
                placeholder="Enter your full name"
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="roll">Roll Number *</Label>
              <Input
                id="roll"
                placeholder="Enter your roll number"
                value={form.roll}
                onChange={(e) => setForm({ ...form, roll: e.target.value })}
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="email">Email *</Label>
              <Input
                id="email"
                type="email"
                placeholder="Enter your email"
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="mobile">Mobile Number *</Label>
              <Input
                id="mobile"
                placeholder="10 digit mobile number"
                value={form.mobile}
                onChange={(e) => setForm({ ...form, mobile: e.target.value })}
              />
            </div>

            <Button onClick={handleSubmit} disabled={!isValid} className="w-full py-6 text-base">
              Continue
            </Button>
          </div>
        </div>
      </Card>
    </div>
  );
}
