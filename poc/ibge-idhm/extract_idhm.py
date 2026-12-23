#!/usr/bin/env python3
"""
PoC Script: Extract IDHM municipal data for Minas Gerais from IBGE sources.

Sources:
1. IDHM 2010 — IBGE/Atlas Brasil XLSX (all municipalities, joined with IBGE codes via servicodados)
2. IDHM 1991/2000/2010 — Acre state portal CSV (structural reference, Acre only, latin-1 encoded)
3. IBGE servicodados API — pesquisa 10111 metadata (confirms editions exist) + municipalities list

Outputs JSON samples to samples/ directory.
"""

import json
import csv
import sys
import re
from pathlib import Path
from typing import Any
import openpyxl
import requests

# Paths
ROOT = Path(__file__).parent
SAMPLES_DIR = ROOT / "samples"
SAMPLES_DIR.mkdir(exist_ok=True)

IDHM_2010_XLSX = ROOT / "idhm2010.xlsx"
ACRE_CSV = SAMPLES_DIR / "acre_idhm_1991_2000_2010.csv"


def fetch_servicodados_metadata() -> dict:
    """Fetch IDHM metadata from IBGE servicodados API."""
    url = "https://servicodados.ibge.gov.br/api/v1/pesquisas/10111"
    resp = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
    resp.raise_for_status()
    return resp.json()


def fetch_mg_municipality_mapping() -> dict[str, int]:
    """Fetch all municipalities from servicodados and return MG name -> IBGE code mapping."""
    url = "https://servicodados.ibge.gov.br/api/v1/localidades/municipios"
    resp = requests.get(url, timeout=60, headers={"User-Agent": "Mozilla/5.0"})
    resp.raise_for_status()
    data = resp.json()

    name_to_code = {}
    for m in data:
        try:
            if m["microrregiao"]["mesorregiao"]["UF"]["sigla"] == "MG":
                # Clean the name: remove parenthetical UF suffix if present in XLSX format
                name = m["nome"]
                name_to_code[name] = m["id"]
        except (KeyError, TypeError):
            pass
    return name_to_code


def parse_idhm_2010_xlsx() -> list[dict[str, Any]]:
    """Parse the IDHM 2010 XLSX and return all rows as dicts."""
    wb = openpyxl.load_workbook(IDHM_2010_XLSX, read_only=True)
    ws = wb[wb.sheetnames[0]]
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return []

    # First meaningful row is index 1 (index 0 has SUBTOTAL formula)
    headers = [str(h).strip() if h else f"col_{i}" for i, h in enumerate(rows[1])]
    data = []
    for row in rows[2:]:
        if row[0] is None:
            continue
        record = {headers[i]: row[i] for i in range(min(len(headers), len(row)))}
        data.append(record)
    return data


def extract_municipio_name(territorialidade: str) -> str:
    """Extract municipality name from 'Nome (UF)' format."""
    # Format: "São Caetano do Sul (SP)" -> "São Caetano do Sul"
    match = re.match(r"^(.+?)\s*\([A-Z]{2}\)$", territorialidade.strip())
    if match:
        return match.group(1).strip()
    return territorialidade.strip()


def filter_mg_municipalities(data: list[dict], mg_mapping: dict[str, int]) -> list[dict]:
    """Filter records for Minas Gerais by joining on municipality name."""
    mg_data = []
    for record in data:
        ter = record.get("Territorialidade", "")
        if not ter:
            continue
        name = extract_municipio_name(ter)
        if name in mg_mapping:
            record["Código IBGE"] = mg_mapping[name]
            mg_data.append(record)
    return mg_data


def parse_acre_csv() -> list[dict]:
    """Parse the Acre CSV (semicolon-delimited, comma decimal, latin-1 encoding)."""
    rows = []
    with open(ACRE_CSV, "r", encoding="latin-1") as f:
        reader = csv.DictReader(f, delimiter=";")
        for row in reader:
            rows.append(row)
    return rows


def save_json(data: Any, filename: str) -> Path:
    """Save data as JSON to samples directory."""
    path = SAMPLES_DIR / filename
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return path


def main():
    print("=" * 60)
    print("PoC-01: IBGE IDHM Municipal Data Extraction")
    print("=" * 60)

    # 1. Fetch servicodados metadata
    print("\n[1/5] Fetching IBGE servicodados metadata (pesquisa 10111)...")
    meta = fetch_servicodados_metadata()
    meta_path = save_json(meta, "servicodados_pesquisa_10111_meta.json")
    print(f"      Saved metadata to {meta_path}")
    print(f"      Editions: {[p['periodo'] for p in meta.get('periodos', [])]}")

    # 2. Fetch MG municipality mapping
    print("\n[2/5] Fetching MG municipality codes from servicodados...")
    mg_mapping = fetch_mg_municipality_mapping()
    print(f"      MG municipalities in IBGE registry: {len(mg_mapping)}")
    mapping_path = save_json(mg_mapping, "mg_municipio_codes.json")
    print(f"      Saved mapping to {mapping_path}")

    # 3. Parse IDHM 2010 XLSX
    print("\n[3/5] Parsing IDHM 2010 XLSX...")
    all_2010 = parse_idhm_2010_xlsx()
    print(f"      Total municipalities in file: {len(all_2010)}")

    # 4. Filter for MG by joining on name
    print("\n[4/5] Filtering for Minas Gerais (join on municipality name)...")
    mg_2010 = filter_mg_municipalities(all_2010, mg_mapping)
    print(f"      MG municipalities matched: {len(mg_2010)}")

    # Show sample of MG data
    if mg_2010:
        print("\n      Sample MG record:")
        sample = mg_2010[0]
        for k, v in sample.items():
            print(f"        {k}: {v}")

    # Save MG 2010 sample (first 20 records)
    mg_sample_path = save_json(mg_2010[:20], "mg_idhm_2010_sample.json")
    print(f"\n      Saved MG 2010 sample (20 records) to {mg_sample_path}")

    # Save full MG 2010 for reference
    mg_full_path = save_json(mg_2010, "mg_idhm_2010_full.json")
    print(f"      Saved full MG 2010 ({len(mg_2010)} records) to {mg_full_path}")

    # 5. Parse Acre CSV (structural reference for 1991/2000)
    print("\n[5/5] Parsing Acre CSV (structural reference for 1991/2000)...")
    acre_data = parse_acre_csv()
    print(f"      Acre municipalities: {len(acre_data)}")
    print("      Columns:", list(acre_data[0].keys()) if acre_data else "empty")
    acre_path = save_json(acre_data, "acre_idhm_1991_2000_2010.json")
    print(f"      Saved Acre data to {acre_path}")

    # Summary
    print("\n" + "=" * 60)
    print("EXTRACTION COMPLETE")
    print("=" * 60)
    print(f"Files created in {SAMPLES_DIR}:")
    for f in sorted(SAMPLES_DIR.glob("*.json")):
        print(f"  - {f.name}")
    print()


if __name__ == "__main__":
    main()
