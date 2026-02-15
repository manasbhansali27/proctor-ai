const BASE = "http://localhost:5002";

export const api = {
  startCalibration(userId: string) {
    return fetch(`${BASE}/calibration/start`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ userId }),
    }).then((r) => r.json());
  },

  checkProfile(userId: string) {
    return fetch(`${BASE}/check_profile?userId=${userId}`).then((r) => r.json());
  },

  finalizeCalibration(userId: string) {
    return fetch(`${BASE}/calibration/start`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ userId }),
    }).then((r) => r.json());
  },

  startExam(roll: string, camera = 0) {
    return fetch(`${BASE}/start_exam`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ roll, camera }),
    }).then((r) => r.json());
  },

  stopExam() {
    return fetch(`${BASE}/stop_exam`, { method: "POST" }).then((r) => r.json());
  },

  getExamStatus() {
    return fetch(`${BASE}/status`).then((r) => r.json());
  },

  // 🔥 new event logging API
  logEvents(roll: string, events: any[]) {
    return fetch(`${BASE}/log_events`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ roll, events }),
    }).then((r) => r.json());
  },

  getEventsForRoll(roll: string) {
    return fetch(`${BASE}/events_for?roll=${roll}`).then((r) => r.json());
  },

  listRecordings() {
    return fetch(`${BASE}/recordings_list`).then((r) => r.json());
  },

  recordingUrl(filename: string) {
    return `${BASE}/recordings/${filename}`;
  },

  eventFileUrl(filename: string) {
    return `${BASE}/events/${filename}`;
  },
};
