# Agentic Intelligence Lab

> A data-intelligence platform where users ask questions in natural language and receive answers grounded in public data sources — with evidence, methodology, and stated limitations.

**Status:** 🚧 Under development (Épico 0 — foundation).

## What it does

Given a question like *"How did municipal human development (IDHM) evolve between 1991, 2000 and 2010, and what drove the changes?"*, the system:

1. Interprets the intent and identifies the required variables.
2. Determines the appropriate public data source (IBGE).
3. Queries the real data.
4. Validates consistency and quality.
5. Runs calculations and statistical analysis.
6. Identifies relevant relationships **without confusing correlation with causation**.
7. Produces tables, charts, and maps.
8. Presents a grounded answer with sources, methodology, and limitations.

## Tech stack

| Layer | Technology |
|---|---|
| Backend / AI orchestration | Python 3.12+ (uv) · FastAPI |
| Frontend | Angular 21 · TypeScript |
| Database | PostgreSQL 16 + PostGIS (Docker) |
| LLM | OpenRouter (multi-model access) |
| Infra | Docker Compose |

## Repository layout

```
agentic-intelligence-lab/
├── docs/
│   ├── PRD.md                    # Product requirements
│   ├── architecture/             # ADRs and architecture docs
│   └── ai-fluency-evidence/      # The 4 Ds evidence (Delegation, Description, Discernment, Diligence)
├── backend/                      # FastAPI app + agent orchestration (Épico 1)
├── frontend/                     # Angular app (Épico 1)
└── .env.example                  # Environment template (no secrets)
```

## Documentation

- [PRD](docs/PRD.md)
- [Architecture Decision Records](docs/architecture/)
  - [ADR-0001 — Technology stack](docs/architecture/ADR-0001-stack.md)
  - [ADR-0002 — Agent architecture (orchestrator + tools)](docs/architecture/ADR-0002-agent-architecture.md)
  - [Contracts & data model (MVP)](docs/architecture/contracts.md)
- [AI Fluency Evidence](docs/ai-fluency-evidence/)

## License

MIT (placeholder — to be confirmed by the founder).