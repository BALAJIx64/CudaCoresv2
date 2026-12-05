import type { AgentMessage } from "../types/contracts";

export function agentName(id: string): string {
  if (id === "coordinator") return "Coordinator";
  const name = id.replace(/_agent$/, "").replace(/_/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
  return id.endsWith("_agent") ? name + " Agent" : name;
}

export function messageText(message: AgentMessage): string {
  const payload = message.payload;
  const kind = String(payload.kind ?? message.message_type);
  const road = typeof payload.road_id === "string" ? ` on ${payload.road_id}` : "";
  const action = typeof payload.action_type === "string" ? payload.action_type.replace(/_/g, " ") : "intervention";
  switch (kind) {
    case "observation_update": {
      const roads = Array.isArray(payload.abnormal_roads) ? payload.abnormal_roads.length : null;
      return `Shared a traffic observation${roads == null ? "" : ` with ${roads} abnormal road${roads === 1 ? "" : "s"}`}.`;
    }
    case "capacity_request": return "Requested capacity information for the affected roads.";
    case "capacity_response": return "Shared available forecast capacity information.";
    case "forecast_update": return `Shared a traffic forecast${road}.`;
    case "incident_alert": return `Reported ${String(payload.stage ?? "an abnormal condition").replace(/_/g, " ")}${road}.`;
    case "recovery_update": return `Reported ${String(payload.stage ?? "recovery").replace(/_/g, " ")}${road}.`;
    case "intervention_proposal": return `Proposed ${action}${road} for coordination.`;
    case "emergency_corridor": return `Proposed emergency priority${typeof payload.junction_id === "string" ? ` at ${payload.junction_id}` : ""}.`;
    case "safety_validation": return payload.approved === true ? "Validated the proposal against safety checks." :
      payload.approved === false ? `Rejected the proposal${typeof payload.reason === "string" ? `: ${payload.reason}` : "."}` : "Reported a safety assessment.";
    case "authorization_requested": return "Requested operator approval. The intervention is awaiting authorization.";
    case "conflict_detected": return `Reported a proposal conflict${typeof payload.reason === "string" ? `: ${payload.reason}` : "."}`;
    case "execution_feedback": return `Reported command status: ${String(payload.status ?? "unavailable").replace(/_/g, " ")}.`;
    case "decision": return `Reported decision status: ${String(payload.status ?? "unavailable").replace(/_/g, " ")}.`;
    default: return `Reported ${kind.replace(/_/g, " ")}${road}.`;
  }
}
