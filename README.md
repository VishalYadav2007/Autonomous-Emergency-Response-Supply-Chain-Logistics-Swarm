# Autonomous Emergency Response & Supply Chain Logistics Swarm

An end-to-end, real-time emergency response and supply chain coordination platform powered by a multi-agent AI swarm, live geospatial visualization, and dynamic route optimization. Built for rapid disaster coordination across **Karnataka** (with simulation support for emergencies such as floods, heavy rainfall, landslides, and road closures).

---

## Table of Contents

- [Problem Statement](#problem-statement)
- [System Architecture](#system-architecture)
- [Multi-Agent Swarm Design](#multi-agent-swarm-design)
- [Key Features](#key-features)
- [Tech Stack](#tech-stack)
- [Quality, Security & Reliability](#quality-security--reliability)
- [Getting Started](#getting-started)
- [End-to-End Demo Workflow](#end-to-end-demo-workflow)

---

## Problem Statement

During emergencies—such as severe floods, torrential rain, landslides, or sudden supply disruptions—coordinating essential relief deliveries becomes critical yet difficult due to damaged infrastructure, blocked roads, constrained regional stock, and fast-changing field conditions. Manual coordination can slow down supply matching, route selection, and convoy adjustments when conditions shift mid-transit.

This system addresses that gap by continuously monitoring hazards and fleet status, matching relief needs with regional inventory, computing safe delivery routes around affected zones, and coordinating dispatches and mid-route adaptations autonomously across specialized AI agents.

---

## System Architecture

The platform combines a **FastAPI** backend and **multi-agent orchestration layer** with a **React + Vite + Leaflet** command-center frontend and real-time updates.

```text
+-----------------------------------------------------------------------+
|                     COMMAND CENTER DASHBOARD (UI)                     |
|  [Incidents & Filters]   [Karnataka Live Map]   [Agent / Fleet Tabs]  |
+-----------------------------------+-----------------------------------+
                                    |
                         REST / WebSockets / Live State
                                    |
                                    v
+-----------------------------------------------------------------------+
|                 SUPERVISOR & MULTI-AGENT SWARM (Python)               |
|  Hazard & Weather | Inventory & Supplier | Routing & Fleet | Dispatch|
|                         Re-Routing Watchdog                           |
+-----------------+-----------------+-----------------+-----------------+
                  |                 |                 |
                  v                 v                 v
          [Gemini / Fallback] [Regional Stock & [Routes / Graph &
           Reasoning Layer     Fleet State]      Hazard Zones]
```

---

## Multi-Agent Swarm Design

Instead of relying on a single monolithic prompt, decision-making is divided across coordinated roles overseen by a central supervisor:

- **Supervisor / Coordinator:** Orchestrates agent handoffs, resolves resource or routing conflicts, maintains shared workflow state, and finalizes dispatch decisions.
- **Hazard & Weather Agent:** Monitors weather/hazard signals, rainfall/water-level alerts, and road closures to flag high-risk zones and blocked corridors.
- **Inventory & Supplier Agent:** Tracks regional warehouse/supplier stock levels (such as water kits, food/rations, and medical supplies) and reserves available inventory without double-booking.
- **Routing & Fleet Agent:** Monitors fleet/unit availability and computes safe routes around blocked or hazardous segments.
- **Re-Routing Watchdog Agent:** Continuously watches active dispatches and triggers immediate re-routing and status updates if new hazards block a path mid-delivery.

---

## Key Features

- **Karnataka Command-Center Map:** Interactive geospatial map displaying regional hubs, warehouses, relief camps, active convoys, closed roads, and safe/rerouted paths.
- **Relief Request & Hazard Simulation:** Submit new emergency relief requests or trigger hazard/roadblock simulations to test autonomous agent responses live.
- **Live Agent Reasoning & Telemetry:** Inspect incident feeds, supply and fleet availability, active convoys, rerouted counts, and step-by-step agent decisions.
- **Resilient Execution & Fallbacks:** Supports Gemini (`google-genai`) and Google Maps/Routes integration alongside deterministic local/rule fallbacks when external keys or APIs are unavailable.

---

## Tech Stack

- **Backend:** Python, FastAPI, WebSockets, Pydantic, Pytest
- **AI & Geospatial Services:** Google GenAI (`google-genai` / Gemini), Google Maps / Routes APIs (with local routing/fallback support)
- **Frontend:** React, Vite, Leaflet, ESLint
- **Tooling & Workflow:** OpenCode, Antigravity, Claude Code

---

## Quality, Security & Reliability

The codebase is structured around strong engineering practices:

- **Modular & Maintainable Code:** Clear separation between API routes, multi-agent orchestration, state/data handling, and UI components.
- **Security & Input Hygiene:** Environment-based configuration (`.env` / `.env.example` with no hardcoded secrets), strict input validation, safe error handling, and restricted cross-origin configuration.
- **Performance & Efficiency:** Bounded caches, non-blocking async operations, clean resource lifecycle handling, and optimized UI rendering.
- **Automated Testing & Accessibility:** Unit and integration test coverage alongside semantic HTML, ARIA attributes, keyboard accessibility, and high-contrast visual hierarchy.

---

## Getting Started

### 1. Clone the Repository

```bash
git clone <your-repository-url>
cd <your-repository-folder>
```

### 2. Configure Environment Variables

Create a `.env` file in `backend/` (using `.env.example` as a reference) and add your API keys as needed:

```env
GEMINI_API_KEY=your_gemini_api_key_here
GOOGLE_MAPS_API_KEY=your_google_maps_api_key_here
ALLOWED_ORIGINS=http://localhost:5173,http://localhost:5174
```

> **Note:** Never commit your `.env` file containing real API keys to version control.

### 3. Run the Backend

```bash
cd backend
python -m venv .venv

# Windows PowerShell:
.\.venv\Scripts\Activate.ps1

# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --reload --port 8021
```

### 4. Run the Frontend

```bash
cd frontend
npm install
npm run dev -- --port 5174
```

### 5. Run Tests & Lint Checks

```bash
# Backend tests
cd backend
pytest -v

# Frontend lint & build
cd frontend
npm run lint
npm run build
```

*Adjust commands if your local setup invokes `python -m pytest` or direct `eslint` / `vite` binaries.*

---

## End-to-End Demo Workflow

1. **Launch & Inspect:** Open the frontend dashboard and verify the Karnataka map, active incidents, inventory/fleet status, and agent feed are live.
2. **Submit Relief Need:** Create a relief request specifying supplies, quantity, and target location/zone.
3. **Observe Swarm Coordination:** Watch the agents evaluate hazards, check and reserve supplier stock, assign a vehicle, and compute a safe route.
4. **Trigger a Mid-Transit Hazard:** Simulate a new flood or road closure and confirm the watchdog/routing flow adapts the route and logs the update in real time.

---

## Google Services & Fallback Integration

| Service | Module / Symbol | Configuration | Graceful Fallback |
|---|---|---|---|
| **Google GenAI (`google-genai`)** | `backend/app/llm/providers.py` (`GeminiProvider`, `LLMRouter`) | `GEMINI_API_KEY`, `GEMINI_MODEL` (`gemini-3.5-flash-lite`) | Falls back to local Ollama or deterministic rule engine; UI displays a **Fallback mode** badge |
| **Google Maps Routes API v2 & Places API (New)** | `backend/app/services/google_maps.py` (`GoogleMapsService`) | `GOOGLE_MAPS_API_KEY`, `GOOGLE_ROUTES_TIMEOUT_S` | TTL-cached HTTPS client; falls back to Karnataka `RoadNetwork` Dijkstra routing & static hubs (`Routing fallback` indicator) |
| **Frontend API / WebSocket Base** | `frontend/src/api.js` | `VITE_API_BASE_URL` (or `VITE_API_URL`) | Defaults to same-origin proxy when bundled or running via Vite dev proxy |

