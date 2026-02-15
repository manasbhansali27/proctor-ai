// frontend/src/utils/media.ts
export async function openCamera(constraints = { video: true }) {
  try {
    const s = await navigator.mediaDevices.getUserMedia(constraints);
    return s;
  } catch (e) {
    console.warn("openCamera failed", e);
    return null;
  }
}

export async function openMic(constraints = { audio: true }) {
  try {
    const s = await navigator.mediaDevices.getUserMedia(constraints);
    return s;
  } catch (e) {
    console.warn("openMic failed", e);
    return null;
  }
}

export async function openScreen(options: MediaStreamConstraints = { video: { frameRate: 30 } }) {
  try {
    // Note: user will be shown the browser dialog; cannot bypass
    // Prefer single screen/window capture if the browser supports it
    // Some browsers allow { displaySurface: "window" } in advanced constraints
    // We'll keep generic for compatibility.
    // @ts-ignore
    const s = await (navigator.mediaDevices as any).getDisplayMedia(options);
    return s;
  } catch (e) {
    console.warn("openScreen failed", e);
    return null;
  }
}

export function stopStream(stream: MediaStream | null) {
  if (!stream) return;
  try {
    stream.getTracks().forEach((t) => {
      try { t.stop(); } catch (_) {}
    });
  } catch (e) {
    console.warn("stopStream error", e);
  }
}
