import { describe, expect, it } from "vitest";
import { messageText } from "./messageText";
import type { AgentMessage } from "../types/contracts";

function message(payload: Record<string, unknown>): AgentMessage {
  return { message_id: "1", sender_agent_id: "safety_agent", recipient_id: "coordinator_agent",
    message_type: "observation_share", simulation_time_s: 1, correlation_id: "1", payload, evidence_refs: [] };
}

describe("messageText", () => {
  it("preserves approval, rejection and execution states", () => {
    expect(messageText(message({kind: "safety_validation", approved: false, reason: "blocked"}))).toContain("blocked");
    expect(messageText(message({kind: "authorization_requested"}))).toContain("awaiting authorization");
    expect(messageText(message({kind: "execution_feedback", status: "scheduled"}))).toContain("scheduled");
    expect(messageText(message({kind: "execution_feedback", status: "applied"}))).toContain("applied");
  });
  it("does not invent measurements or locations", () => {
    expect(messageText(message({kind: "forecast_update"}))).toBe("Shared a traffic forecast.");
    expect(messageText(message({kind: "incident_alert", road_id: "R1", stage: "recovery"}))).toContain("R1");
  });
  it("keeps unknown and pending events distinct from applied actions", () => {
    expect(messageText(message({kind: "unrecognized_event"}))).toBe("Reported unrecognized event.");
    expect(messageText(message({kind: "execution_feedback", status: "failed"}))).toContain("failed");
    expect(messageText(message({kind: "safety_validation"}))).toBe("Reported a safety assessment.");
  });
});
