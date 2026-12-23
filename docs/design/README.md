# Design — UX-01 (MVP chat analítico)

Entregáveis de design do MVP: fluxo de navegação, design system (tokens), wireframes de alta fidelidade e
especificação de componentes para o handoff Angular 21.

## Como visualizar

**Opção 1 — abrir direto:** todos os arquivos `.html` são autocontidos (CSS embutido). Abra qualquer um
diretamente no navegador (duplo clique ou `file://`). As fontes (Fraunces / IBM Plex) vêm do Google Fonts;
sem internet, os fallbacks (Georgia / system-ui / mono) assumem — o layout não quebra.

**Opção 2 — servir a pasta** (recomendado para navegar pelos links internos):

```bash
cd docs/design
python3 -m http.server 8000
# abrir http://localhost:8000/wireframes/00-index.html
```

## Mapa de arquivos

| Arquivo | O que é |
|---|---|
| [`nav-flow.html`](nav-flow.html) | Diagrama do fluxo de navegação: rota única `/`, execução com 6 etapas, 4 desfechos (concluído / com avisos / recusa honesta / erro técnico) + pós-MVP tracejado |
| [`design-system.html`](design-system.html) | Tokens visuais: cores (com contrastes WCAG verificados), tipografia, espaço, raios, elevação, movimento, princípios. Fonte única da verdade para `styles/_tokens.scss` |
| [`component-spec.md`](component-spec.md) | Handoff Angular: árvore de componentes, máquina de estados da execução, tipos TS espelhando `contracts.md`, serviços, acessibilidade (WCAG 2.2 AA), responsivo |
| [`wireframes/00-index.html`](wireframes/00-index.html) | Índice dos wireframes + matriz de cobertura do escopo MVP |
| [`wireframes/01-empty.html`](wireframes/01-empty.html) | Tela inicial (estado vazio) — composer + sugestões + cobertura de dados |
| [`wireframes/02-running.html`](wireframes/02-running.html) | Execução em andamento (loading) — 6 etapas ao vivo, sem resposta parcial, cancelar disponível |
| [`wireframes/03-answer.html`](wireframes/03-answer.html) | Resposta concluída (estado principal) — narrativa + banner de validação + tabela + gráfico (linha e dispersão) + mapa municipal + fontes/método/limitações |
| [`wireframes/04-warn.html`](wireframes/04-warn.html) | Concluída com avisos — banner âmbar, exclusões declaradas, mapa com categoria "sem registro" |
| [`wireframes/05-refusal.html`](wireframes/05-refusal.html) | Sem evidências suficientes (recusa honesta) — o que foi verificado, por que não há fonte, sugestões de reformulação |
| [`wireframes/06-error.html`](wireframes/06-error.html) | Erro técnico + retry — variantes `source_unavailable` / `budget_exhausted` / `aborted` mapeadas |

## Ordem de leitura sugerida

1. `nav-flow.html` — o fluxo e os desfechos.
2. `wireframes/00-index.html` — as telas e a cobertura do escopo.
3. `design-system.html` — os tokens.
4. `component-spec.md` — o handoff para implementação Angular.

## Notas

- **Conteúdo ilustrativo:** textos e números dos wireframes são exemplos (marcados na barra escura de cada
  arquivo). Os contratos reais estão em `docs/architecture/contracts.md`.
- **Escopo:** apenas o MVP (chat analítico + painéis associados). Dashboard e histórico são pós-MVP —
  aparecem como links desabilitados ("em breve") e traçados no fluxo, sem wireframe detalhado.
- **Acessibilidade:** contraste AA verificado (valores no `design-system.html`), skip link, foco visível,
  ARIA live regions no rail de etapas, tabelas semânticas, alternativas textuais para gráfico/mapa —
  detalhe em `component-spec.md` §6.