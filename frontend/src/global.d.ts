declare global {
  interface Window {
    startContinuousMonitoring?: () => Promise<void> | void;
  }
}

export {};
