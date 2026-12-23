# PoC-02 — OpenRouter (LLM + tool calling + custo)

> **PROTOTYPE — NOT FOR PRODUCTION.** Código descartável: valida a integração
> com OpenRouter (chat completion, tool calling, latência/tokens/custo) para
> embasar a arquitetura de agentes do MVP (ver `docs/architecture/ADR-0002-agent-architecture.md`).

## O que há aqui

| Arquivo | Papel |
|---|---|
| `client.py` | Cliente mínimo OpenRouter (stdlib, sem dependências): chat + tools, retry c/ backoff em 429/5xx, medição de latência/tokens, custo via tabela de preços, redação de chaves em qualquer payload persistido. |
| `tools.py` | Camada de tools do demo: ferramenta fictícia `consultar_idhm` (tabela FICTÍCIA — placeholder) com schema JSON OpenAI-compatível e dispatcher que devolve erros estruturados. |
| `run_poc.py` | Orquestra a demonstração: (A) chat plain por modelo, (B) loop de tool calling com trace completo, (C) bundle de evidência + tabela de custo/latência. |
| `evidence/` | Outputs reais de cada run (payloads redactados, trace, summary.json). Nunca contém a chave. |

## Como rodar

```bash
# chave: repo .env (OPENROUTER_API_KEY=...) ou ambiente — nunca no código
python3 poc/openrouter/run_poc.py                          # modelos padrão
python3 poc/openrouter/run_poc.py --model deepseek/deepseek-chat
python3 poc/openrouter/run_poc.py --no-tools               # só fase A
python3 poc/openrouter/tools.py                            # smoke test da tool (sem chave)
```

Sem chave o runner aborta **antes de qualquer chamada** (exit 2) dizendo
exatamente o que falta — nada é simulado.

## Modelo de teste

A lista abaixo está hardcoded em `run_poc.py` (PoC descartável, sem config):

- `openai/gpt-4o-mini` — baseline: $0.15/$0.60 por 1M (catálogo 2026-12-23)
- `deepseek/deepseek-v4.1-flash-1214` — barato: $0.02/$0.10 por 1M, 1M ctx
- `qwen/qwen4-35b-a3b` — barato: $0.02/$0.15 por 1M, 1M ctx

> Catálogo validado em 2026-12-23 (endpoint público `/models`, sem chave):
> `anthropic/claude-3.5-haiku` e `google/gemini-flash-1.5` foram **aposentados**
> — ids de modelo envelhecem; por isso o runner usa o array nativo `models` do
> OpenRouter como fallback e a lista é re-checada a cada campanha.

## Regras de segurança

- Chave somente de env/`.env` (gitignored). Padrão `sk-or-...` é redatado
  automaticamente em TODO payload/erro que toca disco ou log (`client.redact`).
- `MAX_TOKENS=1024` por chamada e `MAX_STEPS=8` por loop: o custo do PoC fica
  limitado a centavos por modelo.
- Tool `consultar_idhm` usa dados FICTÍCIOS; no produto é substituída por
  `ibge.query` (PoC-01 / ADR-0002) — o que se valida aqui é a forma do
  contrato (JSON Schema in / JSON out), não os dados.
