# Brain — Project Direction

## 1. Confirmed Project Requirements

### 1.1 Core Vision
- **Product:** Brain — Intelligent Multi-Agent Traffic Management and Road Safety System.
- **Approach:** Simulation-first, operating inside a fully autonomous, synthetic 3D urban traffic environment.
- **Core Product:** The multi-agent intelligence system; the 3D simulation serves as the testing and demonstration environment.
- **Scope Boundary:** No CCTV footage, computer vision, YOLO, ByteTrack, or camera calibration dependencies.

### 1.2 Autonomous 3D Urban Environment
The environment must support:
- A sufficiently large predefined urban road network (not restricted to a basic rectangular four-junction grid).
- Irregular and curved roads, one-way and two-way roads, and single-lane and multi-lane roads.
- Diverse junctions, intersections, roundabouts, and traffic signals.
- Legal turning movements, speed limits, road restrictions, and multiple alternative routes.
- Landmarks and zones: residential and commercial areas, hospitals, police stations, and vehicle entry/exit points.

### 1.3 Autonomous Vehicle Simulation
Vehicles must independently navigate the environment with:
- Randomized spawning at valid entry locations and reachable destination selection.
- Independent legal route selection, lane following, acceleration/braking, and vehicle separation.
- Compliance with traffic signals, speed limits, and turning restrictions.
- Destination arrival and vehicle removal.
- Diverse vehicle categories and driving characteristics, including police vehicles and ambulances.
- Normal navigation operating independently of Brain's traffic management intelligence, with congestion emerging from actual vehicle behaviour.

### 1.4 Adverse Situations
The simulation must support configurable or randomized incidents:
- Vehicle breakdowns, accidents, partial lane obstructions, and complete road blockages.
- Junction failures, traffic signal failures, sudden traffic demand surges, emergency vehicle movement, and multiple simultaneous incidents.
- Agent responses must never be hardcoded to specific incident scenarios.

### 1.5 Shared World Model
Brain must maintain an accurate representation derived from actual simulation telemetry:
- Directed road network graph, junction/lane connectivity, legal turning movements, and road capacities.
- Vehicle occupancy, traffic flow, average speeds, queue lengths, and dynamic travel costs.
- Incident observations, congestion forecasts, emergency vehicle information, and historical traffic measurements.

### 1.6 Multi-Agent Intelligence & Interventions
- Logical agents dynamically created per managed junction or traffic management region based on the loaded road network.
- Independent local context, anomaly detection, congestion prediction, safety risk identification, candidate generation, inter-agent communication, alternative route evaluation, and capacity assessment.
- A network-level coordinator to evaluate conflicts and network-wide consequences.
- Supported interventions: dynamic vehicle rerouting, coordinated signal timing adjustments, congestion prevention, traffic redistribution, emergency vehicle prioritization, incident response, network recovery, and secondary congestion prevention.
- Safety validation against regulations, legal movements, and operational constraints, explicitly distinguishing autonomous actions from human-approval-required interventions.

### 1.7 Explainable Intelligence & Application Interfaces
- Three principal interfaces:
  1. **Interactive 3D Simulation Environment**
  2. **Brain Intelligence and Decision Centre** (agent status, observations, inter-agent communication, detected incidents, congestion predictions, decision trees, evaluation scores, rejected alternatives & reasons, safety validation, approval requests, executed actions, outcomes)
  3. **Performance Analytics** (reproducible comparisons between conventional traffic management and Brain-enabled management using actual simulation metrics)

---

## 2. Unresolved Technical Decisions (Pending Next Phase)

No implementation or technology selection has been finalized yet. The following decisions remain open for the next phase:
- **3D & Traffic Simulation Engine:** Selection of the 3D rendering and traffic simulation stack.
- **Backend & Multi-Agent Runtime:** Language, framework, and inter-agent communication protocol.
- **Frontend Stack:** Framework and 3D visualization integration approach.
- **Telemetry & Control Contracts:** Exact schemas and transport protocols between the simulation environment, Brain coordinator, and dashboard.
- **Team Directory Ownership:** Exact repository directory boundaries between LEGION and LOQ.
