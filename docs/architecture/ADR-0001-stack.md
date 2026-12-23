# ADR-0001 — Technology stack

**Status:** Accepted (founder-approved 2026-12-23)
**Deciders:** Founder (final), CTO (proposal)

## Context

We need a stack for an agentic data-intelligence platform: LLM orchestration, tool calling, statistical analysis, geospatial visualization, and a web UI. The founder has strong Java/Spring/Angular/PostgreSQL experience, but the mission requires choosing objectively, not by familiarity.

## Decision

| Layer | Choice | Rationale |
|---|---|---|
| Backend / AI | **Python 3.12+ managed with `uv`, FastAPI** | Unmatched ecosystem for LLM SDKs, RAG, dataframes (pandas), statistics (statsmodels/scipy), and async APIs. No mature Java equivalent for agentic AI tooling. FastAPI gives typed, async, testable endpoints. |
| Frontend | **Angular 21 + TypeScript** | Founder's Angular experience is transferable; mature framework for dashboards. Charts via a maintained lib; maps via Leaflet (OpenStreetMap, no key needed). |
| Database | **PostgreSQL 16 + PostGIS** (Docker) | Relational integrity for sessions/executions/history; PostGIS for geospatial joins (municipal boundaries). Elasticsearch deferred until a real need arises (avoid unnecessary complexity). |
| LLM | **OpenRouter** | Founder-approved; single integration, access to many models, easy cost/latency comparison and fallback. |
| Orchestration | **Docker Compose** (app + Postgres) | Simple, reproducible local environment. |
| Agent architecture | **Orchestrator + specialized tools/modules** (data, analytics, validation, presentation as tools, not separate autonomous agents) | Lower cost, lower coupling, better traceability and testability. The 5-agent hypothesis will be validated by @ml-data/@pathfinder before freezing. |

## Consequences

- **Positive:** fast iteration on AI/data features; clear separation of concerns; testable; reproducible local env.
- **Negative / risks:** Python packaging discipline required (uv); founder less familiar with Python than Java (mitigated by clear structure + docs); OpenRouter dependency and per-token cost (mitigated by budgets + cache).
- **Neutral:** Angular is fine but the chart/map library choices must be validated in a PoC.

## Alternatives considered

- **Java 21 + Spring Boot + Angular:** rejected for the AI/data layer — weaker agentic-AI ecosystem; would force awkward integrations. Frontend (Angular) is still reused.
- **Node/TypeScript full-stack:** viable for the API but weaker for statistics/RAG tooling than Python.
- **5 independent agents:** rejected for MVP — over-complex, higher cost, harder to test; revisit only if evidence demands it.