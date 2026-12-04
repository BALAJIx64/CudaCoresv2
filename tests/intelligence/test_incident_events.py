from intelligence.ml.incident_events import evaluate_episodes


def test_two_events_and_false_alert_on_same_road_are_counted_separately():
    rows = [
        dict(run_id="r", road_id="a", simulation_time_s=t, truth=truth, alert=alert)
        for t, truth, alert in [(0, 0, 1), (2, 0, 0), (4, 1, 0), (6, 1, 1),
                                (8, 0, 0), (10, 1, 1), (12, 0, 0)]
    ]
    result = evaluate_episodes(rows)
    assert result["true_events"] == 2
    assert result["detected_events"] == 2
    assert result["false_alert_episodes"] == 1
    assert result["latencies_s"] == [2, 0]
