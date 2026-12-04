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
