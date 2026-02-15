import React from "react";

type Props = {
  quality: "good" | "moderate" | "bad";
  onRetry: () => void;
  onContinue: () => void;
};

export default function CalibrationSummary({ quality, onRetry, onContinue }: Props) {
  const title =
    quality === "good"
      ? "Calibration Good"
      : quality === "moderate"
      ? "Calibration Moderate"
      : "Calibration Poor";

  const color =
    quality === "good"
      ? "#16a34a"
      : quality === "moderate"
      ? "#f59e0b"
      : "#ef4444";

  return (
    <div style={{ textAlign: "center", color: "#fff" }}>
      <div style={{ fontSize: 36, fontWeight: 700, color }}>{title}</div>
      <div style={{ marginTop: 12, color: "#ccc" }}>
        {quality === "good" && "Calibration looks good — you can proceed."}
        {quality === "moderate" && "Calibration is acceptable. You may retry for better accuracy."}
        {quality === "bad" && "Calibration is poor. Please retry or proceed with fallback profile."}
      </div>

      <div style={{ marginTop: 22 }}>
        <button
          onClick={onRetry}
          style={{ marginRight: 12, padding: "10px 18px", borderRadius: 8 }}
        >
          Retry
        </button>
        <button
          onClick={onContinue}
          style={{
            padding: "10px 18px",
            borderRadius: 8,
            background: "#0ea5e9",
            color: "#fff",
          }}
        >
          Continue (use profile)
        </button>
      </div>
    </div>
  );
}
