import pytest

from backend.runtime.owner import Runtime
from backend.runtime.replay import Scenario, network
from backend.storage.journal import Journal
from intelligence.optimization.signals import signal_option
from intelligence.safety.commands import validate_envelope
from shared.constants import ManagementMode, VehicleClass
from simulation.interface import SimulationConfig


@pytest.fixture
def runtime():
    sim = Scenario()
    run = Runtime(sim, Journal(":memory:"),sim.observed_lanes)
    run.start(SimulationConfig(run_id="safety", network=network(),step_duration_s=1))
    yield run
    run.lifecycle("stop")
    run.journal.close()


def test_manual_and_transfer_cancels_accepted_commands(runtime):
    r = runtime
    r.step()
    assert not r.control.commands
    original = r.world.snapshot
    r.mode(ManagementMode.AI_INJECTOR)
    assert len(r.control.pending) == 2
    assert r.control.applied == 0
    r.mode(ManagementMode.MANUAL)
    assert not r.control.pending
    assert all(c.ack.status=="cancelled" for c in r.control.commands.values())
    assert r.world.snapshot.sequence == original.sequence
    assert r.world.snapshot.vehicles == original.vehicles
    r.step()
    assert r.control.applied == 0


def test_pending_approval_revalidated_after_closure(runtime):
    r = runtime
    r.engine.vehicle_class = VehicleClass.AMBULANCE
    r.mode(ManagementMode.AI_INJECTOR)
    pending, = r.control.approvals.values()
    assert pending.command is None
    r.availability = lambda s:r.engine.observed_lanes(s) | {"bypass-0":False}
    r.step()
    r.authorize(pending.record.decision_id,True)
    assert pending.record.outcome == "rejected"
    assert pending.command is None
    assert "capacity" in str(pending.record.rejection_reasons)


@pytest.mark.parametrize("approved", [False, True])
def test_emergency_itinerary_review_is_idempotent(runtime,approved):
    r = runtime
    r.engine.vehicle_class = VehicleClass.AMBULANCE
    r.mode(ManagementMode.AI_INJECTOR)
    pending, = r.control.approvals.values()
    r.authorize(pending.record.decision_id,approved)
    count = len(r.control.commands)
    with pytest.raises(ValueError,match="no longer"):
        r.authorize(pending.record.decision_id,True)
    assert len(r.control.commands) == count
    if approved:
        assert pending.ack.status == "accepted"
        r.step()
        assert pending.ack.status == "applied"
    else:
        assert pending.command is None


def test_conflicting_proposals_and_stale_envelopes(runtime):
    r = runtime
    r.mode(ManagementMode.AI_INJECTOR)
    review = next(iter(r.control.pending.values()))
    clone = review.proposal.model_copy(update={"proposal_id":"competing"})
    r.control.consider(clone,10)
    assert next(reversed(r.control.decisions.values())).record.outcome == "rejected"
    assert r.control.rejected == 1
    c,s,caps = review.command,r.world.snapshot,r.control.caps
    assert validate_envelope(c,s,caps,{c.command_id})
    for fields in ({"expected_state_sequence":s.sequence+1},{"mode_epoch":99},{"run_id":"other"},
                   {"expires_at_s":s.simulation_time_s},{"authorization_status":"pending_approval"}):
        assert validate_envelope(c.model_copy(update=fields),s,caps,{})
    assert validate_envelope(c,s,caps,{}) is None


def test_clearance_starvation_and_missing_availability(runtime):
    r = runtime
    s = r.engine.step()
    s.signal_states[0].state_string="yr"
    r.world.ingest(s,r.engine.observed_lanes(s))
    assert signal_option(r.world,"merge") is None
    s = r.engine.step()
    next(x for x in s.road_states if x.road_id=="bypass").queue_length_vehicles=18
    r.world.ingest(s,r.engine.observed_lanes(s))
    assert signal_option(r.world,"merge") is None
    s = r.engine.step()
    r.world.ingest(s,{})
    assert signal_option(r.world,"merge") is None


def test_unconfirmed_command_times_out_without_resubmission(runtime):
    r = runtime
    r.mode(ManagementMode.AI_INJECTOR)
    original = dict(r.control.pending)
    r.engine.get_command_status = lambda command_id: None
    for _ in range(12):
        r.step()
    assert set(original)==set(r.control.pending)
    assert all(c.record.outcome=="execution unconfirmed after expiry" for c in original.values())
    assert r.control.applied == 0
