from intelligence.analytics.scientific_benchmark import _paired_speed_differences


def test_missing_measurements_do_not_pair_different_seeds():
    rows = [
        {"seed": 1, "arm": "manual", "avg_speed_mps": 10.0},
        {"seed": 1, "arm": "ai_collaborative_ml", "avg_speed_mps": None},
        {"seed": 2, "arm": "manual", "avg_speed_mps": 20.0},
        {"seed": 2, "arm": "ai_collaborative_ml", "avg_speed_mps": 23.0},
    ]
    assert _paired_speed_differences(rows, (1, 2)) == [3.0]
