import { describe, expect, it } from "vitest";
import { routeOverlay } from "./Topology";
import type { Decision } from "./console";

const decision = (status: string): Decision => ({
  proposal: { action_type:"reroute_vehicle", target_parameters:{route:["a","b"]} },
  record: {simulation_time_s:10, outcome:status},
  acknowledgement: status === "applied" || status === "failed" ? {status} : null,
  command:null,
} as unknown as Decision);

describe("route overlays", () => {
  it("distinguishes proposals from acknowledgements", () => {
    expect(routeOverlay(decision("scheduled"),20)?.state).toBe("proposed");
    expect(routeOverlay(decision("applied"),20)?.state).toBe("applied");
  });
  it("hides failed, rejected and expired overlays", () => {
    expect(routeOverlay(decision("failed"),20)).toBeNull();
    expect(routeOverlay(decision("rejected"),20)).toBeNull();
    expect(routeOverlay(decision("applied"),100)).toBeNull();
  });
});
