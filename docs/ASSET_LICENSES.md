# Brain V2 — External Reference & Asset Register

## Candidate Repository References (Evaluated)
| Repository | Relevance | Status | License / Attribution |
|---|---|---|---|
| `https://github.com/eclipse-sumo/sumo` | Authoritative traffic simulation engine (`sumolib` / TraCI / `.net.xml`) | **Approved & Verified on LOQ** (SUMO 1.29.0 + TraCI; external engine & Python tooling only — do not copy C++/GPL source) | `EPL-2.0 OR GPL-2.0-or-later` — Eclipse Foundation / DLR |
| `https://github.com/TheAndreyZakharov/UrbanFlow-AI` | Full-stack FastAPI + SUMO/TraCI + OSM + React/Vite/Three.js reference | Evaluated — safe to reuse/adapt patterns with attribution | `Apache-2.0` — Andrey Zakharov |
| `https://github.com/sidewalklabs/sumo-web3d` | Legacy WebGL Three.js + TraCI WebSocket diff-streaming & UX reference (archived Apr 2023) | UX reference only (Click Details, Follow Vehicle, Quick Find) — no EPL-2.0 code copied | `EPL-2.0` — Sidewalk Labs |
| `https://github.com/jeroenvanriel/traffic-viz` | Offline FCD 3D replay, polygon-offset lane markings, snapshot/delta playback concepts | **Concept reference only — DO NOT copy code** (no LICENSE file in repo) | Unlicensed (All rights reserved by default) |

## 3D Asset & Procedural Geometry Strategy
- **Procedural 3D City & Vehicles (Three.js + React Three Fiber):** Built natively in `frontend/src/world/` using instanced meshes (`InstancedMesh`), shared geometries/materials, and `NetworkDefinition` lane geometry for 60 FPS performance on RTX 4050.
- **External GLTF/GLB Assets (Optional):** **Kenney** (CC0), **Poly Haven** (CC0), **Quaternius** (CC0) — record any downloaded pack here before adding to `frontend/public/assets/`.
