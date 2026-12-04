# Brain V2 — World Design

## Traffic Convention
- **Left-Hand Traffic (LHT):** Suitable for the Indian urban context.
- Enforced at the SUMO network compilation level via `netconvert --lefthand true`, clockwise roundabout circulation (`J_P1 -> J_P2 -> J_P3 -> J_P4 -> J_P1`), and left-offset lane geometries in `NetworkDefinition`.

## Urban District Topology (`brain-urban-district-v2`)
- **Scale:** ~1.5 km x 1.5 km (`x_m` in `[-750, 750]`, `y_m` in `[-750, 750]`, `local_cartesian_meters_z_up`).
- **Managed Junctions (8):** `J_M1` (Central Commercial Plaza), `J_M2` (West Police & Civic Cross), `J_M3` (North-West Residential Gate), `J_M4` (North-East Hospital Junction), `J_M5` (East Market Loop Junction), `J_M6` (South-East Industrial Freight Hub), `J_M7` (South Bypass Interchange), `J_M8` (South-West Parkside Junction).
- **Passive Intersections (6):** 4-node Central Park Roundabout (`J_P1`–`J_P4`), Parkside Residential Unsignalized T (`J_P5`), Market-Industrial Connector (`J_P6`).
- **Entry/Exit Gateways (8 pairs):** `J_G1`–`J_G8` boundary gateways (`entry_gateways` + `exit_gateways`).
- **Road Variety (52 directed segments):** Curved and straight multi-lane arterials (2–3 lanes), narrow 1-lane residential streets (lorries restricted), clockwise roundabout ring, one-way relief/local streets (`R_M5_P4_1W`, `R_P5_M8_1W`), and hospital/police emergency corridors.
- **Zones & Landmarks:** Residential (NW/SW), Commercial (Central/East), Industrial Freight Depot (SE), City General Hospital (NE), Central Police HQ (West), Central Botanical Park & Parkside Green.
- **Vehicles:** Configurable 150–300 active vehicles (`car`, `bus`, `lorry`, `police`, `ambulance`) with deterministic seeded OD demand, legal routing, signal compliance, and trip completion.
- **Adverse Situations:** Vehicle breakdowns, accidents, partial lane obstructions, complete road blockages, junction failures, signal failures, demand surges, and emergency vehicle movement.
