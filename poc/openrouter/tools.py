"""
PoC-02 — Tool layer (PROTOTYPE / NOT FOR PRODUCTION).

One fictional tool for the tool-calling demo: `consultar_idhm`.
The data table is FICTIONAL (placeholder values) — it exists only to give the
model something real to call and observe. In the product (ADR-0002) the real
`ibge.query` tool replaces it; the interface shape (JSON Schema in, JSON out)
is what this PoC validates.
"""
from __future__ import annotations

import json
from typing import Any

# Fictional IDHM table: municipio -> {ano: idhm}. Values are placeholders.
_FICTIONAL_IDHM: dict[str, dict[str, float]] = {
    "sao paulo": {"1991": 0.743, "2000": 0.784, "2010": 0.808},
    "rio de janeiro": {"1991": 0.721, "2000": 0.759, "2010": 0.782},
    "belo horizonte": {"1991": 0.698, "2000": 0.741, "2010": 0.764},
    "curitiba": {"1991": 0.715, "2000": 0.755, "2010": 0.779},
    "porto alegre": {"1991": 0.731, "2000": 0.768, "2010": 0.791},
    "salvador": {"1991": 0.662, "2000": 0.705, "2010": 0.731},
}

_IDHM_CLASS = [
    (0.800, "alto"),
    (0.690, "médio"),
    (0.0, "baixo"),
]


def _classify(v: float) -> str:
    for threshold, label in _IDHM_CLASS:
        if v >= threshold:
            return label
    return "n/a"


def _norm(name: str) -> str:
    """Normalize: lowercase, collapse whitespace, strip diacritics.

    Diacritic-stripping matters: the model may pass "São Paulo" while the
    table key is "sao paulo" — a lookup that fails on accents alone.
    """
    import unicodedata

    name = unicodedata.normalize("NFD", name.strip().lower())
    name = "".join(ch for ch in name if not unicodedata.combining(ch))
    return " ".join(name.split())


def consultar_idhm(municipio: str, ano: str) -> dict[str, Any]:
    """Fictional tool: look up the IDHM of a municipality for a given year."""
    key = _norm(municipio)
    row = _FICTIONAL_IDHM.get(key)
    if row is None:
        known = sorted(_FICTIONAL_IDHM.keys())
        return {
            "error": "municipio_not_found",
            "message": f"{municipio!r} não existe na tabela fictícia do PoC.",
            "known_municipios": known,
        }
    if ano not in row:
        return {
            "error": "period_not_found",
            "message": f"Ano {ano} indisponível; disponível: {sorted(row)}.",
            "municipio": key,
        }
    value = row[ano]
    return {
        "municipio": key,
        "ano": ano,
        "idhm": value,
        "classificacao": _classify(value),
        "fonte": "FICCAO (PoC-02) — valores placeholder, não usar em produto.",
    }


# ---------------------------------------------------------------------------
# OpenAI-compatible tool schema — what the model sees (JSON Schema).
TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "consultar_idhm",
            "description": (
                "Consulta o IDHM (Índice de Desenvolvimento Humano Municipal) de um "
                "município brasileiro em uma edição (ano) do IDHM. Retorna o valor, "
                "a classificação (alto/médio/baixo) e a fonte. Use sempre antes de "
                "citar qualquer valor de IDHM."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "municipio": {
                        "type": "string",
                        "description": "Nome do município, ex.: 'São Paulo'.",
                    },
                    "ano": {
                        "type": "string",
                        "enum": ["1991", "2000", "2010"],
                        "description": "Edição do IDHM a consultar.",
                    },
                },
                "required": ["municipio", "ano"],
            },
        },
    }
]

# name -> callable. The dispatcher validates args and returns a JSON string
# (exactly what the model receives as `tool` message content).
_TOOL_REGISTRY = {
    "consultar_idhm": consultar_idhm,
}


def execute_tool(name: str, arguments: dict[str, Any]) -> str:
    """Dispatch a tool call by name; returns the JSON observation string.
    Invalid names/args are returned as structured errors (retryable by the loop)."""
    fn = _TOOL_REGISTRY.get(name)
    if fn is None:
        return json.dumps(
            {"error": "unknown_tool", "message": f"Tool {name!r} não existe.",
             "available": sorted(_TOOL_REGISTRY)},
            ensure_ascii=False,
        )
    try:
        result = fn(**arguments)
    except TypeError as e:
        return json.dumps(
            {"error": "invalid_arguments", "message": str(e)},
            ensure_ascii=False,
        )
    except Exception as e:  # noqa: BLE001 — PoC: structured error, no crash
        return json.dumps(
            {"error": "tool_failed", "message": f"{type(e).__name__}: {e}"},
            ensure_ascii=False,
        )
    return json.dumps(result, ensure_ascii=False)


if __name__ == "__main__":  # manual smoke check
    print(execute_tool("consultar_idhm", {"municipio": "São Paulo", "ano": "2010"}))
    print(execute_tool("consultar_idhm", {"municipio": "Município Inexistente", "ano": "2010"}))
    print(execute_tool("nao_existe", {}))
