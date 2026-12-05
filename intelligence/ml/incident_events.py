"""Episode matching on a single road, using only observed contiguous samples."""
from collections import defaultdict
import json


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
                          if i not in matched_alerts and onset <= start <= end), None)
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


def evaluate_identified_events(rows, max_gap_s=3.0):
    """Match alerts to distinct offline incident IDs within their observed road/time window.

    An alert beginning before onset is a false episode. One alert can match only
    one incident. Runs are isolated and recovery is measured only when a later
    sample exists on the detected road.
    """
    events = {}
    groups = defaultdict(list)
    for row in rows:
        run, road, time = row["run_id"], row["road_id"], row["simulation_time_s"]
        groups[(run, road)].append(row)
        for event_id in json.loads(row["event_ids"]):
            event = events.setdefault((run, event_id), {})
            event.setdefault(road, []).append(time)
    alerts = []
    for (run, road), samples in groups.items():
        samples.sort(key=lambda x: x["simulation_time_s"])
        active = None
        for row in samples:
            time = row["simulation_time_s"]
            if row["alert"]:
                if active is None or time-active[3] > max_gap_s:
                    active = [run, road, time, time]
                    alerts.append(active)
                else:
                    active[3] = time
            else:
                active = None
    matched = set()
    latencies, recovery_delays = [], []
    recoveries_observable = 0
    for (run, _), roads in sorted(events.items()):
        onset = min(min(times) for times in roads.values())
        possible = [(alert[2], i, alert) for i, alert in enumerate(alerts)
                    if i not in matched and alert[0] == run and alert[1] in roads
                    and min(roads[alert[1]]) <= alert[2] <= max(roads[alert[1]])]
        if not possible:
            continue
        _, index, alert = min(possible)
        matched.add(index)
        latencies.append(alert[2]-onset)
        end = max(roads[alert[1]])
        later = [row for row in groups[(run, alert[1])] if row["simulation_time_s"] > end]
        if later:
            recoveries_observable += 1
            clear = next((row["simulation_time_s"] for row in sorted(later, key=lambda x: x["simulation_time_s"])
                          if not row["alert"]), None)
            if clear is not None:
                recovery_delays.append(clear-end)
    detected = len(matched)
    false = len(alerts)-detected
    precision = detected/len(alerts) if alerts else None
    recall = detected/len(events) if events else None
    f1 = 2*precision*recall/(precision+recall) if precision is not None and recall is not None and precision+recall else 0.0
    return dict(true_events=len(events), detected_events=detected, missed_events=len(events)-detected,
                false_alert_episodes=false, precision=precision, recall=recall, f1=f1,
                latencies_s=latencies, recovery_observable_events=recoveries_observable,
                recovery_detected_events=len(recovery_delays), recovery_delays_s=recovery_delays)
