// frontend/src/hooks/usePermissions.ts

import { useState } from "react";

export function usePermissions() {

  // --- initialize from localStorage (persistent!) ---
  const [camera, setCamera] = useState(localStorage.getItem("perm_camera") === "yes");
  const [microphone, setMicrophone] = useState(localStorage.getItem("perm_mic") === "yes");
  const [screen, setScreen] = useState(localStorage.getItem("perm_screen") === "yes");
  const [fullscreen, setFullscreen] = useState(localStorage.getItem("perm_fs") === "yes");

  // --- CAMERA ---
  const requestCamera = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: true });
      stream.getTracks().forEach(track => track.stop());
      setCamera(true);
      localStorage.setItem("perm_camera", "yes");
      return true;
    } catch {
      return false;
    }
  };

  // --- MICROPHONE ---
  const requestMicrophone = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      stream.getTracks().forEach(track => track.stop());
      setMicrophone(true);
      localStorage.setItem("perm_mic", "yes");
      return true;
    } catch {
      return false;
    }
  };

  // --- SCREEN RECORDING ---
  const requestScreen = async () => {
    try {
      const stream = await (navigator.mediaDevices as any).getDisplayMedia({ video: true });
      stream.getTracks().forEach((track: any) => track.stop());
      setScreen(true);
      localStorage.setItem("perm_screen", "yes");
      return true;
    } catch {
      return false;
    }
  };

  // --- FULLSCREEN ---
  const requestFullscreen = async () => {
    try {
      await document.documentElement.requestFullscreen();
      setFullscreen(true);
      localStorage.setItem("perm_fs", "yes");
      return true;
    } catch {
      return false;
    }
  };

  return {
    camera,
    microphone,
    screen,
    fullscreen,
    requestCamera,
    requestMicrophone,
    requestScreen,
    requestFullscreen,
  };
}
