import React from "react";
import { Navigate } from "react-router-dom";

export default function RequireStudent({ children }: { children: JSX.Element }) {
  try {
    const raw = localStorage.getItem("studentDetails");
    if (!raw) return <Navigate to="/student/personal-details" replace />;

    const s = JSON.parse(raw);
    if (!s || !s.roll) return <Navigate to="/student/personal-details" replace />;

    return children;
  } catch (e) {
    return <Navigate to="/student/personal-details" replace />;
  }
}
