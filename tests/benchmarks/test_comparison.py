from backend.benchmark import replay_runtime
from backend.runtime.replay import network
from intelligence.analytics.benchmark import Experiment,compare
from simulation.interface import SimulationConfig


def test_matched_replay_is_repeatable_and_counts_unfinished_vehicles():
    config = SimulationConfig(network=network(8),run_id="test",step_duration_s=1)
    experiment = Experiment(seeds=[1,2],warmup_steps=2,measurement_steps=12)
    result = compare(replay_runtime,config,experiment)
    assert result==compare(replay_runtime,config,experiment)
    for pair in result["pairs"]:
        manual,ai = pair["MANUAL"],pair["AI_INJECTOR"]
        assert manual["is_mock"] and ai["is_mock"]
        assert manual["applied"]==0 and ai["applied"]==2
        assert manual["unfinished"]==ai["unfinished"]==1
        assert manual["travel_s"] is None
        assert manual["mean_max_queue"]==ai["mean_max_queue"]==12
