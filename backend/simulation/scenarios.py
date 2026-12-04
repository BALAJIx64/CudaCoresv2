"""A deterministic software-only demo scenario with demand from every arm."""

def default_scenario(mode="baseline", seed=42, duration_s=300):
    pairs = [("A_N_A", "D_D_E"), ("A_W_A", "B_B_N"),
             ("B_N_B", "C_C_W"), ("B_E_B", "A_A_W"),
             ("C_S_C", "B_B_E"), ("C_W_C", "D_D_S"),
             ("D_S_D", "A_A_N"), ("D_E_D", "C_C_S")]
    return {"scenario_id": "incident_b", "mode": mode, "seed": seed, "duration_s": duration_s,
            "demand": [{"origin_edge": a, "destination_edge": b, "vehicles_per_min": 8.0} for a, b in pairs],
            "incidents": [{"incident_id": "inc_b", "edge_id": "B_B_N", "start_s": 60,
                           "end_s": 180, "capacity_factor": 0.5}]}
