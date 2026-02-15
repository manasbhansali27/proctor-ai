import React, { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import CalibrationSummary from "../../components/CalibrationSummary";
import "./CalibrationRun.css";

export default function CalibrationRun() {
  const navigate = useNavigate();

  const [phase, setPhase] = useState<"intro" | "running" | "finished" | "error">("intro");
  const [profile, setProfile] = useState<any>(null);

  const startTimeRef = useRef<number | null>(null);
  const pollRef = useRef<number | null>(null);
  const timeoutRef = useRef<number | null>(null);

  // GET STUDENT ROLL ID
  const student = JSON.parse(localStorage.getItem("studentDetails") || "{}");
  const userId = student.roll;

  const POLL_INTERVAL_MS = 2000;
  const MAX_TIMEOUT_MS = 1000 * 60 * 5;

  useEffect(() => {
    if (!userId) navigate("/student/personal-details");
  }, [userId, navigate]);

  async function startCalibration() {
    setPhase("running");

    try {
      const camera = Number(localStorage.getItem("cameraIndex") || 0);
      const res = await fetch("http://localhost:5002/calibration/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ userId, camera }),
      });
      const data = await res.json();

      if (!data || !data.start_time) throw new Error("Invalid start_time");

      startTimeRef.current = Number(data.start_time);

      pollRef.current = window.setInterval(checkProfile, POLL_INTERVAL_MS);
      timeoutRef.current = window.setTimeout(() => {
        cleanupPolling();
        setPhase("error");
      }, MAX_TIMEOUT_MS);

    } catch (err) {
      console.error("Calibration start error:", err);
      setPhase("error");
    }
  }

  async function checkProfile() {
    try {
      const res = await fetch(`http://localhost:5002/check_profile?userId=${userId}`);
      const data = await res.json();

      if (data && data.profile) {
        const pf = data.profile;
        const ts = Number(pf.timestamp || 0);
        const startTs = Number(startTimeRef.current || 0);

        if (ts >= startTs - 1) {
          cleanupPolling();
          setProfile(pf);
          setPhase("finished");
        }
      }
    } catch (e) {
      console.warn("Polling error:", e);
    }
  }

  function cleanupPolling() {
    if (pollRef.current) clearInterval(pollRef.current);
    pollRef.current = null;

    if (timeoutRef.current) clearTimeout(timeoutRef.current);
    timeoutRef.current = null;
  }

  function onRetry() {
    navigate("/student/calibration-intro");
  }

  async function onContinue() {
    // Save roll id for exam start later
    localStorage.setItem("roll", userId);

    // optional legacy code:
    if (typeof (window as any).startContinuousMonitoring === "function") {
      try {
        await (window as any).startContinuousMonitoring();
      } catch (e) {}
    }

    navigate("/student/test-link");
  }

  return (
    <div className="calib-overlay">

      {phase === "intro" && (
        <div className="calib-center">
          <h2 className="text-white text-3xl mb-4">Start Calibration</h2>
          <p className="text-gray-300 mb-6 max-w-md">
            When you click the button below, calibration will open.
            Follow the dot with your eyes only.
          </p>

          <button
            onClick={startCalibration}
            className="px-6 py-3 text-lg font-semibold bg-white rounded-md text-black"
          >
            Start Calibration
          </button>
        </div>
      )}

      {phase === "running" && (
        <div className="calib-center">
          <div className="loader"></div>
          <div className="loading-text">Calibration in progress…</div>
        </div>
      )}

      {phase === "finished" && profile && (
        <div className="calib-center">
          <CalibrationSummary
            quality={
              profile.mean_error_x > 0.25 || profile.mean_error_y > 0.25
                ? "bad"
                : profile.mean_error_x > 0.18 || profile.mean_error_y > 0.18
                ? "moderate"
                : "good"
            }
            onRetry={onRetry}
            onContinue={onContinue}
          />
        </div>
      )}

      {phase === "error" && (
        <div className="calib-center text-white">
          <h2 className="text-2xl mb-3">Calibration Failed</h2>
          <p className="text-gray-400 mb-4">
            Calibration did not complete. Please try again.
          </p>

          <button
            className="px-5 py-2 bg-white text-black rounded-md"
            onClick={onRetry}
          >
            Try Again
          </button>
        </div>
      )}

    </div>
  );
}
