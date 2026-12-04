"""Extend only a currently green, declared phase. The engine owns phase transitions."""
from math import ceil


def signal_option(world, junction):
    s = world.snapshot
    group = world.groups.get(junction)
    state = next((v for v in s.junction_states if v.junction_id == junction), None)
    signal = next((v for v in s.signal_states if v.junction_id == junction), None)
    if not group or not state or not signal or signal.phase_id != state.active_phase_id:
        return None
    if not set(signal.state_string) <= set("rRGg") or not set(signal.state_string) & set("Gg"):
        return None
    phase = next((p for p in group.phases if p.phase_id == state.active_phase_id), None)
    if not phase or state.phase_remaining_s is None or state.phase_remaining_s <= 0:
        return None
    pressures = {}
    active_inputs = {world.movements[m].from_road_id for m in phase.movement_ids}
    conflicting_inputs = set()
    for p in group.phases:
        turns = [world.movements[m] for m in p.movement_ids]
        incoming = {t.from_road_id for t in turns}
        conflicting_inputs.update(incoming - active_inputs)
        outgoing = {t.to_road_id for t in turns}
        states = [world.readings.get(r) for r in incoming | outgoing]
        if any(r is None or r.queue is None or r.residual is None for r in states):
            return None
        pressures[p.phase_id] = max(0, sum(world.readings[r].queue for r in incoming)
                                    - sum(world.readings[r].queue for r in outgoing))
    if any(v.road_id in conflicting_inputs and v.vehicle_class in ("ambulance","police")
           and v.state != "arrived" for v in s.vehicles):
        return None
    turns = [world.movements[m] for m in phase.movement_ids]
    downstream = sorted({t.to_road_id for t in turns})
    if any(world.access.get(t.to_lane_id) is not True or world.access.get(t.from_lane_id) is not True
           or world.readings[t.to_road_id].residual < 3
           for t in turns):
        return None
    current = state.phase_remaining_s + state.phase_elapsed_s
    rival = max((v for k, v in pressures.items() if k != phase.phase_id), default=0)
    advantage = pressures[phase.phase_id] - rival
    # Limit extra wait on every other phase to five seconds per unmodified cycle.
    duration = min(180., phase.max_green_s, phase.default_green_s+5, current+5, current+advantage)
    if advantage < 2 or duration < max(current+1, phase.min_green_s):
        return None
    # Reserve one receiving slot per extra second per feeding lane, plus one unused slot.
    slots = {rid: ceil(duration-current)*len({t.from_lane_id for t in turns if t.to_road_id==rid})
             for rid in downstream}
    if any(world.readings[r].residual <= needed for r,needed in slots.items()):
        return None
    if len(group.phases) > 1 and not any(t.from_phase_id == phase.phase_id and t.to_phase_id != phase.phase_id
                                          for t in group.valid_transitions):
        return None
    return dict(junction_id=junction, phase_id=phase.phase_id, green_duration_s=duration,
                previous_duration_s=current, pressure_vehicles=advantage, downstream=downstream,
                receiving_slots=slots,
                approach_roads=sorted({t.from_road_id for t in turns}),
                cycle_s=sum(p.max_green_s+p.yellow_s+p.all_red_s for p in group.phases))
