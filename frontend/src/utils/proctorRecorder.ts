export function useProctorController() {
  let active = false;

  async function startExam(roll: string, camera = 0) {
    const res = await fetch("http://localhost:5002/start_exam", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ roll, camera }),
    });
    const data = await res.json();
    if (data.ok) active = true;
    return data;
  }

  async function stopExam() {
    const res = await fetch("http://localhost:5002/stop_exam", { method: "POST" });
    active = false;
    return res.json();
  }

  async function status() {
    const res = await fetch("http://localhost:5002/status");
    return res.json();
  }

  return {
    startExam,
    stopExam,
    status,
    isRunning: () => active,
  };
}
