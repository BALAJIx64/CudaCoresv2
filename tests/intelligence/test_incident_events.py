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


def test_persistent_alert_cannot_detect_an_event_that_begins_after_it():
    rows = [dict(run_id="r", road_id="a", simulation_time_s=t, truth=t >= 2, alert=True)
            for t in (0, 2, 4)]
    result = evaluate_episodes(rows)
    assert result["missed_events"] == 1
    assert result["false_alert_episodes"] == 1


def test_gaps_and_run_boundaries_break_episodes():
    rows = [dict(run_id=run, road_id="a", simulation_time_s=t, truth=True, alert=True)
            for run, t in [("r1", 0), ("r1", 10), ("r2", 0)]]
    result = evaluate_episodes(rows)
    assert result["true_events"] == 3
    assert result["detected_events"] == 3
