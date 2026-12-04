import { useSyncExternalStore } from "react";
import type { ManagementMode } from "../types/contracts";

export interface SimHeaderStatus {
  connected: boolean;
  running: boolean;
  paused: boolean;
  mode: ManagementMode;
  modeEpoch: number;
  simTimeS: number;
}

let state: SimHeaderStatus = {
  connected: false,
  running: false,
  paused: false,
  mode: "MANUAL",
  modeEpoch: 0,
  simTimeS: 0,
};

const listeners = new Set<() => void>();

export function updateSimHeaderStatus(next: Partial<SimHeaderStatus>) {
  state = { ...state, ...next };
  listeners.forEach((l) => l());
}

export function useSimHeaderStatus(): SimHeaderStatus {
  return useSyncExternalStore(
    (cb) => {
      listeners.add(cb);
      return () => listeners.delete(cb);
    },
    () => state
  );
}
