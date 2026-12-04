/** Shared TypeScript contract types aligned with shared/contracts (schema v2.0.0). */

export type ManagementMode = "MANUAL" | "AI_INJECTOR";
export type VehicleClass = "car" | "bus" | "lorry" | "police" | "ambulance";
export type CommandStatus =
  | "received"
  | "accepted"
  | "rejected"
  | "scheduled"
  | "applied"
  | "failed"
  | "expired"
  | "cancelled";

export interface EngineCapabilities {
  engine_name: string;
  engine_version: string;
  is_mock: boolean;
  supports_vehicle_rerouting: boolean;
  supports_signal_timing: boolean;
  supports_emergency_priority: boolean;
  supports_incidents: boolean;
  supports_live_pause_resume: boolean;
}
