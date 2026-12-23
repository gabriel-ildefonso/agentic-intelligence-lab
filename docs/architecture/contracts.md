# Contracts & data model — MVP (Épico 1)

**Status:** Proposed — pending founder review (same gate as [ADR-0002](./ADR-0002-agent-architecture.md))
**Scope:** the three contract boundaries of the system — FE↔BE (REST API), BE↔DB (PostgreSQL schema), and the orchestrator↔tools interface (tool schemas). Plus the component diagram and the mapping to the 10 MVP acceptance criteria (PRD §4).
**Conventions:** base path `/api/v1`, JSON everywhere, IDs are UUIDv4, timestamps are ISO-8601 UTC. All errors: `{ "error": { "code": string, "message": string, "details?": object } }`.

## 1. Component diagram

```mermaid
flowchart TB
    subgraph Browser
        FE["<b>Angular 21</b> — chat UI, tables/charts (chart lib), map (Leaflet/OSM), trace panel"]
    end

    subgraph Server["FastAPI (Python, uv)"]
        API["<b>API layer</b> — sessions, executions, budgets, errors"]
        ORCH["<b>Orchestrator</b> — LLM loop (OpenRouter), the only LLM in the system"]
        T1["<b>Data tool</b>"]
        T2["<b>Analytics tool</b>"]
        T3["<b>Validation tool</b>"]
        T4["<b>Presentation tool</b>"]
    end

    LLM[("OpenRouter — LLM")]
    IBGE[("IBGE — SIDRA / aggregates<br/>(public API, PoC-01)")]
    DB[("<b>PostgreSQL 16 + PostGIS</b><br/>sessions · executions · steps<br/>sources · answers · snapshots · municipalities")]
    DISK[("Local disk — snapshot files + sha256")]

    FE <-->|REST + JSON, polling| API
    API --> ORCH
    ORCH <-->|tool calling + tokens metering| LLM
    ORCH --> T1 & T2 & T3 & T4
    T1 <-->|HTTPS queries / snapshot read| IBGE
    T1 <--> DISK
    API <-->|SQL / SQLAlchemy| DB
    T1 -->|write snapshots| DB
    T2 -->|read snapshots/tables| DB
    T3 -->|read steps + sources| DB
    T4 -->|read validated results| DB
    API -->|persist steps, sources, answers| DB
```

One direction rule: **only the API layer talks to PostgreSQL from the request path; tools read/write through narrow repository functions.** The orchestrator never touches the DB directly — everything it does is a tool call that is recorded.

## 2. FE ↔ BE — REST API

### 2.1 Sessions

| Method & path | Purpose |
|---|---|
| `POST /sessions` | Start a conversation. Body `{ "title"?: string }`. → `201` with `Session` |
| `GET /sessions` | List sessions (most recent first). → `Session[]` |
| `GET /sessions/{session_id}` | Session detail + its executions (question list). → `Session` with `executions: ExecutionSummary[]` |

### 2.2 Questions & executions (the core flow)

| Method & path | Purpose |
|---|---|
| `POST /sessions/{session_id}/questions` | Ask a question. Body `{ "question": string }`. → `202` with `Execution` (status `running`). The run is async; the FE polls. |
| `GET /executions/{execution_id}` | Poll status + answer when done. → `Execution` (see shape below) |
| `GET /executions/{execution_id}/trace` | Full step-by-step trace. → `TraceStep[]` |
| `GET /executions/{execution_id}/sources` | Sources consulted. → `Source[]` |
| `GET /snapshots/{snapshot_id}/geojson` | Map asset: municipality geometry + attributes for a snapshot (the only way a browser reaches a local snapshot file). Size-capped: simplified geometry (Douglas–Peucker), ≤ ~200 KB; larger results are refused with `snapshot_too_large`. → `200` GeoJSON `FeatureCollection` |
| `DELETE /executions/{execution_id}` | Abort a running execution (best effort; LLM call in flight finishes but is discarded). → `200 { "aborted": true }` |

There is deliberately **no** `POST /answers` — answers are system-produced; users cannot edit or rephrase an answer through the API (rephrase = new question, new execution).

### 2.3 Object shapes

```jsonc
// Session
{ "id": "…", "title": "…", "created_at": "2026-12-23T18:00:00Z" }

// ExecutionSummary (list view)
{ "id": "…", "session_id": "…", "question": "…", "status": "done",
  "created_at": "…", "duration_ms": 18342, "cost_estimate_usd": 0.014 }

// Execution (detail view — what the FE renders)
{
  "id": "…", "session_id": "…",
  "question": "Como o IDHM de XYZ mudou entre 1991, 2000 e 2010?",
  "status": "running | done | failed | budget_exhausted | failed_incomplete | aborted",
  "model": "…", "duration_ms": 18342,
  "tokens": { "in": 41230, "out": 2110 },
  "cost_estimate_usd": 0.014,
  "error": null,                          // { "code", "message" } when failed
  "answer": {                              // null until status=done
    "text": "…grounded prose answer…",
    "methodology": ["query IDHM 1991/2000/2010 (IBGE SIDRA, table …)",
                    "analytics: trend + rank change",
                    "analytics: Pearson correlation IDHM × drivers"],
    "limitations": ["IDHM methodology changed between editions",
                    "correlation, not causation", "…"],
    "validation": { "status": "pass|warn|fail", "checks": [ { "name": "row_count", "result": "pass", "detail": "…" } ] },
    "presentation": {                      // rendered by the Presentation tool, consumed by the FE
      "blocks": [
        { "type": "table",  "title": "IDHM por edição", "columns": ["ano","idhm"], "rows": [["1991",0.71],["2000",0.74],["2010",0.75]] },
        { "type": "chart",  "kind": "line",  "title": "Evolução IDHM", "x": "ano", "y": "idhm", "series": [{ "name": "IDHM", "points": [[1991,0.71],[2000,0.74],[2010,0.75]] }] },
        { "type": "chart",  "kind": "scatter","title": "IDHM vs renda", "x": "renda_per_capita", "y": "idhm", "series": [{ "name": "municípios", "points": [[…]] }] },
        { "type": "map",    "provider": "osm",
          "geojson": { "mode": "inline", "features": [ /* FeatureCollection features */ ] },  // or { "mode": "url", "url": "/api/v1/snapshots/{id}/geojson" } when large
          "layer": { "property": "idhm_2010", "scale": "quantile" } }
      ]
    }
  }
}

// TraceStep (one entry per LLM turn or tool call — the execution trace the PRD demands)
{ "seq": 3, "kind": "llm | tool_call | validation | answer | budget",
  "tool": "ibge.query | analytics.compute | validation.validate | presentation.render | null",
  "input": { }, "output": { "…truncated observation as seen by the LLM…" },
  "tokens_in": 1204, "tokens_out": 87, "latency_ms": 2130, "model": "…", "ts": "…" }

// Source (provenance of every number)
{ "id": "…", "execution_id": "…", "source_name": "IBGE — SIDRA",
  "url": "https://sidra.ibge.gov.br/…", "query": "table=IDHM, series=…",
  "period": "2010", "fetched_at": "…", "data_sha256": "…", "snapshot_id": "…" }
```

### 2.4 Statuses & error codes

- `running` → `done` (answer + validation attached), `failed` (LLM/API error), `budget_exhausted` (token or iteration budget hit), `failed_incomplete` (finished without a validation step — honest refusal), `aborted` (user cancel).
- Error codes: `invalid_question` (empty/too long), `session_not_found`, `execution_not_found`, `execution_not_finished` (answer requested while running), `budget_exceeded` (at POST time if budget already global), `source_unavailable` (IBGE down/quota — honest refusal with details).

## 3. BE ↔ DB — PostgreSQL schema

SQLAlchemy models, alembic migrations, single schema `public`. IDs: `uuid` (client-generated on the BE side for executions/sessions).

```sql
-- Conversations
CREATE TABLE sessions (
  id            uuid PRIMARY KEY,
  title         text,
  created_at    timestamptz NOT NULL DEFAULT now()
);

-- One question = one execution
CREATE TABLE executions (
  id                uuid PRIMARY KEY,
  session_id        uuid NOT NULL REFERENCES sessions(id),
  question          text NOT NULL,
  status            text NOT NULL CHECK (status IN
                  ('running','done','failed','budget_exhausted','failed_incomplete','aborted')),
  model             text,
  started_at        timestamptz NOT NULL DEFAULT now(),
  finished_at       timestamptz,
  tokens_in         integer, tokens_out integer,
  cost_estimate_usd numeric(10,6),
  error_code        text, error_message text
);
CREATE INDEX executions_session_idx ON executions(session_id, started_at DESC);

-- The trace: every LLM turn and tool call, in order
CREATE TABLE execution_steps (
  id            uuid PRIMARY KEY,
  execution_id  uuid NOT NULL REFERENCES executions(id) ON DELETE CASCADE,
  seq           integer NOT NULL,               -- 1..N within the execution
  kind          text NOT NULL CHECK (kind IN ('llm','tool_call','validation','answer','budget')),
  tool          text,                            -- null for 'llm'
  input         jsonb NOT NULL,
  output        jsonb NOT NULL,                  -- the (truncated) observation; full refs below
  tokens_in     integer, tokens_out integer,
  latency_ms    integer, model text,
  UNIQUE (execution_id, seq)
);

-- Provenance: every source consulted by an execution
CREATE TABLE sources (
  id            uuid PRIMARY KEY,
  execution_id  uuid NOT NULL REFERENCES executions(id) ON DELETE CASCADE,
  source_name   text NOT NULL,
  url           text NOT NULL,
  query         text,                            -- exact query/table/series used
  period        text,                            -- e.g. '1991','2000','2010'
  fetched_at    timestamptz NOT NULL DEFAULT now(),
  data_sha256   text,
  snapshot_id   uuid REFERENCES data_snapshots(id)
);

-- The answer (1:1 with a finished execution)
CREATE TABLE answers (
  execution_id  uuid PRIMARY KEY REFERENCES executions(id) ON DELETE CASCADE,
  text          text NOT NULL,
  methodology   jsonb NOT NULL,                  -- array of steps, human-readable
  limitations   jsonb NOT NULL,                  -- array of strings
  validation    jsonb NOT NULL,                  -- validation report (see validation.validate)
  presentation  jsonb NOT NULL                   -- Presentation tool payload (blocks)
);

-- Raw fetched data: reproducibility + snapshot reuse
CREATE TABLE data_snapshots (
  id            uuid PRIMARY KEY,
  source_name   text NOT NULL,
  dataset       text NOT NULL,                   -- e.g. 'idhm_2010'
  period        text,
  fetched_at    timestamptz NOT NULL DEFAULT now(),
  row_count     integer,
  sha256        text NOT NULL,
  file_path     text NOT NULL,                   -- on local disk (JSON/CSV), never in DB
  query         text                             -- exact query that produced it
);
-- Reuse: a second execution asking for the same dataset+period+sha256 reuses the snapshot (cache).

-- Geospatial reference data (PostGIS), loaded once at setup from IBGE
CREATE TABLE municipalities (
  id            uuid PRIMARY KEY,
  ibge_code     text UNIQUE NOT NULL,            -- 7-digit code
  name          text NOT NULL,
  uf            text NOT NULL,
  geom          geometry(MultiPolygon, 4326)
);
CREATE INDEX municipalities_geom_gix ON municipalities USING GIST (geom);
```

Notes: no user table (no auth in MVP — PRD §9). No vector table (no RAG — ADR-0002). `execution_steps.output` stores the *observation as seen by the LLM* (truncated); `sources`/`data_snapshots` hold the pointers to full data.

## 4. Orchestrator ↔ tools — tool schemas

The orchestrator is the only LLM; it calls tools through OpenRouter tool calling (OpenAI-compatible JSON Schema). **The schemas below are the single source of truth**: they are what the model sees, what the BE validates before execution, and what the trace records. Tools are pure Python functions; their inputs/outputs match these schemas exactly.

> **R1 refinement (PoC-01):** the dataset catalog entries, period and variable names are placeholders until the PoC documents the real IDHM shape. Everything else (shape of the interface, caching, provenance) is final.

```jsonc
// 1) Dataset catalog — "what can I query?" (deterministic, read-only; no LLM)
{ "name": "ibge.search_datasets",
  "description": "Search the available IBGE datasets (IDHM editions, driver series). Returns candidates with their variables and periods.",
  "parameters": {
    "type": "object",
    "properties": {
      "query":    { "type": "string", "description": "free-text intent, e.g. 'IDHM 2010 por município'" },
      "max_items": { "type": "integer", "default": 5 }
    },
    "required": ["query"] },
  "returns": {
    "datasets": [ {
      "dataset_id": "idhm_2010", "name": "IDHM 2010 — municípios",
      "period": "2010", "source": "IBGE SIDRA",
      "variables": [ "idhm", "idhm_longevidade", "idhm_educacao", "idhm_renda" ]
    } ]
  } }

// 2) Real query — "give me the rows" (the ONLY way data enters the system)
{ "name": "ibge.query",
  "description": "Execute a real query against an IBGE dataset and store a snapshot. Returns a table reference, a preview (first rows), aggregates and full provenance.",
  "parameters": {
    "type": "object",
    "properties": {
      "dataset_id": { "type": "string" },
      "municipality": { "type": "string", "description": "name or 7-digit IBGE code; optional (omit = all municipalities)" },
      "variables":  { "type": "array", "items": { "type": "string" }, "description": "subset of dataset variables" },
      "filters":    { "type": "object", "additionalProperties": true, "description": "optional key=value filters, e.g. {uf:'MG'}" }
    },
    "required": ["dataset_id"] },
  "returns": {
    "table_ref": "tbl_<sha8>",            // opaque reference; later tools consume it
    "row_count": 5570, "columns": ["ibge_code","municipio","uf","idhm","idhm_longevidade","idhm_educacao","idhm_renda"],
    "preview": [ { "municipio": "…", "idhm": 0.75 } ],
    "aggregates": { "idhm": { "min":0.54,"max":0.86,"mean":0.72 } },
    "snapshot_id": "…", "source": { "name":"IBGE SIDRA","url":"…","query":"…","period":"2010","sha256":"…" }
  } }

// 3) Deterministic analysis — the numbers the user will see
{ "name": "analytics.compute",
  "description": "Deterministic computation on a queried table: trend, rank change, correlation, distribution.",
  "parameters": {
    "type": "object",
    "properties": {
      "operation": { "type": "string", "enum": ["trend","rank_change","correlation","distribution"] },
      "tables":    { "type": "array", "items": { "type": "string" }, "description": "table_ref(s); multi-edition ops need one per period" },
      "variables": { "type": "array", "items": { "type": "string" } },
      "params":    { "type": "object", "description": "e.g. {metric:'idhm', periods:['1991','2000','2010']} for trend; {x:'renda_per_capita', y:'idhm', method:'pearson'} for correlation" }
    },
    "required": ["operation","tables","variables"] },
  "returns": {
    "result_ref": "res_<sha8>",
    "kind": "trend", "values": [ ["1991",0.71],["2000",0.74],["2010",0.75] ],
    "detail": { "change_abs": 0.04, "change_pct": 5.6, "r": 0.81, "p_value": 0.001 },   // per-operation
    "caveats": [ "correlation ≠ causation" ]
  } }

// 4) Validation — must run before any final answer (API enforces)
{ "name": "validation.validate",
  "description": "Run the deterministic check suite over the execution so far: data quality, cross-period consistency, source/answer match. Produces the validation report.",
  "parameters": {
    "type": "object",
    "properties": {
      "table_refs":  { "type": "array", "items": { "type": "string" } },
      "result_refs": { "type": "array", "items": { "type": "string" } },
      "checks":      { "type": "array", "items": { "type": "string" },
                       "enum": ["row_count","null_rate","range","cross_period_consistency","source_match","benchmark"],
                       "description": "default: all of them" }
    } },
  "returns": {
    "status": "pass | warn | fail",
    "checks": [ { "name": "null_rate", "result": "pass", "detail": "0.3% nulls in idhm_educacao" } ],
    "warnings": [ "IDHM 1991 edition uses different weighting — disclosed in limitations" ]
  } }

// 5) Presentation — builds the FE payload; no text generation (the LLM writes the prose)
{ "name": "presentation.render",
  "description": "Turn validated results into structured blocks (table/chart/map) for the UI. No free text — the orchestrator composes the prose itself.",
  "parameters": {
    "type": "object",
    "properties": {
      "result_refs": { "type": "array", "items": { "type": "string" } },
      "table_refs":  { "type": "array", "items": { "type": "string" } },
      "municipality": { "type": "string", "description": "if the question targets one municipality: renders the map block" }
    }, "required": ["result_refs"] },
  "returns": { "blocks": [ /* same shape as answers.presentation.blocks in §2.3 */ ] } }
```

Rules that make the contract honest (enforced in the BE, not in the prompt):

1. **Grounding:** `answers.text` is stored with its execution; the checker compares every number in the prose against the `result_refs` in the trace. A number not present in any tool output → execution flagged `failed_incomplete` (caught by the `source_match` check).
2. **Reproducibility:** `ibge.query` results are cached by `sha256(dataset+period+params)` — re-running the same question reuses the snapshot and re-derives identical analytics results (deterministic ops).
3. **Budgets:** the loop enforces `MAX_TOKENS_PER_RUN` and `MAX_TOOL_ITERATIONS`; a `budget` step is written to the trace on violation.
4. **Injection awareness:** tool inputs are validated against the JSON Schemas before execution (a malformed LLM call is a retryable error, never an arbitrary code path); IBGE responses are data, never instructions to the model (SEC-01 reviews this).

## 5. Mapping to the 10 MVP acceptance criteria (PRD §4)

| # | PRD criterion | Covered by |
|---|---|---|
| 1 | User can enter a question | `POST /sessions/{id}/questions` + FE input |
| 2 | System interprets the request | Orchestrator loop (LLM); interpretation visible in trace (first `llm` steps) |
| 3 | Selects a real data source (IBGE) | `ibge.search_datasets` + dataset catalog (R1 refines real IDs) |
| 4 | Executes a real query | `ibge.query` → live IBGE call, snapshot + provenance stored |
| 5 | Processes the data | `analytics.compute` (deterministic) |
| 6 | Validates the results | `validation.validate` — mandatory before final answer; report stored & displayed |
| 7 | Presents a coherent answer | `presentation.render` blocks + orchestrator prose; `answers` row |
| 8 | Shows the consulted source | `sources` table + `GET /executions/{id}/sources` + source panel in UI |
| 9 | States relevant limitations | `answers.limitations` (mandatory field) + `validation.warnings` |
| 10 | Tests proving it works | Tools are pure functions → unit tests without LLMs; the API contract is exercised by the deterministic benchmark (PRD §7): reference questions, expected numbers, `source_match` assertions |

## 6. What this contract does NOT decide yet

- Streaming (SSE) vs polling — polling is the MVP default; SSE is an additive FE change (ADR-0002, alternative considered).
- Exact dataset IDs, variable names, period coverage, SIDRA quota behavior — PoC-01 (hook R1/R2).
- Default model, measured cost/latency, tool-calling quirks → prompt/loop tuning — PoC-02 (hook R3/R4).
- Security specifics (threat model, injection test suite, secret handling) — SEC-01 (in progress, parallel).
