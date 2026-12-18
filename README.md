# Weather-Aware Truck Routing

Plan a truck trip, get three route options, and see which one is safest. The weather check uses the forecast for the hour the truck is expected at each point, not the weather right now.

**Live app:** _add hosted URL_ · **Walkthrough:** _add Loom URL_

```
React 19 · TypeScript · MUI · MapLibre GL ── /api ──► Django 5.2 · DRF
                                                       ├─ Valhalla (truck profile) / OSRM   → 3 route options
                                                       ├─ Open-Meteo hourly forecast        → weather at each ETA
                                                       └─ Photon                            → place search
```

The user enters origin, destination, departure time and cargo weight. The app returns:

- **3 route options**, each with distance, drive time, arrival time and HOS rest stops.
- **Weather checkpoints every 10, 25 or 50 miles.** Each one is checked against the forecast for the hour the truck is expected there.
- **A risk level per checkpoint** (Low → No Travel) from the wind, rain and snow thresholds, with the load rules applied. Each checkpoint lists the reasons (for example: *"Wind 38 mph (High) with a 42,000 lb load -> Severe"*).
- **A recommendation with its reason.** Routes are ranked by fewest Severe miles, then High miles, then average risk, then travel time. The app shows which step decided the choice and how the routes compare.
- **A map** with every route coloured by risk, the checkpoint markers, rest stops and a truck marker for each route.
- **A weather heatmap over the corridor** with a 0–48 h slider and play button. It can show Risk, Wind, Rain or Snow. Moving the slider also moves each truck marker to where it would be at that hour.

---

## Run it

**Prerequisites:** Python 3.12 with [uv](https://docs.astral.sh/uv/), and Node 22+. No API keys are needed; every upstream service has a keyless public endpoint.

```bash
# API → http://127.0.0.1:8000
cd backend && uv sync && uv run python manage.py runserver
```

```bash
# Web app → http://localhost:5173 (proxies /api to :8000)
cd frontend && npm ci && npm run dev
```

**Production-like** (one container, Django serves the built SPA, Redis cache):

```bash
docker compose up --build        # → http://localhost:8000
```

**Deploy:** `render.yaml` is a ready-made Render Blueprint (Docker web service, health check on `/api/health`). Any container host works the same way: build the `Dockerfile` and set `DJANGO_SECRET_KEY` and `DJANGO_ALLOWED_HOSTS`. Every setting is listed in [`.env.example`](.env.example).

**Checks:**

```bash
cd backend && uv run pytest && uv run ruff check .
```

```bash
cd frontend && npm test && npm run lint && npm run build
```

CI runs all of these and also builds the Docker image ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)).

---

## How a plan is computed

`POST /api/plan` → [`TripPlanner.plan`](backend/planner/services/planner.py)

| Step | What happens |
|---|---|
| 1. Routes | Valhalla's **truck** costing, given the truck's gross weight (35,000 lb tare + cargo). For trips the public Valhalla instance refuses (over about 1,250 km in a straight line) it falls back to OSRM. When the router returns fewer than 3 alternatives, extra ones are made by routing through a waypoint pushed 15% or 30% of the trip distance to either side of the midpoint. Candidates are dropped if they overlap a kept route by 80% or more, take more than 1.6× the fastest drive time, or double back on themselves. |
| 2. Timeline | Truck speed is capped at 65 mph on every road segment. If **Hours of Service** is on (the default), a 30-min break is added after 8 h of driving and a 10-h rest after 11 h. ETAs are real clock times. |
| 3. Checkpoints | A checkpoint at mile 0, every N miles after that, and at the destination, each with its own ETA. |
| 4. Weather | One batched Open-Meteo request covers all checkpoints on all routes (100 locations per call, run in parallel, cached for 30 min). Points are snapped to a 0.05° (≈5 km) grid so nearby checkpoints and repeat plans share cache entries. |
| 5. Risk | [`assess()`](backend/planner/domain/risk.py) applies the risk table and then the load rules. The overall level is the highest of the factor levels. The factors that set it are returned as `drivers`, along with plain-English reasons. |
| 6. Miles by level | Each checkpoint covers the road from halfway to the previous checkpoint to halfway to the next one. Every mile is counted exactly once, and the checkpoint covers sum to the route length. |
| 7. Recommend | [`recommend()`](backend/planner/domain/recommendation.py) ranks routes lexicographically (see below). |

The heatmap (`POST /api/heatmap`) is a separate request so the routes show up first. It builds a grid of about 360 cells along the corridor (a 30–75 mi buffer around all routes), fetches 49 hourly forecasts per cell, and returns compact quantised arrays: the risk score ×50, wind in mph, and rain and snow ×100, as integers.

### Risk rules

| Level | Wind (mph) | Rain (in/hr) | Snow (in/hr) |
|---|---|---|---|
| Low | < 25 | < 0.10 | < 0.5 |
| Moderate | 25 – 34 | 0.10 – 0.25 | 0.5 – 1.0 |
| High | 35 – 44 | 0.25 – 0.50 | 1.0 – 2.0 |
| Severe | 45 – 54 | 0.50 – 1.00 | 2.0 – 3.0 |
| No Travel | ≥ 55 | > 1.00 | > 3.0 |

Load rules (applied to wind): **≥ 55 mph → No Travel for any load**; **45–54 mph and load > 30,000 lb → No Travel**; **35–44 mph and load > 40,000 lb → Severe**.

The rules are data (`Threshold`, `Scale`, `LoadRule`), not if/else chains, so the code reads like the table above. They are unit-tested at every boundary.

### Recommendation order

1. Fewest **No Travel** miles (added first; see the assumptions below)
2. Fewest **Severe** miles
3. Fewest **High** miles
4. Lowest **average risk** (mile-weighted average of level 0–4)
5. Shortest **travel time** (door to door, including HOS stops)

Values are rounded before comparing (0.1 mi, 0.01 risk, 1 min), so float noise can't decide a tie. The response says which criterion decided (`deciding_criterion`), gives a one-line headline, and adds one comparison per losing route (for example, *"fewer Severe miles: 0.0 mi vs 75.0 mi"*). If every route crosses No Travel weather, `all_routes_blocked` is set and the UI shows a warning instead of a "safest route" message.

---

## Assumptions and interpretations

| Topic | Decision | Why |
|---|---|---|
| Band edges | Lower bound inclusive (25 mph is Moderate). For rain and snow, No Travel is strict (`> 1.00`, `> 3.0`), so exactly 1.00 in/hr is Severe. | Follows the table's `<`, `≥` and `>` signs literally. |
| No Travel in ranking | Ranked before Severe miles. | The spec ranks by Severe miles first. A No Travel mile is worse than a Severe one, so a route with No Travel must never beat a route that only has Severe. |
| Wind | The rules use **sustained** wind; gusts are shown but not scored. | The table gives one wind speed. Scoring gusts would overstate risk compared with the stated thresholds. |
| Rain vs snow | Rain = `rain + showers`; snow = `snowfall` (in/hr). | These are Open-Meteo's hourly precipitation amounts, which match the "in/hr" units in the table. |
| Forecast time | Precipitation comes from the forecast hour whose interval *(T−1h, T]* contains the ETA. Wind is interpolated between the two surrounding hours. | Open-Meteo precipitation is the total over the preceding hour, while wind is an instantaneous value. |
| Truck weight | Gross = 35,000 lb tare + cargo, sent to Valhalla's truck costing. | Typical tractor plus empty trailer weight. The input field is cargo weight, which is what the load rules refer to. |
| Speed | 65 mph cap on every segment. | Car-profile ETAs on interstates would be unrealistically fast for a loaded truck. |
| HOS | Simplified FMCSA rules: 30-min break after 8 h of driving, 10-h rest after 11 h. There is a toggle to turn this off. | Without it, ETAs on multi-day trips would be wrong and the weather would be sampled at the wrong hours. |
| Load limits | Load 0–80,000 lb; departure from 1 h ago up to 7 days ahead. | The forecast horizon and US gross weight limits. |

---

## Performance

- **Slider updates skip React.** The map subscribes to the store directly. On each hour change it cross-fades two pre-computed hourly frames into a small canvas, uploads it as one texture, and moves the truck markers. That takes about 0.1 ms per update (median; 1.7 ms worst) measured in the browser, so dragging and playback stay smooth.
- **The heatmap is a canvas source, not thousands of polygons.** One pixel per grid cell is upsampled and blurred, so the map draws a smooth field at any zoom for the cost of a single raster layer.
- **Payloads are small.** Route lines are simplified (30 m) polyline6 strings. The heatmap is about 400 cells × 49 hours of integers. Responses are gzip-compressed, and the built JS/CSS is pre-compressed with gzip and Brotli: the MapLibre bundle drops from 1.08 MB to 247 KB on the wire. Hashed assets are cached as immutable.
- **Caching:** routes 15 min, weather 30 min (per grid point and hour range), geocoding 24 h. Locally this uses LocMem; set `REDIS_URL` to share the cache across workers (the compose file does).
- **Upstream calls are batched and run in parallel, with retries on 429/5xx.** If an upstream fails, the API returns a clear `502` with `{"error": {"code": "upstream_unavailable", "service": ...}}`. Validation errors come back per field (`400`), and the UI shows them next to the inputs.

---

## API

| Endpoint | Purpose |
|---|---|
| `POST /api/plan` | Routes, checkpoints and the recommendation |
| `POST /api/heatmap` | Corridor forecast grid, 0–48 h |
| `GET /api/geocode?q=` | Place search (North America) |
| `GET /api/health` | Liveness probe |

```jsonc
// POST /api/plan
{
  "origin":      { "lat": 41.88, "lon": -87.63, "label": "Chicago, IL" },
  "destination": { "lat": 39.74, "lon": -104.99, "label": "Denver, CO" },
  "departure_time": "2026-01-15T06:00:00-06:00",   // timezone-aware
  "load_weight_lb": 42000,
  "sample_interval_mi": 25,                         // 10 | 25 | 50
  "apply_hos": true
}
```

The response contains `routes[]` (each with `geometry`, `vertex_miles`, `vertex_offsets_s`, `summary.miles_by_level`, `checkpoints[]` and `stops[]`), plus `recommendation`, `corridor` and `meta`. Every checkpoint includes its `eta`, `weather` (wind, gust, rain, snow, temperature, condition) and `risk` (level, per-factor levels, `load_rule_applied`, `drivers`, `reasons`). The full TypeScript contract is in [`frontend/src/api/types.ts`](frontend/src/api/types.ts).

`POST /api/heatmap` takes `{ corridor, departure_time, load_weight_lb }`. The `corridor` value is the polyline list the plan returns.

---

## Project layout

```
backend/
  planner/domain/      risk.py, recommendation.py, hos.py: pure rules, no I/O
  planner/services/    routing/ (Valhalla, OSRM, alternatives), weather.py, corridor.py,
                       planner.py (pipeline), geometry.py, geocoding.py, http.py
  planner/api/         serializers (validation), presenters (JSON contract), views, errors
  planner/tests/       111 tests: rule boundaries, ranking, HOS, geometry, alternatives,
                       weather parsing (mocked HTTP), corridor grid, API contract
frontend/src/
  api/                 typed client, TanStack Query hooks
  domain/              risk colours, formatting, polyline/truck interpolation, heatmap ramps (+ tests)
  state/store.ts       zustand UI state (selection, hour, layer)
  components/          TripForm, RecommendationCard, RouteCard, RiskBar, CheckpointTable,
                       TimelineControl, map/ (MapView, layers, markers)
```

Each layer has one job. The domain modules hold the business rules as pure functions and know nothing about Django. Services do the I/O. The API layer only validates input and shapes the JSON.

## Limitations and next steps

- The public Valhalla and OSRM demo servers have rate limits and no truck restrictions for OSRM. In production I'd self-host Valhalla with truck attributes (height, hazmat) or use a commercial truck routing API.
- HOS ignores the 14-hour on-duty window and the 70-hour/8-day cycle, and stops are placed by drive time rather than at real truck stops.
- The forecast is deterministic. Showing forecast uncertainty (for example from an ensemble model) would make the risk levels more honest for departures several days out.
