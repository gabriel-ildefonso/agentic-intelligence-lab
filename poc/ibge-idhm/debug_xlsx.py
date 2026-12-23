#!/usr/bin/env python3
"""Debug XLSX structure."""
import openpyxl

wb = openpyxl.load_workbook('/home/ildefonso/Projetos/agentic-intelligence-lab/poc/ibge-idhm/idhm2010.xlsx', read_only=True)
ws = wb[wb.sheetnames[0]]
rows = list(ws.iter_rows(values_only=True))
print("Headers:", rows[0])
print("First 3 data rows:")
for r in rows[1:4]:
    print(r)
print("...")
print("Last 3 data rows:")
for r in rows[-3:]:
    print(r)
