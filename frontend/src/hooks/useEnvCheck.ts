import { useState, useRef } from "react";

export function useEnvCheck() {
  const [faceDetected, setFaceDetected] = useState(false);
  const [micLevel, setMicLevel] = useState(0);
  const [lightingOk, setLightingOk] = useState(false);
  const videoRef = useRef<HTMLVideoElement>(null);

  const startCamera = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: true });
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
      }
      // Simulate face detection after 2s
      setTimeout(() => setFaceDetected(true), 2000);
    } catch (error) {
      console.error("Camera error:", error);
    }
  };

  const testMicrophone = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const audioContext = new AudioContext();
      const analyser = audioContext.createAnalyser();
      const microphone = audioContext.createMediaStreamSource(stream);
      microphone.connect(analyser);
      analyser.fftSize = 256;
      const bufferLength = analyser.frequencyBinCount;
      const dataArray = new Uint8Array(bufferLength);

      const checkLevel = () => {
        analyser.getByteFrequencyData(dataArray);
        const average = dataArray.reduce((a, b) => a + b) / bufferLength;
        setMicLevel(average);
      };

      const interval = setInterval(checkLevel, 100);
      setTimeout(() => {
        clearInterval(interval);
        stream.getTracks().forEach((track) => track.stop());
      }, 5000);
    } catch (error) {
      console.error("Microphone error:", error);
    }
  };

  const checkLighting = () => {
    // Simulate lighting check
    setTimeout(() => setLightingOk(true), 1000);
  };

  return {
    faceDetected,
    micLevel,
    lightingOk,
    videoRef,
    startCamera,
    testMicrophone,
    checkLighting,
  };
}
