export type DesktopServiceState = "starting" | "ready" | "error" | "stopped";

export type DesktopStartupState = {
  phase: "starting" | "ready" | "degraded" | "stopped";
  updatedAt: string;
  services: Record<string, { state: DesktopServiceState; message: string }>;
};

export type ReelAutomationDesktopBridge = {
  isDesktop: true;
  getStatus: () => Promise<DesktopStartupState>;
  startAll: () => Promise<DesktopStartupState>;
  restartAll: () => Promise<DesktopStartupState>;
  stopAll: () => Promise<DesktopStartupState>;
  minimize: () => Promise<void>;
  getInstagramConnectUrl: () => Promise<string>;
  openDashboard: () => Promise<DesktopStartupState>;
  onStatus: (callback: (state: DesktopStartupState) => void) => () => void;
};

declare global {
  interface Window {
    reelAutomationDesktop?: ReelAutomationDesktopBridge;
  }
}

export {};
