# PRD — Agentic Intelligence Lab

**Version:** 0.1 (draft, Épicos 0) · **Owner:** Founder (human) · **Author:** CTO (agent)
**Status:** Draft for founder review.

## 1. Problem

Analysts, students, journalists, and curious citizens need to ask data questions in plain language and get answers they can **trust** — grounded in real, public, documented data sources, with visible evidence and honest limitations. Most "AI chat + data" tools either hallucinate numbers, hide their sources, or overstate certainty. This project demonstrates a different bar: a system that can **interpret, query, analyze, validate, and present** with evidence.

## 2. Target audience

- **Primary (for this build):** technical evaluators / hiring managers in tech & AI companies — the repo is a portfolio artifact demonstrating real engineering + AI engineering competence.
- **Secondary:** anyone who wants reproducible, sourced answers to public-data questions.

## 3. Core use cases

1. **Analytical Q&A:** user asks a natural-language question about public data; system returns a grounded answer with tables/charts/maps, sources, methodology, and limitations.
2. **Source transparency:** every answer cites the exact data source(s) consulted and the query/method used.
3. **Execution traceability:** the user can see the steps the agents took (interpretation → source selection → query → analysis → validation → presentation).
4. **Honest refusal:** when evidence is insufficient, the system says so instead of inventing.

## 4. Essential features (MVP — Épico 1)

A single **vertical flow**: *question → interpretation → public-data query → processing → validation → answer with evidence.*

Minimum acceptance:
1. User can enter a question.
2. System interprets the request.
3. Selects a **real** data source (IBGE).
4. Executes a **real** query.
5. Processes the data.
6. Validates the results.
7. Presents a coherent answer.
8. Shows the consulted source.
9. States relevant limitations.
10. Has tests proving it works.

**MVP use case (approved by founder):** evolution of **IDHM (Municipal Human Development Index)** across the 1991, 2000 and 2010 editions, and identification of its drivers (income, education, longevity). Source: IBGE public data.

## 5. Non-functional requirements

- **Groundedness:** no invented sources, statistics, or results.
- **Reproducibility:** calculations are deterministic and re-runnable.
- **Observability:** agent steps, tool calls, latency, and token usage are logged.
- **Cost control:** per-run token/iteration budgets; cache where possible.
- **Security:** only public/synthetic data; no credentials in code; restricted agent tools; prompt-injection awareness; human approval for sensitive/irreversible actions.
- **Responsible AI:** correlation ≠ causation; report uncertainty; refuse when evidence is insufficient.

## 6. Constraints

- Data must be **public and documented** (IBGE and other open government bases). No PMMG internal/operational data. No personal data or real credentials.
- Local development on the founder's machine; repo lives at `/home/ildefonso/Projetos/agentic-intelligence-lab`.
- LLM via **OpenRouter** (founder-approved), key supplied securely via `.env`.

## 7. Acceptance criteria (product level)

- The MVP vertical flow runs end-to-end on the IDHM use case with real IBGE data.
- Every answer includes source + methodology + limitations.
- An AI-evaluation benchmark (reference questions, deterministic checks, mathematical validation) is documented — not "another LLM judges it".
- Security review (threat modeling, prompt injection, secret handling) is performed by @cybersec.
- Documentation + `docs/ai-fluency-evidence/` record only verifiable events.

## 8. Known limitations (to be stated in the product)

- Depends on availability/quotas of public APIs (IBGE SIDRA / aggregates).
- LLM interpretation can err; mitigated by validation agent + deterministic checks + human review.
- IDHM editions have methodological differences across years (must be disclosed).
- Correlational analysis only; causal claims are out of scope and must be flagged.

## 9. Out of scope (for now)

- Multiple concurrent users / auth / multi-tenancy.
- Real-time streaming data.
- Non-IBGE commercial data sources.
- Publishing/deploying to production (founder approval required for any irreversible/public action).