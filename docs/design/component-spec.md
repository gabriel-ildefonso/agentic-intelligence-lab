# Especificação de componentes — UX-01 (handoff Angular)

**Produto:** Agentic Intelligence Lab · MVP (chat analítico, vertical flow)
**Stack:** Angular 21 + TypeScript (ADR-0001) · componentes standalone + signals
**Contrato de dados:** [`docs/architecture/contracts.md`](../architecture/contracts.md) §2 (REST FE↔BE) — esta spec **não inventa campos**; tudo mapeia para `Execution`, `TraceStep`, `Source` e `presentation.blocks`.
**Wireframes:** [`wireframes/00-index.html`](wireframes/00-index.html) · **Tokens:** [`design-system.html`](design-system.html) · **Fluxo:** [`nav-flow.html`](nav-flow.html)

> Convenção de nomenclatura: componentes em PascalCase, arquivos kebab-case (`answer-card.component.ts`).
> Rotas: uma única rota `/` (`ChatPageComponent`). Pós-MVP: `/historico` e `/dashboard` (links desabilitados na topbar, chip "em breve").

---

## 1. Árvore de componentes

```text
ChatPageComponent            (rota /)
├── TopBarComponent          brand + chip MVP + links pós-MVP desabilitados + linha de cobertura de dados
├── main
│   ├── EmptyStateComponent          sem execução na sessão (wireframe 01)
│   ├── QuestionBubbleComponent      pergunta do usuário (qbubble)
│   ├── ExecutionRunningCardComponent  estado loading (wireframe 02)
│   ├── AnswerCardComponent          done (wireframes 03/04)
│   │   ├── ValidationBannerComponent    pass (ok) | warn (âmbar)
│   │   ├── AnswerNarrativeComponent     título (Fraunces) + prosa + meta (duração, tokens, custo, snapshot)
│   │   └── PresentationBlockComponent   discrimina block.type
│   │       ├── ResultTableComponent         (type=table)
│   │       ├── ResultChartComponent         (type=chart · kind=line|scatter) — adapter de lib
│   │       └── ResultMapComponent           (type=map) — Leaflet
│   ├── RefusalCardComponent          failed_incomplete / sem evidência (wireframe 05)
│   └── ErrorCardComponent            failed | budget_exhausted | aborted (wireframe 06)
├── ExecutionTraceRailComponent       (aside, sticky)
│   ├── StepListComponent             6 etapas: interpretação→fonte→consulta→análise→validação→apresentação
│   └── SourcesPanelComponent         fonte consultada + metodologia + limitações (estado vazio incluso)
└── QuestionComposerComponent         fixed bottom · Enter envia · Shift+Enter quebra linha · 0/500
```

## 2. Máquina de estados da execução

`Execution.status` (contracts §2.3/§2.4) → render no `ChatPageComponent`:

| status | `validation.status` | Card renderizado | Composer | Rail |
|---|---|---|---|---|
| `running` | — | `ExecutionRunningCardComponent` | **desabilitado** (`aria-disabled`, hint "Executando…") | etapas ao vivo (polling) |
| `done` | `pass` | `AnswerCardComponent` + banner ok | habilitado | 6 etapas ✓ + fontes |
| `done` | `warn` | `AnswerCardComponent` + banner warn | habilitado | validação com `!` + fontes |
| `done` | `fail` | **não renderiza resposta** → trata como recusa/erro conforme `error` | habilitado | — |
| `failed_incomplete` | — | `RefusalCardComponent` (recusa honesta — wireframe 05) | habilitado | etapa onde parou + fontes vazias |
| `failed` / `budget_exhausted` | — | `ErrorCardComponent` (wireframe 06) | habilitado | etapa ✕ + fontes vazias |
| `aborted` | — | card neutro "Execução cancelada" + [Nova pergunta] | habilitado | etapas paradas |

Regra dura (PRD §5): **nunca renderizar resposta parcial**. `answer` só existe com `status=done`; enquanto `running`, o card de execução não mostra tabela/gráfico/mapa.

## 3. Contratos → inputs dos componentes (TypeScript)

```ts
// Espelho de contracts.md §2.3 — um único módulo de tipos: src/app/core/models.ts
type ExecutionStatus = 'running' | 'done' | 'failed' | 'budget_exhausted' | 'failed_incomplete' | 'aborted';

interface Execution {
  id: string; sessionId: string; question: string;
  status: ExecutionStatus; model: string; durationMs: number;
  tokens: { in: number; out: number }; costEstimateUsd: number;
  error: { code: string; message: string } | null;
  answer: Answer | null;               // null até status='done'
}
interface Answer {
  text: string;
  methodology: string[];
  limitations: string[];
  validation: { status: 'pass' | 'warn' | 'fail'; checks: { name: string; result: string; detail: string }[] };
  presentation: { blocks: Block[] };
}
type Block =
  | { type: 'table';  title: string; columns: string[]; rows: (string | number)[][] }
  | { type: 'chart';  kind: 'line' | 'scatter'; title: string; x: string; y: string;
      series: { name: string; points: (string | number)[][] }[] }
  | { type: 'map';    title: string; provider: 'osm';
      geojson: { mode: 'inline'; features: object[] } | { mode: 'url'; url: string };
      layer: { property: string; scale: 'quantile' } };

interface TraceStep { seq: number; kind: 'llm' | 'tool_call' | 'validation' | 'answer' | 'budget';
  tool: string | null; input: object; output: object; tokensIn: number; tokensOut: number; latencyMs: number; ts: string }
interface Source { id: string; sourceName: string; url: string; query: string;
  period: string; fetchedAt: string; dataSha256: string; snapshotId: string }
```

`PresentationBlockComponent` recebe `Block` e faz discriminação por `type` (`@Switch`/`ngComponentOutlet` ou `switch-case` com `@Input`).

## 4. Componentes — detalhe

### QuestionComposerComponent
- **Input:** `disabled: boolean` (true durante `running`). **Output:** `submit(question: string)`.
- `textarea` maxlength 500, contador "N/500" (`aria-describedby` aponta para o hint). Enter envia; Shift+Enter quebra linha (handler no keydown, `preventDefault` no Enter).
- Desabilitado: `disabled` no textarea e botão + hint "Executando — uma execução por vez". Nunca remover o foco ring.
- Alvo: botão ≥ 44px em touch.

### ExecutionTraceRailComponent / StepListComponent
- **Input:** `executionId`, `steps: TraceStep[]`, `execStatus`. Mapeia os 6 passos do fluxo para as etapas da UI:
  - Interpretação ← primeiros steps `llm` · Fonte ← `ibge.search_datasets` · Consulta ← `ibge.query` · Análise ← `analytics.compute` · Validação ← `validation.validate` · Apresentação ← `presentation.render` (+ step `answer`).
- Estado por etapa: `done` (✓ ok) · `running` (spinner accent) · `warn` (!, validação com avisos) · `fail` (✕ danger) · `skip` (tracejado, não executada) · `pending` (○).
- **Cor nunca é canal único:** ícone + texto + `sr-only` ("concluída"/"em execução"/"pendente").
- Container com `aria-live="polite"` + `role="status"`: cada avanço de etapa é anunciado sem roubar foco.

### SourcesPanelComponent
- **Input:** `sources: Source[]`, `methodology: string[]`, `limitations: string[]`.
- Cada fonte: nome + link externo (`rel="noopener"`), query, período, `fetchedAt`, `sha256` truncado (mono), snapshot id.
- **Estados:** vazio (dashed panel: "nenhuma fonte consultada…" — usado em 05/06) e carregando (mesmo painel, texto neutro).

### ValidationBannerComponent
- **Input:** `validation`. `pass` → banner ok (✓); `warn` → banner warn (!) com link "Ver avisos" abrindo a lista de checks/`warnings`.
- `role="status"`; texto completo do aviso visível (não só ícone).

### ResultTableComponent
- `<table>` semântico: `caption` (sr-only ou visível), `th scope="col"`, `th scope="row"` na primeira coluna, números em `td.num` (mono, alinhado à direita).
- Tabela é sempre a alternativa acessível do gráfico/mapa correspondente (mesma fonte de dados).

### ResultChartComponent (lib de gráficos — PoC pendente)
- **Adapter, não lib:** o componente define o contrato `{ kind, x, y, title, series }` e delega a renderização à lib escolhida no PoC (requisito: bundle Angular-compatible, sem SSR-dependency, e **capacidade de expor a data table** para a alternativa acessível).
- `role="img"` + `aria-label` descrevendo tendência/valores-chave; figcaption explica o tipo de bloco e aponta a tabela alternativa.
- Sem animação de entrada por padrão; `prefers-reduced-motion` respeitado pela lib/config.

### ResultMapComponent (Leaflet + OSM)
- **Input:** `geojson` (`mode: inline` embute; `mode: url` → `GET /snapshots/{id}/geojson`, lazy load). Coroplético por `layer.property` com escala quantile (5 classes).
- Leaflet com keyboard navigation ativa (zoom por teclado, tabindex no canvas); `role="img"` + `aria-label` no container; atribuição "© OpenStreetMap" sempre visível.
- **Alternativa acessível obrigatória:** link "ver como tabela" (top 20 maior/menor IDHM + lista de sem-dado). Municípios sem registro = categoria própria (contorno tracejado, wireframe 04), **nunca** uma cor da escala.
- Sem API key (OSM). Tiles como camada base; geometria simplificada (Douglas–Peucker no BE, ≤ ~200 KB).

### RefusalCardComponent / ErrorCardComponent
- Recusa (05): título "Não há evidência…", lista do que foi verificado (etapa onde parou), 2–3 sugestões de reformulação (botões que **preenchem o composer** e focam nele), [Reformular pergunta] + [Ver dados disponíveis].
- Erro (06): título específico por código (`source_unavailable`, `budget_exhausted`), mensagem honesta ("nada foi inventado"), `role="alert"`, ações [Tentar novamente] (nova execução, mesma pergunta) + [Simplificar pergunta] (preenche versão estreita no composer).
- Ambos: ícone semântico (âmbar ≠ vermelho) + texto; nunca só cor.

### EmptyStateComponent (01)
- Composer sempre presente (fixed bottom); sugestões de perguntas (3 botões) + nota de cobertura "IDHM 1991, 2000, 2010 (IBGE)". Clique numa sugestão → preenche composer e foca.

## 5. Serviços

| Serviço | Responsabilidade | Endpoints |
|---|---|---|
| `ApiService` | wrapper `fetch` com base `/api/v1`; envelope de erro `{ error: { code, message } } → typed ApiError` | todos |
| `SessionService` | cria sessão no boot (`POST /sessions`), mantém `sessionId` | `POST/GET /sessions` |
| `ExecutionPollingService` | `POST /sessions/{id}/questions` → `202 Execution`; polling `GET /executions/{id}` (1,5 s → backoff até 3 s) até status terminal; `DELETE /executions/{id}` para cancelar; limpa timer no `destroyRef` | `questions`, `executions`, `DELETE` |
| `TraceService` | lazy: `GET /executions/{id}/trace` e `/sources` quando o rail precisa de detalhe | trace, sources |

Polling é o default do MVP (contracts §6); SSE é mudança aditiva no FE — o `ExecutionPollingService` isola esse troca (mesma interface `observe(executionId): Observable<Execution>`).

## 6. Acessibilidade (inegociável — WCAG 2.2 AA)

**Global**
1. Skip link "Pular para o conteúdo" (`#main`), primeiro tab stop.
2. Foco visível sempre: `outline: 2px solid var(--accent); outline-offset: 2px` — nunca `outline: none` sem replacement.
3. Ordem de tabulação = ordem visual: topbar → sugestões → resposta (banner → narrativa → blocos) → rail → composer.
4. Contraste AA documentado e verificado em `design-system.html` (ink 16,66:1 · accent 7,84:1 · warn 7,48:1 · danger 6,54:1; semantic-over-semantic ≥ 5,5:1). `ink-3` só para meta-texto não essencial (3,67:1, AA grande).
5. `prefers-reduced-motion: reduce` → spinner vira indicador estático; fades instantâneos.
6. Alvos de toque ≥ 44px em telas touch.

**Por componente**
- Rail de etapas: `role="status"` + `aria-live="polite"`; status de cada etapa em texto (`sr-only`) — não só cor/ícone.
- Card de execução (running): `role="status"` — "Executando — N de 6 etapas concluídas".
- Banner de validação: `role="status"` (pass/warn) — aviso completo visível.
- Card de erro: `role="alert"` (interrupção importante).
- Tabelas: `caption` + `scope` (col/row).
- Gráficos/mapas: `role="img"` + `aria-label` descritivo **e** alternativa em tabela/link — nunca canal único.
- Composer: `label` sr-only, `aria-describedby` para o hint, contador de caracteres anunciado via `aria-live="polite"` no contador.
- Links pós-MVP desabilitados: `aria-disabled="true"` + chip "em breve" (não são links reais — usar `span`, não `<a href="#">`).

## 7. Responsivo

| Breakpoint | Layout |
|---|---|
| ≥ 980px | grid 2 colunas: main (flexível) + rail 330px sticky |
| < 980px | 1 coluna; rail vira seção empilhada **depois** da resposta (ordem DOM mantida — sem reordenar com CSS) |
| < 640px | composer full-width (margem 12px); botões 44px; paddings reduzidos |

Conteúdo do rail (etapas/fontes) é informação de apoio — em mobile ele **não** vira modal; permanece no fluxo (honestidade > chrome).

## 8. Tokens no Angular

- Um único `styles/_tokens.scss` espelhando `design-system.html` (mesmos nomes: `--accent`, `--ink-2`, `--r-card`…) consumido via CSS custom properties. **Nenhum componente estiliza cor/espaço hardcoded.**
- Fontes: Fraunces (display) + IBM Plex Sans/Mono (UI/números) via `@fontsource` (offline-first) com fallbacks Georgia/system-ui/ui-monospace.
- Numerais sempre mono tabular (`.num`).

## 9. Dependências em aberto (não bloqueiam este handoff)

| Item | Onde afeta | Dono |
|---|---|---|
| Lib de gráficos (PoC) | `ResultChartComponent` — adapter já define o contrato; a lib só implementa render + data-table exportável | frontend + PoC |
| IDs de datasets/variáveis reais (PoC-01) | textos do rail e `ibge.query` | backend/PoC |
| SSE vs polling | `ExecutionPollingService` (interface estável) | backend |

## 10. Cobertura dos critérios de aceite do card

| Critério | Onde está satisfeito |
|---|---|
| 5 pontos do escopo nos wireframes | `wireframes/00-index.html` (matriz de cobertura) + 01–06 |
| Estados loading/erro/vazio + "sem evidências" | 02 (loading) · 06 (erro) · 01 e painéis vazios (vazio) · 05 (recusa) · §2 e §4 acima |
| Handoff com componentes mapeados para telas Angular | §1–§5 (árvore, máquina de estados, tipos, serviços) |
| Acessibilidade considerada e documentada | §6 + atributos ARIA presentes nos próprios wireframes |