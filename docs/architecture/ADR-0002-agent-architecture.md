# ADR-0002 — Agent architecture: orchestrator + specialized tools

**Status:** Proposed — pending founder review (gate before Épico 1 implementation)
**Deciders:** Founder (final), CTO (proposal)
**Related:** [ADR-0001 — stack](./ADR-0001-stack.md) · [Contracts & data model](./contracts.md)
**MVP use case:** IDHM municipal evolution (1991 / 2000 / 2010) + drivers (income, education, longevity), IBGE public data.

## Context

ADR-0001 approved the stack (FastAPI + Angular + PostgreSQL/PostGIS + OpenRouter) and the *hypothesis* of an Orchestrator + specialized tools. This ADR consolidates the agent architecture for the MVP: who does what, how a question flows through the system, why tools instead of independent agents, and what we persist (context/memory) vs. what we discard.

Two inputs are still in flight and will refine (not re-decide) this architecture:

- **PoC-01 (running):** real shape/availability of IBGE IDHM data (1991/2000/2010) → refines the *Data tool* interface (dataset catalog, periods, variables).
- **PoC-02 (running):** real OpenRouter capabilities (tool calling reliability, model behavior, cost) → refines the *orchestrator loop parameters* (iteration budget, model choice, prompt structure).

## Decision

**One LLM-driven orchestrator loop + deterministic Python tools. No independent agents.**

A single agent loop (the "orchestrator") is an LLM call cycle with access to a fixed set of tool schemas, exposed to the model via OpenRouter function/tool calling. The four capabilities — Data, Analytics, Validation, Presentation — are **tools**: deterministic, unit-testable Python modules that take structured input, do the work, and return structured output. None of them calls an LLM internally.

### Responsibilities

| Component | Responsibility | LLM? |
|---|---|---|
| **FastAPI** | Session/execution lifecycle, budgets, persistence, trace, sources; enforces limits; no reasoning logic | No |
| **Orchestrator** | Interprets the question, plans the tool sequence, calls tools, validates the result, writes the final answer with methodology + limitations + honest refusal | Yes (the only LLM) |
| **Data tool** | Dataset catalog, real IBGE queries (SIDRA/aggregates), snapshot fetch & store, provenance (URL, query, period, hash) | No |
| **Analytics tool** | Deterministic computations: trends across periods, ranks, changes, correlations, distributions | No |
| **Validation tool** | Deterministic checks: row counts, nulls/ranges, cross-period consistency, source match, benchmark assertions; produces a pass/warn/fail report | No |
| **Presentation tool** | Builds the structured answer payload (tables, chart specs, map specs) consumed by the Angular UI | No |
| **PostgreSQL/PostGIS** | Sessions, executions, steps, sources, answers, snapshots, municipalities geometry | No |

Key rule: **the LLM decides; the tools compute; the database records.** Any number the user sees must come from a tool observation in the trace — never from the model's memory. This is the grounding guarantee of the product (PRD §5).

### Execution flow (one question → one execution)

```mermaid
sequenceDiagram
    participant FE as Angular
    participant API as FastAPI
    participant ORCH as Orchestrator — LLM loop
    participant LLM as OpenRouter
    participant T as Tools — Data / Analytics / Validation / Presentation
    participant DB as PostgreSQL

    FE->>API: POST /sessions/{id}/questions {question}
    API->>DB: executions(status=running)
    API->>ORCH: start(question, budgets, catalog)
    loop until final answer or budget exhausted
        ORCH->>LLM: messages + tool schemas
        LLM-->>ORCH: tool call OR final answer
        alt tool call
            ORCH->>T: execute(tool, args)
            T-->>ORCH: structured observation
            ORCH->>DB: steps(seq, kind, input, output, tokens, latency)
        else final answer
            ORCH->>T: validation.validate(...)  [required, see below]
            ORCH->>T: presentation.render(...)
            ORCH->>DB: answers + sources + execution(status=done)
        end
    end
    FE->>API: GET /executions/{id} (poll)
    API-->>FE: status + trace + answer
```

Loop invariant: **before emitting a final answer, the orchestrator must have called `validation.validate` and `presentation.render` at least once, and the validation report must be attached to the answer payload.** The API layer enforces this: an execution ending without a validation step is marked `failed_incomplete` and the UI shows "insufficient evidence" — an honest refusal, not a silent answer (PRD §4 criterion 4, PRD §8).

### Why tools, not five independent agents

| Criterion | Tools (chosen) | Independent agents |
|---|---|---|
| Coupling | Shared execution context by construction; interfaces are plain Python + JSON Schema | Message protocols between agents; every contract is a new failure surface |
| Traceability | One timeline, one execution record; every step attributable | Reconstructing a cross-agent timeline requires extra correlation plumbing |
| Cost | One LLM context, one loop | ≥5 contexts, N×token overhead for handoffs |
| Cost control | Single budget (tokens + iterations) enforced in one place | Distributed budgets; easier to leak |
| Testability | Tools are pure functions — unit-tested without any LLM | Each agent is an LLM loop; testing requires LLMs in the test path |
| Failure handling | Deterministic tool errors → one retry policy | Cascading agent failures, hard to reproduce |
| MVP fit | Matches a single vertical flow | Only pays off with parallel/competing investigations |

We revisit "independent agents" only if a concrete case appears (e.g., parallel exploration of conflicting sources) — not by default.

## Context & memory — what persists where (explicit decision)

| Scope | What | Where | Lifetime |
|---|---|---|---|
| **Run context** | LLM message history: system prompt, question, tool calls, observations | In-memory during the execution only | Discarded at execution end |
| **Observation budget** | Tool observations are truncated/down-sampled before entering LLM context (tables → first N rows + aggregates + row count; logs → head/tail) | — | Prevents context blow-up; full data lives in DB |
| **Execution record** | Full question, every step (input, output, tokens, latency), model, cost estimate, status, error | PostgreSQL: `executions`, `execution_steps` | Permanent (product feature: traceability) |
| **Sources** | Every source consulted: name, URL, exact query, period, fetch timestamp, data hash | PostgreSQL: `sources` (linked to execution) | Permanent |
| **Answers** | Final text, methodology, limitations, validation report, presentation payload | PostgreSQL: `answers` | Permanent |
| **Data snapshots** | Raw fetched IBGE rows (JSON/CSV) + geometry | Local disk (path + sha256 in PostgreSQL: `data_snapshots`); municipalities geometry in PostGIS | Permanent (reproducibility: re-runs reuse the same snapshot) |
| **Sessions** | Grouping of user conversations; UI state (question list) | PostgreSQL: `sessions` | Permanent |
| **Tool cache** | Deterministic tool results keyed by `sha256(tool + canonical args)` | In-memory + `data_snapshots` for data fetches | Within run + snapshot reuse |
| **Not persisted** | Nothing else — no vector store, no embeddings, no RAG in MVP (the data is *queried*, not retrieved-by-similarity) | — | — |

Rationale: the PRD asks for reproducibility, observability and cost control — all three are served by "persist the execution, not the model". A vector DB is explicitly out of scope until a retrieval use case is demonstrated (Elasticsearch/PGvector deferred per ADR-0001).

## Cost & budget strategy

- Two hard budgets per execution (from `.env`): `MAX_TOKENS_PER_RUN`, `MAX_TOOL_ITERATIONS` (e.g. 60k tokens, 12 iterations). Exceeding either → execution ends as `budget_exhausted` with an honest message; no partial answer is presented as final.
- Every LLM call and tool call is metered: tokens in/out, latency, model → stored per step; `executions` aggregates totals + cost estimate (from OpenRouter price table of the chosen model).
- Model strategy (refined by PoC-02): single model for the whole loop in MVP; the catalog of candidate models + fallback (`LLM_MODEL`, `LLM_FALLBACK_MODEL`) is configured, not hard-coded.
- Determinism cache: same question + same snapshot → same tool results; only the LLM turns are paid again.

## LLM client & key management (founder-approved 2026-12-23)

- **Provider-agnostic client.** The orchestrator talks to the LLM only through a thin in-repo interface (`LLMClient`: `chat(messages, tools, budgets) → response + usage`). The initial implementation is `OpenRouterClient` (OpenAI-compatible chat completions). Provider and model are configuration (`.env`: `LLM_PROVIDER`, `LLM_MODEL`, `LLM_FALLBACK_MODEL`), not code — swapping model or provider is a config change, never a refactor. OpenRouter is the initial provider; OpenAI and others enter as *model options*, not as couplings.
- **Key model: BYOK.** Each user supplies their **own** OpenRouter key via the local `.env` (gitignored; never committed; never logged — every persisted payload is redacted before storage, and a key is never a value passed to tools). Cost control stays with the user; the product only measures and displays it.
- **Scale hook (out of MVP):** if the lab becomes a hosted multi-user service, the key moves **server-side** (org key) with rate limiting, per-user budgets, and billing — a founder decision at that scope change, not an architectural one.
- **Cost observability:** every LLM call records tokens in/out, latency, and a cost estimate (from OpenRouter's public model catalog pricing) per step and per execution — the non-functional requirement of PRD §5, surfaced in the trace and in the execution detail.

## Refinement hooks (dependent on in-flight PoCs)

| Hook | Triggered by | Expected change | ADR decision at risk? |
|---|---|---|---|
| R1 | PoC-01: IDHM periods/variables real shape | `data` tool schemas: catalog entries, period/variable enums, snapshot layout | Interface detail only |
| R2 | PoC-01: SIDRA quota/availability | Data tool may need a snapshot-first mode (pre-fetched dataset instead of live API) | Operational, not architectural |
| R3 | PoC-02: tool-calling reliability per model | Iteration budget, prompt structure, whether to use structured output mode | Parameter only |
| R4 | PoC-02: measured cost/latency | Default model + fallback in `.env`; budget values | Parameter only |

> **PoC-02 alignment (in flight):** the PoC-02 prototype (`poc/openrouter/`) already exercises exactly this interface shape — OpenAI-compatible tool schemas, structured retryable tool errors, per-call token/cost metering, and key redaction of persisted payloads. Its evidence refines loop parameters only; the contract shape in `contracts.md` §4 is what it validates.

None of the hooks can change the core decision (single orchestrator + tools); if evidence demands it, that is a new ADR (ADR-0003), not a silent edit.

## Alternatives considered

- **5 independent agents (one per capability):** rejected — see table above; highest cost, worst traceability.
- **Framework-based multi-agent (e.g., LangGraph/CrewAI):** deferred — a ~150-line loop is fully testable in-repo; a framework adds an external dependency before we know our requirements. Revisit if orchestration grows (parallel branches, human-in-the-loop steps).
- **Streaming (SSE) to the UI from day 1:** deferred to a refinement — MVP uses REST + polling, which is simpler and already shows the trace; SSE is an additive change that touches only the FE contract.

## Consequences

- **Positive:** one timeline = full traceability out of the box; tools unit-testable without LLMs; single budget point; grounding rule is enforceable in code (API rejects unvalidated finals).
- **Negative/risks:** the orchestrator prompt is now critical-path — it must be pinned, versioned, and covered by the deterministic benchmark (PRD §7) from day 1. Tool-calling quirks of the chosen model must be absorbed by the loop (retries, argument validation) — this is the first place PoC-02 evidence bites.
- **Neutral:** single model per run means no cheap/expensive model mixing in MVP; acceptable at MVP volume.
