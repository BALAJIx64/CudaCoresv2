from intelligence.ml.incident_events import evaluate_episodes, evaluate_identified_events
from intelligence.ml.features import FEATURE_COLUMNS
from intelligence.ml.dataset import incident_observation_eligible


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


def test_identified_events_are_deduplicated_across_roads():
    rows = [
        dict(run_id="r", road_id=road, simulation_time_s=t, event_ids=event, alert=alert)
        for road, t, event, alert in [
            ("a", 0, "[]", True), ("a", 2, '["i1"]', False),
            ("a", 4, '["i1"]', True), ("a", 6, "[]", False),
            ("b", 2, '["i1"]', False), ("b", 4, '["i1"]', False),
            ("b", 6, '["i2"]', True), ("b", 8, "[]", False),
        ]
    ]
    result = evaluate_identified_events(rows)
    assert result["true_events"] == 2
    assert result["detected_events"] == 2
    assert result["false_alert_episodes"] == 1
    assert result["recovery_detected_events"] == 2


def test_private_event_metadata_is_not_a_live_model_feature():
    assert "event_ids" not in FEATURE_COLUMNS
    assert "incident_label" not in FEATURE_COLUMNS


def test_closed_and_unknown_roads_have_distinct_incident_eligibility():
    assert incident_observation_eligible({"observation_valid": 0, "road_open_flag": 0})
    assert incident_observation_eligible({"observation_valid": 1, "road_open_flag": -1})
    assert not incident_observation_eligible({"observation_valid": 0, "road_open_flag": -1})
