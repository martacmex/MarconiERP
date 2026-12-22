#!/usr/bin/env python3
"""Generate a clearly-labelled SYNTHETIC workbook for testing the Phase 1 analyzer.

All names and amounts are artificial placeholders. No real MEX economic data,
supplier names, contract values or accounting rules are represented here.
"""

from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.comments import Comment


def generate(path: Path) -> Path:
    wb = Workbook()
    budget = wb.active
    budget.title = "Budget 2026"
    detail = wb.create_sheet("Foglio1")

    # Minimal labelled structure (row/column coordinates mirror the example in the
    # user specification; content is purely synthetic).
    budget["A1"] = "SYNTHETIC BUDGET HEADER"
    budget["A2"] = "Descrizione incarico sintetico"
    budget["B2"] = "Budget annuale sintetico"
    budget["C2"] = "Gen"
    budget["D2"] = "Feb"
    budget["E2"] = "Mar"
    budget["F2"] = "Totale trimestrale"
    budget["G2"] = "Residuo"
    budget["H2"] = "Percentuale utilizzo"
    budget["I2"] = "Ammortamento"
    budget["J2"] = "Budget complessivo"

    budget["B3"] = 300
    budget["C3"] = 100
    budget["D3"] = 100
    budget["E3"] = 100
    budget["F3"] = "=SUM(C3:E3)"
    budget["G3"] = "=B3-F3"
    budget["H3"] = "=F3/B3"
    budget["I3"] = "=B3*0"
    budget["J3"] = "=B3+I3"

    # Deliberately inconsistent formula in a copied sequence (anomaly test).
    budget["C4"] = "=SUM(C3:E3)"
    budget["D4"] = "=SUM(C3:E3)"
    budget["E4"] = "=B3"

    # Broken formula (anomaly test).
    budget["K4"] = "=#REF!+B3"

    # Example cross-sheet link from the specification: 'Budget 2026'!P53 = Foglio1!C78
    budget["P53"] = "=Foglio1!C78"
    detail["C78"] = 50

    # External reference and hidden column (anomaly tests).
    budget["P54"] = "=[1]!C78 + Foglio1!C78"
    budget["Q53"] = "=B3+C3"
    budget.column_dimensions["Q"].hidden = True
    budget["P53"].comment = Comment("Synthetic comment for analyzer test", "QA")

    budget.merge_cells("A10:B10")
    budget["A10"] = "SYNTHETIC MERGED LABEL"

    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


if __name__ == "__main__":
    out = Path("tests/fixtures/synthetic_budget_workbook.xlsx")
    generate(out)
    print(f"Synthetic fixture written to {out}")
