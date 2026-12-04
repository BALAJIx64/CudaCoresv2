"""Extend only a currently green, declared phase. The engine owns phase transitions."""
from math import ceil


def signal_option(world, junction, peer_load=None):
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
    current = state.phase_remaining_s + state.phase_elapsed_s
    peer_load = peer_load or {}
    downstream_congested = any(
        peer_load.get(r, 0.0) >= 0.80
        or (world.readings[r].occupancy is not None and world.readings[r].occupancy >= 0.80)
        or world.readings[r].residual < 3
        for r in downstream
    )
    emergency_on_active = any(
        v.road_id in active_inputs and v.vehicle_class in ("ambulance", "police") and v.state != "arrived"
        for v in s.vehicles
    )
    upstream_has_headroom = all(
        world.readings[r].occupancy is not None
        and world.readings[r].occupancy < 0.85
        and world.readings[r].residual >= 3
        for r in active_inputs
    )
    if downstream_congested and not emergency_on_active and upstream_has_headroom and len(group.phases) > 1:
        floor_green = max(phase.min_green_s, phase.default_green_s - 5.0)
        metered_duration = max(floor_green, current - 5.0)
        if metered_duration <= current - 1.0:
            max_ds_occ = max(
                max(peer_load.get(r, 0.0), world.readings[r].occupancy or 0.0)
                for r in downstream
            )
            return dict(
                intent="upstream_metering",
                junction_id=junction,
                phase_id=phase.phase_id,
                green_duration_s=metered_duration,
                previous_duration_s=current,
                min_green_s=phase.min_green_s,
                max_green_s=phase.max_green_s,
                default_green_s=phase.default_green_s,
                pressure_vehicles=max(1, round(max_ds_occ * 10)),
                downstream=downstream,
                receiving_slots={},
                approach_roads=sorted({t.from_road_id for t in turns}),
                cycle_s=sum(p.max_green_s + p.yellow_s + p.all_red_s for p in group.phases),
            )
    if any(world.access.get(t.to_lane_id) is not True or world.access.get(t.from_lane_id) is not True
           or world.readings[t.to_road_id].residual < 3
           for t in turns):
        return None
    if current < phase.default_green_s - 0.5 and not downstream_congested:
        restored = min(phase.default_green_s, phase.max_green_s, current + 5.0)
        if restored >= current + 1.0:
            slots = {rid: ceil(restored - current) * len({t.from_lane_id for t in turns if t.to_road_id == rid})
                     for rid in downstream}
            if not any(world.readings[r].residual <= needed for r, needed in slots.items()):
                return dict(
                    intent="signal_restoration",
                    junction_id=junction,
                    phase_id=phase.phase_id,
                    green_duration_s=restored,
                    previous_duration_s=current,
                    min_green_s=phase.min_green_s,
                    max_green_s=phase.max_green_s,
                    default_green_s=phase.default_green_s,
                    pressure_vehicles=max(1, round(restored - current)),
                    downstream=downstream,
                    receiving_slots=slots,
                    approach_roads=sorted({t.from_road_id for t in turns}),
                    cycle_s=sum(p.max_green_s + p.yellow_s + p.all_red_s for p in group.phases),
                )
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
    return dict(intent="green_extension", junction_id=junction, phase_id=phase.phase_id, green_duration_s=duration,
                previous_duration_s=current, min_green_s=phase.min_green_s, max_green_s=phase.max_green_s,
                default_green_s=phase.default_green_s, pressure_vehicles=advantage, downstream=downstream,
                receiving_slots=slots,
                approach_roads=sorted({t.from_road_id for t in turns}),
                cycle_s=sum(p.max_green_s+p.yellow_s+p.all_red_s for p in group.phases))
