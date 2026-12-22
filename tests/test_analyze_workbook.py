"""Tests for the Phase 1 Excel reverse-engineering analyzer (synthetic fixture only)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests" / "fixtures"))

import analyze_workbook as analyzer
from generate_synthetic_workbook import generate


@pytest.fixture(scope="module")
def synthetic_xlsx(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("fixtures") / "synthetic_budget_workbook.xlsx"
    generate(out)
    return out


@pytest.fixture(scope="module")
def report(synthetic_xlsx: Path) -> dict:
    return analyzer.analyze_workbook(synthetic_xlsx)


def test_workbook_structure_extracted(report: dict, synthetic_xlsx: Path) -> None:
    assert [s["name"] for s in report["workbook"]["sheets"]] == ["Budget 2026", "Foglio1"]
    assert report["meta"]["sha256"] == analyzer.sha256_file(synthetic_xlsx)
    assert report["meta"]["synthetic_fixture"] is True
    budget = report["workbook"]["sheets"][0]
    assert "A10:B10" in budget["merged_cells"]
    assert "Q" in budget["hidden_columns"]
    assert len(budget["comments"]) == 1


def test_cross_sheet_link_from_specification_is_detected(report: dict) -> None:
    rules = [r for r in report["provisional_rules"] if r["target_key"] == "Budget 2026!P53"]
    assert len(rules) == 1
    assert rules[0]["source_key"] == "Foglio1!C78"
    assert rules[0]["original_formula"] == "=Foglio1!C78"
    assert rules[0]["rule_code"] == "XREF-TRANSFER"
    assert rules[0]["status"] == "PROVVISORIA_DA_CONFERMARE"


@pytest.mark.parametrize(
    ("key", "category"),
    [
        ("Budget 2026!F3", "AGREGAZIONE_TRIMESTRALE"),
        ("Budget 2026!G3", "CALCOLO_RESIDUO"),
        ("Budget 2026!I3", "CALCOLO_INVESTIMENTO"),
        ("Budget 2026!J3", "CALCOLO_BUDGET_COMPLESSIVO"),
        ("Budget 2026!P53", "COLLEGAMENTO_TRA_FOGLI"),
    ],
)
def test_formula_classification(report: dict, key: str, category: str) -> None:
    by_key = {f["target_key"]: f for f in report["formulas"]}
    assert by_key[key]["category"] == category


def test_dependency_graph_and_provenance(report: dict) -> None:
    graph = report["dependency_graph"]
    assert {"from": "Foglio1!C78", "to": "Budget 2026!P53", "raw": "Foglio1!C78", "is_range": False} in graph["edges"]
    assert graph["cycles"] == []
    # Provenance of the residual traces back to the underlying monthly cells.
    upstream = {e["from"] for e in graph["edges"] if e["to"] == "Budget 2026!F3"}
    assert {"Budget 2026!C3", "Budget 2026!D3", "Budget 2026!E3"} <= upstream


def test_anomalies_detected(report: dict) -> None:
    kinds = {a["kind"] for a in report["anomalies"]}
    assert "FORMULA_EXCEL_NON_VALIDA" in kinds
    assert "COLLEGAMENTO_ESTERNO" in kinds
    assert "FORMULA_INCOERENTE_RISPETTO_ALLA_SEQUENZA" in kinds
    assert "DIVISIONE_SENZA_PROTEZIONE_ZERO" in kinds
    assert "FORMULA_IN_RIGA_O_COLONNA_NASCONDEST" in kinds
    for a in report["anomalies"]:
        assert a["id"].startswith("ANOM-")
        assert a["severity"] in {"HIGH", "MEDIUM", "LOW", "INFO"}
        assert a["status"] == "DA_VERIFICARE"
        assert a["detected_at"]


def test_analysis_is_deterministic_and_json_serializable(synthetic_xlsx: Path) -> None:
    first = analyzer.analyze_workbook(synthetic_xlsx)
    second = analyzer.analyze_workbook(synthetic_xlsx)
    assert first["anomalies"] == second["anomalies"]
    assert first["provisional_rules"] == second["provisional_rules"]
    assert json.loads(json.dumps(first, ensure_ascii=False)) == first


def test_markdown_generation(synthetic_xlsx: Path, tmp_path: Path) -> None:
    report = analyzer.analyze_workbook(synthetic_xlsx)
    files = analyzer.render_markdowns(report, tmp_path)
    assert len(files) == 3
    assert all(f.stat().st_size > 0 for f in files)
    assert "Foglio1!C78" in (tmp_path / "formula-map.generated.md").read_text(encoding="utf-8")
