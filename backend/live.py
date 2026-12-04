"""Factory for the LOQ SUMO engine in an integrated checkout on an authorized host."""
from backend.main import ROOT, create_app
from shared.contracts import NetworkDefinition


def create_live_app():
    from simulation.engine.sumo_engine import SumoSimulatorEngine
    def district():
        path = ROOT/"data/networks/urban_district_v2.network.json"
        return NetworkDefinition.model_validate_json(path.read_bytes())
    # Future adapters can publish public lane availability without exposing incident truth.
    return create_app(SumoSimulatorEngine, default_network=district,
                      availability=lambda engine:getattr(engine, "observed_lanes", None))
