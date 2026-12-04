# Urban City Asset Pack (glTF 2.0 / .glb)

A modular, low-poly realistic 3D asset pack built for real-time traffic and city simulators in Unity.

## Scale & Coordinate Conventions
- **Unit Scale:** 1 Unity unit = 1 metre.
- **Coordinate System:** Standard glTF 2.0 right-handed Y-up (`+Y` up). Unity glTF importers (e.g., `glTFast`) automatically convert handedness on import.
- **Modular Grid:** All primary road tiles and the grass terrain tile use a **12 m × 12 m** footprint for seamless snapping.
- **Transforms:** All transforms are baked/applied at the origin (`(0, 0, 0)`), scale `(1, 1, 1)`, rotation `(0, 0, 0)`.

## Origins & Pivots
- **Buildings:** Bottom-center pivot at `(0, 0, 0)` (ground floor sits at `Y = 0`).
- **Terrain Tile:** Centered on X and Z; top grass surface sits at `Y = 0` with a `0.2 m` soil skirt below `Y = 0`.
- **Vehicles:** Bottom-center pivot at `(0, 0, 0)` (bottom of tires at `Y = 0`), oriented facing `+Z` forward.
- **Roads & Sidewalks:** Centered on X and Z; asphalt road surface sits at `Y = 0`, sidewalks at `Y = 0.15 m`, lane markings at `Y = 0.015 m`.
- **Traffic Signals:** Base of pole at `(0, 0, 0)`, cantilever arm extending along `+X`, signal lenses facing `-Z`.

## Asset Inventory

| File | Description | Dimensions (W × H × D, m) | Triangles |
| :--- | :--- | :--- | ---: |
| `buildings/building_house_small_01.glb` | Small House 01 (Gable Cottage) | 8.6 × 6.4 × 8.5 | 332 |
| `buildings/building_house_small_02.glb` | Small House 02 (Modern Flat-Roof) | 9.2 × 5.95 × 7.7 | 108 |
| `buildings/building_house_small_03.glb` | Small House 03 (Brick Hip-Roof) | 9.0 × 7.6 × 8.5 | 524 |
| `buildings/building_medium_01.glb` | Medium Building 01 (4F Brick Retail) | 14.5 × 15.2 × 13.35 | 1380 |
| `buildings/building_medium_02.glb` | Medium Building 02 (5F Modern Office) | 16.3 × 19.6 × 12.3 | 276 |
| `buildings/building_medium_03.glb` | Medium Building 03 (4F Sandstone Commercial) | 14.4 × 15.2 × 14.4 | 1212 |
| `buildings/building_medium_04.glb` | Medium Building 04 (6F Balcony Residential) | 15.2 × 22.0 × 14.2 | 2280 |
| `buildings/building_large_01.glb` | Large Building 01 (8F Glass Corporate) | 21.0 × 30.2 × 17.0 | 216 |
| `buildings/building_large_02.glb` | Large Building 02 (9F Stepped Limestone) | 18.2 × 32.4 × 18.2 | 5028 |
| `buildings/building_large_03.glb` | Large Building 03 (10F Urban Hotel) | 22.4 × 34.5 × 15.4 | 4800 |
| `buildings/building_large_04.glb` | Large Building 04 (8F Civic Colonnade) | 24.18 × 28.0 × 16.18 | 540 |
| `buildings/building_large_05.glb` | Large Building 05 (11F L-Shaped Complex) | 20.2 × 39.6 × 18.2 | 6304 |
| `buildings/building_skyscraper_01.glb` | Skyscraper 01 (20F Tapered Glass Tower) | 22.0 × 74.0 × 22.0 | 352 |
| `buildings/building_skyscraper_02.glb` | Skyscraper 02 (24F Exoskeleton Tower) | 24.0 × 90.0 × 20.0 | 340 |
| `terrain/terrain_grass_tile.glb` | Modular Grass Field Tile (12m x 12m) | 12.0 × 0.2 × 12.0 | 204 |
| `vehicles/vehicle_sedan.glb` | City Sedan | 2.0 × 1.45 × 4.5 | 460 |
| `vehicles/vehicle_hatchback.glb` | Compact Hatchback | 1.91 × 1.48 × 4.0 | 460 |
| `vehicles/vehicle_suv.glb` | Urban SUV | 2.16 × 1.86 × 4.78 | 472 |
| `vehicles/vehicle_taxi.glb` | City Taxi | 2.0 × 1.65 × 4.48 | 460 |
| `vehicles/vehicle_sports_car.glb` | Sports Coupe | 2.16 × 1.22 × 4.38 | 472 |
| `vehicles/vehicle_van.glb` | Commercial Cargo Van | 2.23 × 2.25 × 5.28 | 448 |
| `vehicles/vehicle_bus.glb` | City Transit Bus | 2.74 × 3.3 × 10.58 | 460 |
| `vehicles/vehicle_delivery_truck.glb` | Box Delivery Truck | 2.56 × 3.2 × 7.23 | 448 |
| `roads/road_straight.glb` | Straight 2-Lane Road (12m x 12m) | 12.0 × 0.36 × 12.0 | 132 |
| `roads/road_curve_90.glb` | 90-Degree Curved Road (12m x 12m) | 12.0 × 0.35 × 12.0 | 388 |
| `roads/road_t_junction.glb` | T-Junction Road (12m x 12m) | 12.0 × 0.35 × 12.0 | 168 |
| `roads/road_intersection_4way.glb` | 4-Way Intersection (12m x 12m) | 12.0 × 0.35 × 12.0 | 348 |
| `roads/sidewalk_straight.glb` | Modular Sidewalk Straight (2m x 12m) | 2.0 × 0.36 × 12.0 | 24 |
| `roads/sidewalk_corner.glb` | Modular Sidewalk Corner (2m x 2m) | 2.0 × 0.36 × 2.0 | 36 |
| `roads/road_lane_markings.glb` | Standalone Lane Markings (12m) | 7.52 × 0.01 × 12.0 | 72 |
| `traffic_signals/traffic_light_red.glb` | Junction Traffic Light (Red Active) | 4.02 × 5.8 × 0.64 | 312 |
| `traffic_signals/traffic_light_green.glb` | Junction Traffic Light (Green Active) | 4.02 × 5.8 × 0.64 | 312 |

## Unity Import Guidance
1. Install **glTFast** (`com.unity.cloud.gltfast`) via the Unity Package Manager (Add package by name).
2. Copy the unzipped folder into your Unity project's `Assets/` directory.
3. Each `.glb` imports with embedded PBR metallic-roughness materials and flat-shaded normals.
4. Enable **Snap Settings** in Unity to `12` metres on X and Z for rapid road and terrain tile placement.
5. For vehicles, attach your traffic AI / waypoint follower script directly to the imported prefab root; forward motion aligns with `+Z`.

## Using Red & Green Traffic Light States
Two ready-to-use state variants are provided with identical pivots and geometry:
- `traffic_signals/traffic_light_red.glb` (emissive red lens active)
- `traffic_signals/traffic_light_green.glb` (emissive green lens active)

**Recommended Unity setup:**
- Place both prefabs as children of a single `TrafficLightController` GameObject at `(0, 0, 0)` and toggle `redVariant.SetActive(isRed)` / `greenVariant.SetActive(!isRed)` from your intersection state machine.
- Alternatively, extract the `SignalRedOn`, `SignalRedOff`, `SignalGreenOn`, and `SignalGreenOff` materials and swap them at runtime on a single mesh.
