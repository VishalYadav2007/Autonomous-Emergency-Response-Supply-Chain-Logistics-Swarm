# Disaster Response Engine

Flood and landslide response console for Karnataka. Gauge readings and field reports go through a
four-step agent pipeline that classifies the hazard, books relief camp places, assigns ambulances
and rescue units, and issues a dispatch order. Every model decision is checked against the real
availability of units, camps and roads before anything is committed.

**Live demo:** https://disaster-response-engine.onrender.com
(free Render instance: the first load after a quiet period takes about a minute while it wakes up)

**Walkthrough video:** [docs/demo/walkthrough.mp4](docs/demo/walkthrough.mp4) (2 min 50 s)

![Dashboard](docs/screenshots/01-dashboard.png)

## What it does

- Simulates a gauge network of 7 river stations and 8 rain stations across Karnataka. Readings above a
  station's warning mark open an incident; an operator can also file a field report or enter a gauge
  reading by hand.
- Classifies each observation with the IMD 24-hour rainfall bands (64.5 / 115.6 / 204.5 mm) and the
  station's warning and danger marks. Heavy rain on highland districts is treated as landslide risk.
- Runs the incident through four agents (LangGraph):

  ```
  Hazard analyst ──► Orange/Red ──► Logistics planner ─┐
        │                       └─► Medical officer ───┤
        └────────► Green/Yellow ───────────────────────┴─► Incident commander
  ```

  | Agent | Decides | Checked against |
  |---|---|---|
  | Hazard analyst | Alert level, evacuee estimate, road closures | Level can only stay or rise one step from the measured band; closures must be roads touching the district and must leave it reachable |
  | Logistics planner | Relief camps and rescue units (boats for floods, Fire and Rescue teams for landslides) | Only camps with free places; overflow is placed in the next nearest camp; only available units |
  | Medical officer | Ambulances | Only available units; Red alerts must include an ALS ambulance if one is in range |
  | Incident commander | Commits the plan and writes the radio dispatch order | Units are reserved under a lock, so two incidents processed at once cannot book the same ambulance |

  Corrections are stored in the incident's decision trace and shown in the UI, so you can see where
  the model was overruled and why.
- Routes every unit with Dijkstra over a district road graph using monsoon travel times (slower on
  ghat roads). Closed roads are skipped, so closing a highway changes ETAs and routes immediately.
- Streams everything to the dashboard over a WebSocket: incidents appear as they start, and each
  agent step fills in as it finishes.

## Models

Each agent call goes through a provider chain:

1. **Gemini** (`gemini-2.5-flash`) when `GEMINI_API_KEY` is set
2. **Ollama** running locally (tested with `qwen3:8b` and `qwen3:4b`) when the server is reachable
3. **Rule engine** when neither answers, so the pipeline never stalls

Both models are called with a JSON schema for structured output (`responseJsonSchema` for Gemini,
`format` for Ollama). If a model times out or returns something unusable, that one step falls back to
the rule-based answer and the trace records why.

The top bar shows which model is answering. On a laptop GPU (RTX 5050, 8 GB) with `qwen3:8b`, a full
four-agent decision takes 5 to 8 seconds once the model is loaded.

## Screenshots

| | |
|---|---|
| ![Field report form](docs/screenshots/03-report-input.png) **Input:** field report | ![Pipeline running](docs/screenshots/04-pipeline-running.png) Agents working through the report |
| ![Report output](docs/screenshots/05-report-output.png) **Output:** dispatch order, units, camps, routes | ![Decision trace](docs/screenshots/02-decision-trace.png) Decision trace with validator corrections |
| ![Resources](docs/screenshots/06-resources.png) Road closures, camp occupancy, unit status | ![Reroute](docs/screenshots/07-reroute.png) Bengaluru to Mysuru closed: units detour via Chikkamagaluru |
| ![Gauge input](docs/screenshots/08-gauge-input.png) **Input:** manual rain gauge reading | ![Gauge output](docs/screenshots/09-gauge-output.png) **Output:** 236 mm at Peermade becomes a Red landslide alert |
| ![API docs](docs/screenshots/10-api-docs.png) REST API (OpenAPI) | ![Mobile](docs/screenshots/11-mobile.png) Narrow screens |

## API

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/incidents` | File a field report; returns the finished incident |
| `POST` | `/api/readings` | Submit a gauge reading; opens an incident if above the warning mark |
| `GET` | `/api/incidents` | Incident history (`limit`, `district`, `level` filters) |
| `GET` | `/api/incidents/{id}` | One incident with its full trace |
| `GET` | `/api/snapshot` | Units, camps, roads, gauges, model status |
| `POST` | `/api/roads/{id}` | Close or reopen a road, e.g. `BLR-MYS` |
| `POST` | `/api/simulation` | Pause or resume the gauge feed |
| `WS` | `/ws/live` | Live stream: `snapshot`, `incident.started`, `incident.step`, `incident.completed`, `world` |

Interactive docs are at `/docs`.

Example, run locally with Ollama:

```bash
curl -X POST http://localhost:8020/api/incidents -H "Content-Type: application/json" -d '{
  "district": "MYS", "hazard": "flood", "level": "Red",
  "note": "Kaveri over the bank at Srirangapatna, 40 houses flooded",
  "reporter": "Village officer, Srirangapatna"
}'
```

Response (trimmed):

```json
{
  "id": "KA-1209-0001",
  "level": "Red",
  "status": "dispatched",
  "order": "Flood incident in Mysuru district, Kaveri over the bank at Srirangapatna, 40 houses flooded. Ambulance AMB-MYS-01 is on site, AMB-BLR-01 arriving in 2 hours 40 minutes. Rescue units BOAT-MYS-01 is on site, BOAT-MGL-01 arriving in 7 hours. Road closure: CKM-SHM.",
  "plan": {
    "ambulances": [
      { "id": "AMB-MYS-01", "district": "MYS", "eta_min": 0.0, "path": ["MYS"] },
      { "id": "AMB-BLR-01", "district": "BLR", "eta_min": 160.0, "path": ["BLR", "MYS"] }
    ],
    "rescue_units": [{ "id": "BOAT-MYS-01", "eta_min": 0.0 }, { "id": "BOAT-MGL-01", "eta_min": 404.0 }],
    "shelters": [{ "id": "SH-MYS-01", "people": 130 }, { "id": "SH-BLR-01", "people": 249 }],
    "road_closures": ["CKM-SHM"]
  },
  "trace": [
    { "agent": "Hazard analyst", "provider": "ollama", "latency_ms": 1783, "notes": [] },
    { "agent": "Logistics planner", "provider": "ollama", "latency_ms": 2186,
      "notes": ["SH-MYS-01 limited to 130 people (130 free places)", "Placed 249 more people at SH-BLR-01"] },
    { "agent": "Medical officer", "provider": "ollama", "latency_ms": 3583, "notes": [] },
    { "agent": "Incident commander", "provider": "ollama", "latency_ms": 1902, "notes": [] }
  ],
  "total_ms": 7278
}
```

Here the model put all 379 evacuees in the Mysuru camp, which had 130 free places. The validator
capped it at 130 and moved the other 249 to the next nearest camp.

## Run locally

Requirements: Python 3.11+, Node 20+, and optionally [Ollama](https://ollama.com) or a Gemini API key.

```bash
# backend
cd backend
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # add GEMINI_API_KEY and/or set OLLAMA_MODEL
uvicorn app.main:app --port 8020

# frontend (second terminal)
cd frontend
npm install
npm run dev                     # http://localhost:5173, proxies /api and /ws to :8020
```

For Ollama: `ollama pull qwen3:8b` (or `qwen3:4b` on smaller GPUs) and set `OLLAMA_MODEL`.

Single container, as deployed:

```bash
docker build -t disaster-response-engine .
docker run -p 8000:8000 -e GEMINI_API_KEY=... disaster-response-engine
```

### Configuration

| Variable | Default | |
|---|---|---|
| `GEMINI_API_KEY` | empty | Enables Gemini |
| `GEMINI_MODEL` | `gemini-2.5-flash` | |
| `OLLAMA_URL` | `http://localhost:11434` | |
| `OLLAMA_MODEL` | `qwen3:4b` | |
| `LLM_MODE` | `auto` | `auto`, `gemini`, `ollama` or `rules` |
| `SIM_INTERVAL_S` | `25` | Seconds between simulated gauge readings |
| `SECONDS_PER_SIM_MINUTE` | `2.0` | Time compression for unit travel and road reopening |

## Tests

```bash
cd backend
pip install pytest pytest-asyncio
pytest
```

17 tests cover routing and closures, the IMD and river thresholds, unit and camp bookkeeping, the
validator (a scripted model that proposes unknown units, an over-full camp and a downgraded alert
level), concurrent incidents not sharing units, and the HTTP and WebSocket API.

## Project layout

```
backend/app/
  data/karnataka.py     districts, roads, gauges, units, camps
  engine/risk.py        IMD rainfall bands, river marks, evacuee and unit rules
  engine/routing.py     road graph and Dijkstra with closures
  engine/world.py       unit availability, camp occupancy, closures over time
  engine/feed.py        simulated gauge readings
  llm/providers.py      Gemini, Ollama and the fallback chain
  agents/pipeline.py    LangGraph pipeline and plan validation
  agents/prompts.py     agent prompts and JSON schemas
  operations.py         incident processing, live updates, background loops
  store.py              SQLite incident log
  main.py               FastAPI routes and WebSocket
frontend/src/
  App.jsx               layout and top-level state
  useLive.js            WebSocket client and state reducer
  components/           map, incident queue, incident detail, resources, report form
```

## Limitations

- Gauge readings are simulated. Thresholds are illustrative values in the style of CWC warning and
  danger levels, not official station data.
- The road graph links district headquarters only, so routes and ETAs are coarse.
- Evacuee estimates scale with alert level and district population; they are not based on
  inundation mapping.
- The free Render instance sleeps when idle and keeps the incident log only until it restarts.
- The hosted instance cannot reach a local Ollama server, so it uses Gemini or the rule engine.

---

Sai Pavan
