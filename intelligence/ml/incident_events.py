"""Episode matching on a single road, using only observed contiguous samples."""
from collections import defaultdict


def evaluate_episodes(rows, max_gap_s=3.0):
    """Match each alert to one overlapping truth episode on the same run and road.

    Missing samples longer than max_gap_s end an episode. Unmatched alerts count
    as false alarms, including alerts before or after a real event.
    """
    groups = defaultdict(list)
    for row in rows:
        groups[(row["run_id"], row["road_id"])].append(row)
    true_count = detected = false_count = 0
    latencies = []
    for samples in groups.values():
        samples.sort(key=lambda row: row["simulation_time_s"])
        def episodes(field):
            result = []
            for row in samples:
                t = row["simulation_time_s"]
                if row[field]:
                    if result and result[-1][2] and t-result[-1][1] <= max_gap_s:
                        result[-1][1] = t
                    else:
                        result.append([t, t, True])
                elif result:
                    result[-1][2] = False
            return result
        truth, alerts = episodes("truth"), episodes("alert")
        true_count += len(truth)
        matched_alerts = set()
        for onset, end, _ in truth:
            match = next((i for i, (start, finish, _) in enumerate(alerts)
                          if i not in matched_alerts and start <= end and finish >= onset), None)
            if match is not None:
                matched_alerts.add(match)
                detected += 1
                latencies.append(max(0.0, alerts[match][0]-onset))
        false_count += len(alerts)-len(matched_alerts)
    precision = detected/(detected+false_count) if detected+false_count else None
    recall = detected/true_count if true_count else None
    f1 = 2*precision*recall/(precision+recall) if precision is not None and recall is not None and precision+recall else 0.0
    return {"true_events": true_count, "detected_events": detected, "missed_events": true_count-detected,
            "false_alert_episodes": false_count, "precision": precision, "recall": recall,
            "f1": f1, "latencies_s": latencies}
