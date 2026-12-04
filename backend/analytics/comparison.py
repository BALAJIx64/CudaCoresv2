"""Compare completed runs with identical simulation inputs."""

from backend.contracts import Comparison


def compare(baseline, ai):
    warnings = []
    if baseline["config"]["mode"] != "baseline" or ai["config"]["mode"] != "ai":
        warnings.append("Runs must be supplied in baseline, AI order.")
    for field in ("scenario_id", "seed", "duration_s", "demand", "incidents"):
        if baseline["config"][field] != ai["config"][field]:
            warnings.append(f"Runs differ in {field}.")
    if baseline["status"] != "completed" or ai["status"] != "completed":
        warnings.append("Both runs must complete before comparison.")
    if baseline["mock"] or ai["mock"]:
        warnings.append("Mock simulator outputs are not measured results.")
    if any(value is None for run in (baseline, ai) for value in run["state"]["metrics"].values()):
        warnings.append("At least one run has unavailable metrics.")
    return Comparison(baseline=baseline["state"]["metrics"], ai=ai["state"]["metrics"],
                      comparable=not warnings, warnings=warnings).model_dump(mode="json")


def experiment(baseline, ai):
    comparison = compare(baseline, ai)
    def summarize(run):
        values = dict(run["state"]["metrics"])
        departed = values["departed_vehicles"]
        elapsed = run["state"]["simulation_time_s"]
        waiting = values["total_waiting_vehicle_s"]
        trips = values["completed_trips"]
        values.update(mean_wait_per_departed_vehicle_s=waiting / departed if departed and waiting is not None else None,
                      throughput_trips_per_min=60 * trips / elapsed if elapsed and trips is not None else None,
                      applied_interventions=sum(d["status"] == "applied" for d in run["decisions"]))
        return values
    left, right = summarize(baseline), summarize(ai)
    matched = (baseline["status"] == ai["status"] == "completed" and not (baseline["mock"] or ai["mock"])
               and baseline["config"]["mode"] == "baseline" and ai["config"]["mode"] == "ai"
               and all(baseline["config"][k] == ai["config"][k] for k in ("seed","scenario_id","demand","incidents","duration_s")))
    return {"matched": matched, "warnings": comparison["warnings"], "baseline": left, "ai": right,
            "percent_change": {k: 100 * (right[k] - v) / v if matched and v and right[k] is not None else None
                               for k, v in left.items()}}
