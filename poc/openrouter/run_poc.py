#!/usr/bin/env python3
"""
PoC-02 — OpenRouter demo runner (PROTOTYPE / NOT FOR PRODUCTION).

Validates, with REAL API calls only (never simulated output):
  A. plain chat completion per model (latency / tokens / cost),
  B. a tool-calling loop using the fictional `consultar_idhm` tool,
     with a full step-by-step trace (assistant -> tool_calls -> tool
     result -> final answer),
  C. an evidence bundle (raw redacted payloads + trace) in
     poc/openrouter/evidence/run-<timestamp>/,
  D. a cost/latency summary table (printed markdown + summary.json).

The API key is read via client.load_api_key() (env, then repo .env).
If no key is available the script aborts BEFORE any network call,
prints exactly what is missing, and exits 2. Nothing is simulated.

Usage:
  python3 run_poc.py                     # defaults from config below
  python3 run_poc.py --model a/b --model c/d
  python3 run_poc.py --no-tools          # skip phase B
  python3 run_poc.py --max-steps 6

Exit codes: 0 = ok | 2 = missing key (no calls made) | 3 = some calls failed.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from client import ConfigError, OpenRouterClient, redact  # noqa: E402
from tools import TOOL_SCHEMAS, execute_tool  # noqa: E402

# ---------------------------------------------------------------------------
# Config (deliberately hardcoded — this is a throwaway PoC, not production)
# ---------------------------------------------------------------------------
# Cost-effective candidates for an orchestrator. The run will fetch LIVE
# pricing for these from OpenRouter's public catalog before computing cost.
# Catalog-validated on 2026-12-23 via the public /models endpoint (no key):
# earlier candidates anthropic/claude-3.5-haiku and google/gemini-flash-1.5
# were RETIRED — model ids go stale, so re-check before each campaign.
DEFAULT_MODELS = [
    "openai/gpt-4o-mini",                # baseline: $0.15/$0.60 per 1M, tools ok
    "deepseek/deepseek-v4.1-flash-1214", # cheap: $0.02/$0.10 per 1M, 1M ctx
    "qwen/qwen4-35b-a3b",                # cheap: $0.02/$0.15 per 1M, 1M ctx
]

# One question engineered to require TWO tool calls (multi-step trace):
TOOL_QUESTION = (
    "Preciso de um resumo curto: qual o IDHM de São Paulo em 2010 e o IDHM "
    "de Rio de Janeiro em 2000? Compare os dois e diga qual está melhor."
)

MAX_STEPS_DEFAULT = 8      # safety guard: max assistant turns in the loop
MAX_TOKENS = 1024          # keep costs bounded for the PoC
TEMPERATURE = 0.2          # deterministic-ish for a measurement PoC

HERE = Path(__file__).resolve().parent


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def main() -> int:
    ap = argparse.ArgumentParser(description="PoC-02 OpenRouter (prototype)")
    ap.add_argument("--model", action="append", default=None,
                    help="model id (repeatable); default: built-in candidate list")
    ap.add_argument("--no-tools", action="store_true",
                    help="skip the tool-calling phase")
    ap.add_argument("--max-steps", type=int, default=MAX_STEPS_DEFAULT)
    args = ap.parse_args()

    models = args.model or DEFAULT_MODELS

    # -- gate on key BEFORE any network call --------------------------------
    try:
        client = OpenRouterClient()
    except ConfigError as e:
        print("ABORT — no API key available. No calls were made and nothing "
              "was simulated.")
        print(f"  {e}")
        print("  To unblock: put the real key in the repo .env "
              "(OPENROUTER_API_KEY=...) or the environment, then re-run.")
        return 2

    run_id = datetime.now(timezone.utc).strftime("run-%Y%m%d-%H%M%S")
    ev_dir = HERE / "evidence" / run_id
    ev_dir.mkdir(parents=True, exist_ok=True)
    print(f"[setup] evidence dir: {ev_dir}")
    print(f"[setup] models: {models}")
    print(f"[setup] timestamp: {now_utc()}")

    # live pricing (public endpoint, no key) — keeps the cost table real
    prices = client.fetch_model_pricing(models)
    client.prices = prices  # wire live prices into cost computation
    for m in models:
        if m in prices:
            pi, po = prices[m]
            print(f"[prices] {m}: ${pi:.4f}/1M in, ${po:.4f}/1M out")
        else:
            print(f"[prices] {m}: not in catalog (cost uses conservative default)")

    summary: dict = {
        "run_id": run_id,
        "timestamp": now_utc(),
        "models": models,
        "pricing_live_usd_per_1M": {m: list(prices[m]) for m in prices},
        "calls": [],
    }

    # ------------------------------------------------------------------ A: chat
    print("\n=== Phase A: plain chat completion ===")
    for m in models:
        print(f"--- {m}")
        result = client.chat(
            m,
            [
                {"role": "system", "content":
                    "Você é um assistente útil e objetivo. Responda em português."},
                {"role": "user", "content":
                    "Responda em uma frase: qual é a capital da Austrália?"},
            ],
            max_tokens=MAX_TOKENS,
            temperature=TEMPERATURE,
        )
        answer = ""
        try:
            answer = result["payload"]["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError):
            pass
        print(f"  status={result.status} latency={result.latency_ms}ms "
              f"tokens={result.total_tokens} cost=${result.cost_usd:.6f}")
        print(f"  answer: {answer[:200]!r}")
        (ev_dir / f"chat_{safe(m)}.json").write_text(
            json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
        summary["calls"].append({
            "phase": "chat", **result.to_dict(), "answer_preview": answer[:300]})

    # ----------------------------------------------------------- B: tool loop
    if not args.no_tools:
        print("\n=== Phase B: tool-calling loop (consultar_idhm) ===")
        for m in models:
            print(f"--- {m}")
            res = run_tool_loop(client, m, ev_dir, run_id, args.max_steps)
            summary["calls"].append(res["meta"])
            (ev_dir / f"toolloop_{safe(m)}.json").write_text(
                json.dumps(res["evidence"], ensure_ascii=False, indent=2))
            write_trace_txt(ev_dir, safe(m), res["trace"])

    # ------------------------------------------------------------- C: summary
    summary["finished_at"] = now_utc()
    (ev_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2))
    print("\n=== Summary table ===")
    print_markdown_table(summary["calls"])
    print(f"\n[done] evidence saved under {ev_dir}")

    failed = [c for c in summary["calls"] if c["status"] != "ok"]
    if failed:
        print(f"[warn] {len(failed)} call(s) failed; see summary.json / payloads.")
        return 3
    return 0


def safe(model: str) -> str:
    return model.replace("/", "_")


def run_tool_loop(client: OpenRouterClient, model: str, ev_dir: Path,
                  run_id: str, max_steps: int) -> dict:
    """One agent turn: chat with tools until the model stops calling them."""
    messages: list[dict] = [
        {"role": "system",
         "content": ("Você tem acesso a ferramentas. Sempre use a ferramenta "
                     "consultar_idhm antes de citar qualquer valor de IDHM. "
                     "Quando tiver a resposta, termine com um resumo curto.")},
        {"role": "user", "content": TOOL_QUESTION},
    ]
    trace: list[dict] = []
    total = None
    steps = 0
    for steps in range(1, max_steps + 1):
        t0 = now_utc()
        result = client.chat(model, messages, tools=TOOL_SCHEMAS,
                             max_tokens=MAX_TOKENS, temperature=TEMPERATURE)
        if result.status != "ok":
            trace.append({"step": steps, "at": t0, "error": result.error,
                          "latency_ms": result.latency_ms})
            return {"meta": {**result.to_dict(), "phase": "toolloop"},
                    "trace": trace,
                    "evidence": {"error": result.error, "messages": messages}}
        msg = result["payload"]["choices"][0]["message"]
        messages.append(msg)
        tool_calls = msg.get("tool_calls") or []
        entry = {
            "step": steps,
            "at": t0,
            "latency_ms": result.latency_ms,
            "tokens": result.total_tokens,
            "cost_usd": result.cost_usd,
            "assistant_content": (msg.get("content") or "")[:500],
            "tool_calls": [
                {"id": tc["id"], "name": tc["function"]["name"],
                 "arguments": tc["function"]["arguments"]}
                for tc in tool_calls
            ],
        }
        if not tool_calls:
            entry["final_answer"] = (msg.get("content") or "")
            trace.append(entry)
            total = result
            print(f"  step {steps}: final answer "
                  f"(latency={result.latency_ms}ms, tokens={result.total_tokens})")
            break
        for tc in tool_calls:
            name = tc["function"]["name"]
            try:
                args = json.loads(tc["function"]["arguments"] or "{}")
            except json.JSONDecodeError:
                args = {}
            observation = execute_tool(name, args)
            messages.append({
                "role": "tool",
                "tool_call_id": tc["id"],
                "content": observation,
            })
            entry["tool_results"] = [
                {"name": name, "arguments": args, "observation": observation}]
            print(f"  step {steps}: tool {name}({args}) -> {observation[:160]}")
            print(f"      (latency={result.latency_ms}ms, tokens={result.total_tokens})")
        trace.append(entry)
    else:
        # loop exhausted without a final answer
        return {"meta": {"model": model, "phase": "toolloop",
                         "status": "max_steps_exhausted",
                         "error": f"no final answer after {max_steps} steps",
                         "latency_ms": 0, "attempts": steps},
                "trace": trace,
                "evidence": {"max_steps_exhausted": True, "messages": messages}}

    return {"meta": {**total.to_dict(), "phase": "toolloop",
                     "steps": steps},
            "trace": trace,
            "evidence": {"messages": messages, "trace": trace}}


def write_trace_txt(ev_dir: Path, model_safe: str, trace: list[dict]) -> None:
    lines = [f"# Tool-calling trace — model: {model_safe}", ""]
    for e in trace:
        lines.append(f"## step {e['step']} @ {e.get('at', '?')} "
                     f"(latency={e.get('latency_ms')}ms)")
        if e.get("error"):
            lines.append(f"   ERROR: {redact(str(e['error']))}")
        if e.get("assistant_content"):
            lines.append(f"   assistant: {e['assistant_content']}")
        for tc in e.get("tool_calls", []):
            lines.append(f"   → tool_call {tc['name']}({tc['arguments']})")
        for tr in e.get("tool_results", []):
            lines.append(f"   ← tool_result {tr['name']}({tr['arguments']}) = {tr['observation']}")
        if e.get("final_answer"):
            lines.append(f"   FINAL: {e['final_answer']}")
        lines.append("")
    (ev_dir / f"trace_{model_safe}.txt").write_text("\n".join(lines), "utf-8")


def print_markdown_table(calls: list[dict]) -> None:
    print("| phase | model | status | steps | latency_ms | prompt_tok | "
          "completion_tok | total_tok | cost_usd |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for c in calls:
        print(f"| {c.get('phase', '?')} | {c.get('model', '?')} | {c.get('status')} "
              f"| {c.get('steps', '—')} | {c.get('latency_ms')} "
              f"| {c.get('prompt_tokens', 0)} | {c.get('completion_tokens', 0)} "
              f"| {c.get('total_tokens', 0)} | {c.get('cost_usd', 0)} |")


if __name__ == "__main__":
    sys.exit(main())
