# PoC-02 — OpenRouter: relatório (LLM + tool calling + custo)

> ## ⚠️ STATUS: PARCIAL — BLOQUEADO aguardando `OPENROUTER_API_KEY`
>
> **Nenhuma chamada de chat completion foi executada** (a chave ainda não foi
> fornecida pelo fundador; o `.env` do repo tem a variável vazia). Portanto:
> **não existe ainda número real de latência/tokens/custo de chamada — e nada
> foi simulado ou inventado.** Este relatório registra (1) o que já foi
> validado de forma real sem chave, (2) dados de catálogo ao vivo (endpoint
> público, sem chave) e (3) exatamente o que falta e como será preenchido.

Data da validação parcial: 2026-12-23 · Protótipo: `poc/openrouter/` (não-produção)

---

## 1. O que foi validado de verdade nesta etapa (sem chave)

| Verificação | Resultado |
|---|---|
| Sintaxe (`py_compile` client/tools/runner) | ✅ OK |
| Tool layer (`consultar_idhm`, dados fictícios) | ✅ lookup ok, erros estruturados (município inexistente, tool desconhecida, args inválidos) |
| Bug corrigido: chave `"port Alegre"` na tabela | ✅ agora normaliza para `"porto alegre"` e o lookup funciona |
| Redação de chave (`sk-or-…` → `«redacted:sk-…»`) em payloads/erros | ✅ testado |
| Gate do runner sem chave | ✅ aborta **antes de qualquer chamada de rede** com exit 2 e mensagem clara |
| Preços ao vivo do catálogo público `/models` | ✅ 489 modelos listados; preços extraídos (seção 2) |
| Matemática de custo (tokens × preço/1M) | ✅ conferida contra preços ao vivo |
| Varredura de segredos em `poc/` e `docs/` | ✅ nenhum material `sk-or-v1-…` em código/logs |

### Bugs reais encontrados pela verificação offline (e corrigidos)
1. **Custos nunca usavam os preços reais**: `run_poc.py buscava os preços ao
   vivo mas nunca os injetava no cliente — toda estimativa caía no default
   conservador. Corrigido (`client.prices = prices`).
2. **Unidade de preço inconsistentes**: catálogo publica preço por *token*; o
   cliente esperava por *1M* (erro de ~10⁶×). Normalizado em
   `fetch_model_pricing` (×1e6), com skip de preços de router (`-1`, não
   custeáveis).
3. Chave `"port Alegre"` na tabela fictícia nunca casava com a normalização.

## 2. Preços ao vivo do catálogo OpenRouter (2026-12-23, endpoint público, sem chave)

| Modelo | input $/1M | output $/1M | contexto | tools |
|---|---|---|---|---|
| `openai/gpt-4o-mini` | 0,15 | 0,60 | 128k | ✅ |
| `deepseek/deepseek-v4.1-flash-1214` | 0,019 | 0,13 | 1M | ✅ |
| `qwen/qwen4-35b-a3b` | 0,02 | 0,15 | 1M | ✅ |

**Achado importante (fallbacks):** os candidatos iniciais
`anthropic/claude-3.5-haiku` e `google/gemini-flash-1.5` **foram aposentados**
— não existem mais no catálogo. IDs de modelo envelhecem rápido; a lista de
testes foi atualizada para os três acima e o runner usa o array nativo `models`
do OpenRouter como fallback. Recomenda-se re-checar o catálogo a cada campanha.

## 3. Tabela de custo/latência das chamadas reais

**PENDENTE — será preenchida automaticamente** pelo runner após a chave:
`python3 poc/openrouter/run_poc.py` gera `evidence/run-<ts>/summary.json`
(fase A: chat simples por modelo; fase B: loop de tool calling com trace
passo a passo) e a tabela markdown de latência/tokens/custo.

## 4. Estimativa preliminar de custo por execução do MVP

*Estimativa aritmética sobre os preços da seção 2 — **não medida**; a medida
real virá da seção 3. Premissas: ~6 chamadas LLM por execução do MVP (1 plano
+ ~4 rodadas de tools + 1 síntese), ~1,5k tokens de input e ~300 de output por
chamada (resultados de tools inflacionam o prompt).*

| Modelo | custo/chamada (aprox.) | custo/execução MVP (aprox.) |
|---|---|---|
| `openai/gpt-4o-mini` | ~$0,0004 | ~$0,0024 |
| `deepseek/deepseek-v4.1-flash-1214` | ~$0,00007 | ~$0,0004 |

Ordens de magnitude: centavos por dia mesmo com milhares de execuções — o
custo de API **não é** o gargalo do MVP; latência e confiabilidade de tool
calling são (a medir na seção 3).

## 5. Modelos testados

- **Via chamadas reais: nenhum (aguardando chave).**
- Validados no catálogo (existência + tools + preço): os três da seção 2.

## 6. Fallbacks

- Runner suporta o array nativo `models` do OpenRouter (fallback encadeado).
- `.env` já reserva `LLM_FALLBACK_MODEL` para o produto.
- Risco real documentado acima: **ids de modelo aposentam** — fallback +
  re-checagem de catálogo são obrigatórios, não opcionais.

## 7. Tratamento de erros (implementado e parcialmente exercitado)

- Retry com backoff exponencial em 429/5xx (respeita `Retry-After`, teto 30s);
  4xx de autenticação é fatal (sem retry inútil).
- Falhas de rede viram `CallResult` com status — a matriz de modelos não quebra.
- Tools devolvem erros **estruturados** (JSON) para o modelo poder corrigir.
- Sem chave: aborta antes da rede (exit 2), nada simulado. *(exercitado ✅)*
- Rede/HTTP 429-5xx, tool-call malformado, loop sem resposta final:
  implementados, **a exercitar com a chave**.

## 8. Recomendação inicial (decisão final: CTO)

1. **Orchestrator:** `openai/gpt-4o-mini` como baseline — tool calling maduro,
   $0,15/$0,60 por 1M, ecossistema amplo.
2. **Alternativa ultra-barata / workers:** `deepseek/deepseek-v4.1-flash-1214`
   (~8× mais barato em input) — validar confiabilidade de tool calling na fase B.
3. Só decidir depois dos números reais da seção 3 (latência + taxa de sucesso
   de tool calling por modelo), não pelo preço.

## 9. O que falta para desbloquear

- `OPENROUTER_API_KEY` real no `.env` do repo (já gitignored) ou no ambiente.
- Depois: `python3 poc/openrouter/run_poc.py` → preencher seções 3–5 com os
  números reais (evidência em `poc/openrouter/evidence/run-<ts>/`).