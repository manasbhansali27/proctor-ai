import React from "react";
import { BrowserRouter as Router, Routes, Route } from "react-router-dom";

// Pages
import Welcome from "@/pages/student/Welcome";
import PersonalDetails from "@/pages/student/PersonalDetails";
import Permissions from "@/pages/student/Permissions";
import EnvironmentCheck from "@/pages/student/EnvironmentCheck";
import CalibrationIntro from "@/pages/student/CalibrationIntro";
import CalibrationRun from "@/pages/student/CalibrationRun";
import TestLink from "@/pages/student/TestLink";
import ExamScreen from "@/pages/student/ExamScreen";
import Finish from "@/pages/student/Finish";

// Student route guard
import RequireStudent from "@/components/RequireStudent";

export default function App() {
  return (
    <Router>
      <Routes>

        {/* ---------------------------------
            PUBLIC STUDENT ROUTES
        ----------------------------------- */}
        <Route path="/" element={<Welcome />} />
        <Route path="/student/welcome" element={<Welcome />} />
        <Route path="/student/personal-details" element={<PersonalDetails />} />
        <Route path="/student/permissions" element={<Permissions />} />
        <Route path="/student/environment-check" element={<EnvironmentCheck />} />

        {/* ---------------------------------
            PROTECTED STUDENT ROUTES
            These pages REQUIRE studentDetails in localStorage
        ----------------------------------- */}
        <Route
          path="/student/calibration-intro"
          element={
            <RequireStudent>
              <CalibrationIntro />
            </RequireStudent>
          }
        />

        <Route
          path="/student/calibration-run"
          element={
            <RequireStudent>
              <CalibrationRun />
            </RequireStudent>
          }
        />

        <Route
          path="/student/test-link"
          element={
            <RequireStudent>
              <TestLink />
            </RequireStudent>
          }
        />

        <Route
          path="/student/exam"
          element={
            <RequireStudent>
              <ExamScreen />
            </RequireStudent>
          }
        />

        <Route
          path="/student/finish"
          element={
            <RequireStudent>
              <Finish />
            </RequireStudent>
          }
        />

        {/* ---------------------------------
            DEFAULT FALLBACK
        ----------------------------------- */}
        <Route path="*" element={<Welcome />} />

      </Routes>
    </Router>
  );
}
