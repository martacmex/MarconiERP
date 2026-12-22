#!/usr/bin/env python3
"""Reverse-engineering tool for the MEX budget Excel workbook (Phase 1).

Reads a workbook with openpyxl (both formulas and cached values), extracts
structure, formulas, provenance, a dependency graph, provisional application
rules and anomalies. Everything is emitted as deterministic JSON, optionally
as Markdown documents.

Usage:
    python scripts/analyze_workbook.py PATH_TO_WORKBOOK \
        --json-out analysis-output/workbook-analysis.json \
        [--docs-out docs/excel-analysis]

No economic value is ever invented: only data actually present in the
workbook is reported. Missing inputs are reported as such.

Requires: openpyxl >= 3.1
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import uuid
import zipfile
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from openpyxl.utils import column_index_from_string, get_column_letter, range_boundaries
from openpyxl.utils.cell import coordinate_from_string
from openpyxl.utils.exceptions import InvalidFileException

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

EXCEL_ERRORS = frozenset({"#REF!", "#VALUE!", "#NAME?", "#DIV/0!", "#N/A", "#NUM!", "#NULL!", "#SPILL!", "#CALC!"})

CATEGORIES = (
    "COLLEGAMENTO_TRA_FOGLI",
    "AGREGAZIONE_MENSILE",
    "AGREGAZIONE_TRIMESTRALE",
    "AGREGAZIONE_ANNUALE",
    "CALCOLO_RESIDUO",
    "CALCOLO_SCOSTAMENTO",
    "CALCOLO_INVESTIMENTO",
    "CALCOLO_COSTO_OPERATIVO",
    "CALCOLO_BUDGET_COMPLESSIVO",
    "FORMULA_NON_CLASSIFICABILE",
)

# Matches A1, $A$1, Sheet!A1, 'Sheet Name'!$A$1:$B$9, avoiding function names.
REF_RE = re.compile(
    r"(?<![A-Za-z0-9_.])"
    r"(?:(?P<sheet>'[^']+'|[A-Za-z_][A-Za-z0-9_.]*)!)?"
    r"(?P<start>\$?[A-Za-z]{1,3}\$?[0-9]{1,7})"
    r"(?::(?P<end>\$?[A-Za-z]{1,3}\$?[0-9]{1,7}))?"
    r"(?![A-Za-z0-9_(])"
)

FUNC_RE = re.compile(r"(?<![A-Za-z0-9_.])([A-Z][A-Z0-9_.]{1,20})\s*\(")
EXTERNAL_RE = re.compile(r"\[[^\]]+\]|https?://|file://", re.IGNORECASE)
DIV_RE = re.compile(r"/")

KEYWORDS: dict[str, tuple[str, ...]] = {
    "CALCOLO_RESIDUO": ("residuo", "resid", "rimanente", "disponibile", "residual", "remaining"),
    "CALCOLO_SCOSTAMENTO": ("scostamento", "differenza", "delta", "variance", "deviazione", "supera"),
    "CALCOLO_INVESTIMENTO": ("investimento", "capitalizz", "ammortament", "investment", "capex"),
    "CALCOLO_COSTO_OPERATIVO": ("operativ", "gestione", "opex", "costo corrente", "running"),
    "CALCOLO_BUDGET_COMPLESSIVO": ("totale budget", "budget complessiv", "complessiv", "generale", "total budget", "grand total"),
    "AGREGAZIONE_TRIMESTRALE": ("trimestre", "trimestrale", "t1", "t2", "t3", "t4", "quarter"),
    "AGREGAZIONE_MENSILE": ("mese", "mensile", "gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic", "month"),
    "AGREGAZIONE_ANNUALE": ("annuo", "annuale", "esercizio", "annual", "fy"),
}

SEVERITY = {"HIGH": "alta", "MEDIUM": "media", "LOW": "bassa", "INFO": "informativa"}


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------


@dataclass
class Ref:
    raw: str
    sheet: str | None
    start_coord: str
    end_coord: str | None
    is_range: bool
    cells: list[tuple[str, str]] = field(default_factory=list)  # (sheet, coord)
    external: bool = False


@dataclass
class FormulaRecord:
    sheet: str
    coordinate: str
    formula: str
    cached_value: Any
    sources: list[dict[str, Any]]
    source_sheets: list[str]
    functions: list[str]
    category: str
    rule_code: str
    meaning: str
    anomalies: list[str]

    @property
    def key(self) -> str:
        return f"{self.sheet}!{self.coordinate}"


@dataclass
class Anomaly:
    code: str
    kind: str
    severity: str
    origin: str
    description: str
    detected_at: str
    status: str = "DA_VERIFICARE"

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.code,
            "kind": self.kind,
            "severity": self.severity,
            "severity_label": SEVERITY[self.severity],
            "origin": self.origin,
            "description": self.description,
            "status": self.status,
            "detected_at": self.detected_at,
        }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def stable_id(*parts: Any) -> str:
    return "ANOM-" + uuid.uuid5(uuid.NAMESPACE_URL, "|".join(str(p) for p in parts)).hex[:12].upper()


def clean_sheet_name(raw: str | None) -> str | None:
    if raw is None:
        return None
    return raw.strip("'").replace("''", "'")


def parse_refs(formula: str, current_sheet: str, known_sheets: set[str]) -> list[Ref]:
    """Extract cell/range references from an Excel formula."""
    refs: list[Ref] = []
    for m in REF_RE.finditer(formula):
        sheet = clean_sheet_name(m.group("sheet")) or current_sheet
        start = m.group("start").replace("$", "").upper()
        end_raw = m.group("end")
        end = end_raw.replace("$", "").upper() if end_raw else None
        external = bool(m.group("sheet") and "[" in m.group("sheet"))
        is_range = end is not None and end != start

        cells: list[tuple[str, str]] = []
        try:
            if is_range and end:
                min_col, min_row, max_col, max_row = range_boundaries(f"{start}:{end}")
                for r in range(min_row, max_row + 1):
                    for c in range(min_col, max_col + 1):
                        cells.append((sheet, f"{get_column_letter(c)}{r}"))
            else:
                coordinate_from_string(start)
                cells.append((sheet, start))
        except (ValueError, InvalidFileException):
            continue

        refs.append(
            Ref(
                raw=m.group(0),
                sheet=sheet,
                start_coord=start,
                end_coord=end,
                is_range=is_range,
                cells=cells,
                external=external,
            )
        )
    return refs


def extract_external_links_from_zip(path: Path) -> list[str]:
    targets: list[str] = []
    try:
        with zipfile.ZipFile(path) as zf:
            for name in zf.namelist():
                if name.startswith("xl/externalLinks/_rels/") and name.endswith(".rels"):
                    content = zf.read(name).decode("utf-8", errors="replace")
                    targets.extend(re.findall(r'Target="([^"]+)"', content))
    except zipfile.BadZipFile:
        pass
    return targets


def has_unguarded_division(formula: str) -> bool:
    without_strings = re.sub(r'"[^"]*"', "", formula)
    return bool(DIV_RE.search(without_strings)) and not re.search(
        r"IFERROR|SE\.ERRO|IF\(|SE\(", without_strings, re.IGNORECASE
    )


def classify_formula(record: dict[str, Any]) -> tuple[str, str, str]:
    """Deterministic classification into the 10 required categories."""
    formula = record["formula"]
    low = formula.lower()
    target_text = f"{record['sheet']} {record['coordinate']}".lower()
    source_sheets = set(record["source_sheets"])
    refs = record["_refs"]

    # Context from the nearest column header and row caption only.
    ctx = " ".join(record.get("context_labels", [])).lower()
    search_text = f"{low} {target_text} {ctx}"

    functions = [f.upper() for f in record["functions"]]
    cross_sheet = [r for r in refs if r.sheet != record["sheet"]]

    # Direct cross-sheet transfer (the Foglio1 -> 'Budget 2026' pattern).
    simple_cross_sheet = bool(cross_sheet) and all(
        (not r.is_range) and (r.sheet in source_sheets) for r in cross_sheet
    )
    if simple_cross_sheet and len(refs) <= 3 and "SUM" not in functions:
        return (
            "COLLEGAMENTO_TRA_FOGLI",
            "XREF-TRANSFER",
            "Trasferimento automatico di importo da un foglio sorgente al foglio di budget.",
        )

    # Keyword-driven categories with explicit business meaning.
    for category in (
        "CALCOLO_RESIDUO",
        "CALCOLO_SCOSTAMENTO",
        "CALCOLO_INVESTIMENTO",
        "CALCOLO_COSTO_OPERATIVO",
        "CALCOLO_BUDGET_COMPLESSIVO",
        "AGREGAZIONE_TRIMESTRALE",
        "AGREGAZIONE_ANNUALE",
        "AGREGAZIONE_MENSILE",
    ):
        if any(kw in search_text for kw in KEYWORDS[category]):
            rule = {
                "CALCOLO_RESIDUO": "RESIDUAL-BUDGET-MINUS-ACTUAL",
                "CALCOLO_SCOSTAMENTO": "VARIANCE-ACTUAL-VS-BUDGET",
                "CALCOLO_INVESTIMENTO": "CAPEX-CLASSIFICATION",
                "CALCOLO_COSTO_OPERATIVO": "OPEX-CLASSIFICATION",
                "CALCOLO_BUDGET_COMPLESSIVO": "BUDGET-TOTAL",
                "AGREGAZIONE_TRIMESTRALE": "QUARTERLY-SUM",
                "AGREGAZIONE_ANNUALE": "ANNUAL-SUM",
                "AGREGAZIONE_MENSILE": "MONTHLY-SUM",
            }[category]
            return category, rule, f"Formula classificata per contesto/parole chiave ({category.lower()})."

    # Structural aggregation based on referenced cell count and functions.
    if any(f.startswith(("SUM", "SOMMA")) for f in functions):
        cell_refs = sum(len(r.cells) for r in refs)
        if cell_refs >= 12:
            return "AGREGAZIONE_ANNUALE", "ANNUAL-SUM-STRUCTURAL", "Somma di 12 o più celle (probabile consuntivo annuo)."
        if cell_refs in (3, 4):
            return "AGREGAZIONE_TRIMESTRALE", "QUARTERLY-SUM-STRUCTURAL", "Somma di 3-4 celle (probabile trimestre)."
        return "AGREGAZIONE_MENSILE", "MONTHLY-SUM-STRUCTURAL", "Somma di un insieme ristretto di celle (probabile mese)."

    if cross_sheet:
        return "COLLEGAMENTO_TRA_FOGLI", "XREF-COMPOUND", "Formula con riferimenti ad altri fogli."

    if "-" in formula and any(kw in formula.upper() for kw in ("BUDGET", "STANZ", "PREV")):
        return "CALCOLO_RESIDUO", "RESIDUAL-STRUCTURAL", "Sottrazione che coinvolge uno stanziamento."

    return "FORMULA_NON_CLASSIFICABILE", "UNCLASSIFIED", "Nessuna regola deterministica applicabile: richiede revisione analitica."


def absolute_signature(formula: str) -> str:
    """Rewrite every reference to a placeholder to detect pattern outliers."""
    return REF_RE.sub("@REF@", formula)


def context_labels(ws: Any, coord: str, radius: int = 5) -> list[str]:
    """Collect the nearest column header and row label, avoiding neighbour bleed."""
    col, row = coordinate_from_string(coord)
    labels: list[str] = []
    # Nearest text label above in the same column (column header).
    for r in range(row - 1, max(0, row - 1 - radius), -1):
        v = ws.cell(row=r, column=column_index_from_string(col)).value
        if isinstance(v, str) and v.strip() and not v.startswith("="):
            labels.append(v.strip())
            break
    # Nearest text label to the left in the same row (row caption).
    for c in range(column_index_from_string(col) - 1, max(0, column_index_from_string(col) - 1 - radius), -1):
        v = ws.cell(row=row, column=c).value
        if isinstance(v, str) and v.strip() and not v.startswith("="):
            labels.append(v.strip())
            break
    return labels


# ---------------------------------------------------------------------------
# Main analyzer
# ---------------------------------------------------------------------------


def analyze_workbook(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"Workbook non trovato: {path}")

    wb = load_workbook(path, data_only=False, read_only=False, keep_links=True)
    wb_values = load_workbook(path, data_only=True, read_only=False, keep_links=False)
    known_sheets = set(wb.sheetnames)
    detected_at = dt.datetime.now(dt.UTC).replace(microsecond=0).isoformat()

    anomalies: list[Anomaly] = []
    formulas: list[FormulaRecord] = []
    sheet_reports: list[dict[str, Any]] = []
    all_cells: dict[str, dict[str, Any]] = {}
    hidden_cells: set[str] = set()
    sheet_dims = {ws.title: (ws.max_row, ws.max_column) for ws in wb.worksheets}

    for ws in wb.worksheets:
        ws_v = wb_values[ws.title]
        hidden_rows = {r for r, dim in ws.row_dimensions.items() if dim.hidden}
        hidden_cols = {c for c, dim in ws.column_dimensions.items() if dim.hidden}

        merged = [str(rng) for rng in ws.merged_cells.ranges]
        comments = []
        cell_errors = []
        formulas_in_sheet = 0

        for row in ws.iter_rows():
            for cell in row:
                key = f"{ws.title}!{cell.coordinate}"
                raw = cell.value
                cached = ws_v[cell.coordinate].value
                is_formula = isinstance(raw, str) and raw.startswith("=")
                col_letter = get_column_letter(cell.column)
                cell_hidden = cell.row in hidden_rows or col_letter in hidden_cols
                if cell_hidden:
                    hidden_cells.add(key)

                all_cells[key] = {
                    "sheet": ws.title,
                    "coordinate": cell.coordinate,
                    "value": None if is_formula else str(raw) if raw is not None else None,
                    "formula": raw if is_formula else None,
                    "cached_value": str(cached) if cached is not None else None,
                    "data_type": cell.data_type,
                    "number_format": cell.number_format,
                    "hidden": cell_hidden,
                    "merged": any(cell.coordinate in rng for rng in ws.merged_cells.ranges),
                    "comment": cell.comment.text if cell.comment else None,
                }

                if cell.comment:
                    comments.append(
                        {
                            "coordinate": cell.coordinate,
                            "author": cell.comment.author,
                            "text": cell.comment.text,
                        }
                    )

                error_token = None
                if isinstance(raw, str) and raw.strip().upper() in EXCEL_ERRORS:
                    error_token = raw.strip().upper()
                elif isinstance(cached, str) and cached.strip().upper() in EXCEL_ERRORS:
                    error_token = cached.strip().upper()
                elif is_formula and any(err in raw.upper() for err in EXCEL_ERRORS):
                    error_token = next(err for err in EXCEL_ERRORS if err in raw.upper())

                if error_token:
                    cell_errors.append({"coordinate": cell.coordinate, "error": error_token, "formula": raw if is_formula else None})
                    anomalies.append(
                        Anomaly(
                            code=stable_id("EXCEL_FORMULA_ERROR", key, error_token),
                            kind="FORMULA_EXCEL_NON_VALIDA",
                            severity="HIGH",
                            origin=key,
                            description=f"Errore Excel {error_token} nella cella {key} (formula: {raw}).",
                            detected_at=detected_at,
                        )
                    )

                if not is_formula:
                    continue

                formulas_in_sheet += 1
                refs = parse_refs(raw, ws.title, known_sheets)
                source_sheets = sorted({r.sheet for r in refs if r.sheet})
                funcs = FUNC_RE.findall(raw)
                rec: dict[str, Any] = {
                    "sheet": ws.title,
                    "coordinate": cell.coordinate,
                    "formula": raw,
                    "cached_value": str(cached) if cached is not None else None,
                    "sources": [
                        {
                            "raw": r.raw,
                            "sheet": r.sheet,
                            "start_coord": r.start_coord,
                            "end_coord": r.end_coord,
                            "is_range": r.is_range,
                            "cells": [f"{s}!{c}" for s, c in r.cells],
                            "external": r.external,
                        }
                        for r in refs
                    ],
                    "source_sheets": source_sheets,
                    "functions": funcs,
                    "context_labels": context_labels(ws, cell.coordinate),
                    "_refs": refs,
                }
                category, rule_code, meaning = classify_formula(rec)
                rec_anomalies: list[str] = []
                if any(r.sheet not in known_sheets for r in refs):
                    rec_anomalies.append("MISSING_SHEET_REFERENCE")
                    anomalies.append(
                        Anomaly(
                            code=stable_id("MISSING_SHEET", key, raw),
                            kind="RIFERIMENTO_FOGLIO_MANCANTE",
                            severity="HIGH",
                            origin=key,
                            description=f"Formula {key} referenzia un foglio inesistente: {raw}.",
                            detected_at=detected_at,
                        )
                    )
                if EXTERNAL_RE.search(raw) or any(r.external for r in refs):
                    rec_anomalies.append("EXTERNAL_REFERENCE")
                    anomalies.append(
                        Anomaly(
                            code=stable_id("EXTERNAL_REF", key, raw),
                            kind="COLLEGAMENTO_ESTERNO",
                            severity="HIGH",
                            origin=key,
                            description=f"Formula {key} contiene un riferimento esterno: {raw}.",
                            detected_at=detected_at,
                        )
                    )
                if has_unguarded_division(raw):
                    rec_anomalies.append("UNGUARDED_DIVISION")
                    anomalies.append(
                        Anomaly(
                            code=stable_id("UNGUARDED_DIV", key),
                            kind="DIVISIONE_SENZA_PROTEZIONE_ZERO",
                            severity="MEDIUM",
                            origin=key,
                            description=f"Formula {key} esegue una divisione senza gestione del denominatore nullo: {raw}.",
                            detected_at=detected_at,
                        )
                    )
                out_of_bounds = []
                for r in refs:
                    dims = sheet_dims.get(r.sheet)
                    if dims is None:
                        continue
                    max_row, max_col = dims
                    for _, coord in r.cells:
                        c, rr = coordinate_from_string(coord)
                        if rr > max_row or column_index_from_string(c) > max_col:
                            out_of_bounds.append(coord)
                            break
                if out_of_bounds:
                    rec_anomalies.append("REFERENCE_OUT_OF_BOUNDS")
                    anomalies.append(
                        Anomaly(
                            code=stable_id("OUT_OF_BOUNDS", key),
                            kind="RIFERIMENTO_FUORI_DAL_FOGLIO",
                            severity="HIGH",
                            origin=key,
                            description=f"Formula {key} fa riferimento a celle oltre i limiti del foglio: {', '.join(out_of_bounds)}.",
                            detected_at=detected_at,
                        )
                    )

                if cell_hidden:
                    anomalies.append(
                        Anomaly(
                            code=stable_id("HIDDEN_FORMULA", key),
                            kind="FORMULA_IN_RIGA_O_COLONNA_NASCONDEST",
                            severity="LOW",
                            origin=key,
                            description=f"La formula {key} si trova in una riga o colonna nascosta.",
                            detected_at=detected_at,
                        )
                    )

                fr = FormulaRecord(
                    sheet=ws.title,
                    coordinate=cell.coordinate,
                    formula=raw,
                    cached_value=rec["cached_value"],
                    sources=rec["sources"],
                    source_sheets=source_sheets,
                    functions=funcs,
                    category=category,
                    rule_code=rule_code,
                    meaning=meaning,
                    anomalies=rec_anomalies,
                )
                formulas.append(fr)

        sheet_reports.append(
            {
                "name": ws.title,
                "state": ws.sheet_state,
                "max_row": ws.max_row,
                "max_column": ws.max_column,
                "formula_count": formulas_in_sheet,
                "merged_cells": merged,
                "hidden_rows": sorted(hidden_rows),
                "hidden_columns": sorted(hidden_cols),
                "comments": comments,
                "cell_errors": cell_errors,
                "data_validations": [str(dv.sqref) for dv in ws.data_validations.dataValidation],
                "conditional_formatting": [str(rng) for rng in ws.conditional_formatting],
            }
        )

    # ---- Inconsistency detection on copied formulas (row-wise and column-wise) ----
    by_row: dict[tuple[str, int], list[FormulaRecord]] = defaultdict(list)
    by_col: dict[tuple[str, str], list[FormulaRecord]] = defaultdict(list)
    for fr in formulas:
        by_row[(fr.sheet, int(re.sub(r"\D", "", fr.coordinate)))].append(fr)
        col = re.match(r"[A-Z]+", fr.coordinate).group(0)
        by_col[(fr.sheet, col)].append(fr)

    for label, groups in (("ROW", by_row), ("COLUMN", by_col)):
        for (sheet, axis), group in groups.items():
            if len(group) < 3:
                continue
            sigs = Counter(absolute_signature(f.formula) for f in group)
            dominant, dominant_count = sigs.most_common(1)[0]
            if dominant_count < 2 or dominant_count / len(group) < 0.5:
                continue
            for fr in group:
                sig = absolute_signature(fr.formula)
                if sig != dominant:
                    key = f"{fr.sheet}!{fr.coordinate}"
                    anomalies.append(
                        Anomaly(
                            code=stable_id("FORMULA_INCONSISTENCY", key, sig),
                            kind="FORMULA_INCOERENTE_RISPETTO_ALLA_SEQUENZA",
                            severity="MEDIUM",
                            origin=key,
                            description=(
                                f"La formula in {key} devia dal pattern dominante della {label.lower()} "
                                f"{sheet}/{axis} ({dominant_count}/{len(group)} formule): {fr.formula}. "
                                "Verificare se la differenza è intenzionale o dovuta a una formula danneggiata."
                            ),
                            detected_at=detected_at,
                        )
                    )

    # ---- Dependency graph ----
    nodes: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, str]] = []
    for fr in formulas:
        target = f"{fr.sheet}!{fr.coordinate}"
        nodes[target] = {
            "sheet": fr.sheet,
            "coordinate": fr.coordinate,
            "formula": fr.formula,
            "cached_value": fr.cached_value,
            "category": fr.category,
            "rule_code": fr.rule_code,
        }
        for src in fr.sources:
            for cell_key in src["cells"]:
                if cell_key not in nodes:
                    meta = all_cells.get(cell_key)
                    nodes[cell_key] = {
                        "sheet": meta["sheet"] if meta else cell_key.split("!")[0],
                        "coordinate": cell_key.split("!")[1],
                        "formula": meta["formula"] if meta else None,
                        "cached_value": meta["cached_value"] if meta else None,
                        "category": None,
                        "rule_code": None,
                    }
                edges.append({"from": cell_key, "to": target, "raw": src["raw"], "is_range": src["is_range"]})

    # Cycle detection (Tarjan-style DFS with parent stacks)
    adj: dict[str, list[str]] = defaultdict(list)
    for e in edges:
        adj[e["from"]].append(e["to"])
    cycles: list[list[str]] = []
    state: dict[str, int] = {}
    stack: list[str] = []

    def dfs(node: str) -> None:
        state[node] = 1
        stack.append(node)
        for neigh in adj.get(node, []):
            if state.get(neigh, 0) == 0:
                dfs(neigh)
            elif state.get(neigh) == 1:
                idx = stack.index(neigh)
                cycles.append(stack[idx:] + [neigh])
        stack.pop()
        state[node] = 2

    for node in list(nodes):
        if state.get(node, 0) == 0:
            dfs(node)

    for cycle in cycles:
        anomalies.append(
            Anomaly(
                code=stable_id("CIRCULAR", cycle[0]),
                kind="DIPENDENZA_CIRCOLARE",
                severity="HIGH",
                origin=cycle[0],
                description="Ciclo nelle dipendenze: " + " -> ".join(cycle),
                detected_at=detected_at,
            )
        )

    # ---- Detail vs summary check on cached values ----
    for fr in formulas:
        if not fr.cached_value or any(f.startswith("SUM") for f in fr.functions):
            try:
                expected = float(str(fr.cached_value).replace(",", "."))
            except ValueError:
                continue
            leaf_values = []
            for src in fr.sources:
                for ck in src["cells"]:
                    cv = all_cells.get(ck, {}).get("cached_value")
                    if cv is not None:
                        try:
                            leaf_values.append(float(str(cv).replace(",", ".")))
                        except ValueError:
                            pass
            if leaf_values and any(f.startswith("SUM") for f in fr.functions):
                diff = abs(expected - sum(leaf_values))
                if diff > 0.01:
                    anomalies.append(
                        Anomaly(
                            code=stable_id("DETAIL_SUMMARY", f"{fr.sheet}!{fr.coordinate}"),
                            kind="DIFFERENZA_DETTAGLIO_RIEPILOGO",
                            severity="MEDIUM",
                            origin=f"{fr.sheet}!{fr.coordinate}",
                            description=(
                                f"Valore memorizzato {expected} vs somma dei riferimenti {sum(leaf_values):.2f} "
                                f"(differenza {diff:.2f}); verificare cache Excel o formula."
                            ),
                            detected_at=detected_at,
                        )
                    )

    # ---- Provisional application rules (cross-sheet links) ----
    provisional_rules = []
    for fr in formulas:
        if fr.category == "COLLEGAMENTO_TRA_FOGLI":
            for src in fr.sources:
                if src["sheet"] != fr.sheet and not src["is_range"]:
                    provisional_rules.append(
                        {
                            "rule_code": "XREF-TRANSFER",
                            "target_sheet": fr.sheet,
                            "target_cell": fr.coordinate,
                            "target_key": f"{fr.sheet}!{fr.coordinate}",
                            "source_sheet": src["sheet"],
                            "source_cell": src["start_coord"],
                            "source_key": f"{src['sheet']}!{src['start_coord']}",
                            "original_formula": fr.formula,
                            "status": "PROVVISORIA_DA_CONFERMARE",
                        }
                    )

    category_counts = Counter(fr.category for fr in formulas)
    anomaly_counts = Counter(a.kind for a in anomalies)

    return {
        "meta": {
            "analyzer_version": "1.0.0",
            "analyzed_at": detected_at,
            "filename": path.name,
            "sha256": sha256_file(path),
            "size_bytes": path.stat().st_size,
            "openpyxl_version": __import__("openpyxl").__version__,
            "synthetic_fixture": path.name.lower().startswith("synthetic_") or "synthetic" in path.name.lower(),
        },
        "workbook": {
            "sheets": sheet_reports,
            "defined_names": sorted(wb.defined_names.keys()),
            "external_links": extract_external_links_from_zip(path) + [
                str(getattr(el.file_link, "Target", "")) for el in getattr(wb, "_external_links", [])
            ],
            "hidden_cells_count": len(hidden_cells),
        },
        "formulas": [
            {
                "target_sheet": fr.sheet,
                "target_cell": fr.coordinate,
                "target_key": f"{fr.sheet}!{fr.coordinate}",
                "formula": fr.formula,
                "cached_value": fr.cached_value,
                "source_cells": [c for s in fr.sources for c in s["cells"]],
                "source_sheets": fr.source_sheets,
                "functions": fr.functions,
                "category": fr.category,
                "rule_code": fr.rule_code,
                "business_meaning": fr.meaning,
                "anomalies": fr.anomalies,
            }
            for fr in formulas
        ],
        "category_counts": {c: category_counts.get(c, 0) for c in CATEGORIES},
        "dependency_graph": {
            "nodes": nodes,
            "edges": edges,
            "cycles": cycles,
            "node_count": len(nodes),
            "edge_count": len(edges),
        },
        "provisional_rules": provisional_rules,
        "anomalies": [a.as_dict() for a in anomalies],
        "anomaly_counts": dict(anomaly_counts),
        "open_questions": [
            "Verificare la corrispondenza fra ogni collegamento inter-foglio e la voce di budget applicativa (non usare il numero di riga Excel come chiave).",
            "Confermare le regole di competenza economica e capitalizzazione/ammortamento con il Controllore.",
            "Confermare che i totali trimestrali e annuali derivino dai dati elementari e non da copie indipendenti.",
        ],
    }


# ---------------------------------------------------------------------------
# Markdown rendering (optional, only when the real workbook is available)
# ---------------------------------------------------------------------------


def render_markdowns(report: dict[str, Any], out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []

    structure = [
        "# Struttura del workbook (generata automaticamente)",
        "",
        f"- File: `{report['meta']['filename']}`",
        f"- SHA-256: `{report['meta']['sha256']}`",
        f"- Analisi: {report['meta']['analyzed_at']}",
        f"- Fogli: {len(report['workbook']['sheets'])}",
        f"- Formule totali: {len(report['formulas'])}",
        "",
        "| Foglio | Stato | Righe | Colonne | Formule | Celle unite | Righe nascoste | Colonne nascoste | Commenti | Errori |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for s in report["workbook"]["sheets"]:
        structure.append(
            f"| {s['name']} | {s['state']} | {s['max_row']} | {s['max_column']} | {s['formula_count']} | "
            f"{len(s['merged_cells'])} | {len(s['hidden_rows'])} | {len(s['hidden_columns'])} | "
            f"{len(s['comments'])} | {len(s['cell_errors'])} |"
        )
    structure += [
        "",
        "## Nomi definiti",
        "",
        ", ".join(report["workbook"]["defined_names"]) or "(nessuno)",
        "",
        "## Collegamenti esterni",
        "",
        "\n".join(f"- `{x}`" for x in report["workbook"]["external_links"]) or "(nessuno)",
        "",
    ]
    p = out_dir / "workbook-structure.generated.md"
    p.write_text("\n".join(structure), encoding="utf-8")
    paths.append(p)

    fmap = [
        "# Mappa delle formule (generata automaticamente)",
        "",
        "| Destinazione | Formula | Fogli sorgenti | Categoria | Regola | Anomalie |",
        "|---|---|---|---|---|---|",
    ]
    for f in report["formulas"]:
        escaped_formula = f["formula"].replace("|", "\\|")
        source_sheets = ", ".join(f["source_sheets"]) or "-"
        anomaly_list = ", ".join(f["anomalies"]) or "-"
        fmap.append(
            f"| `{f['target_key']}` | `{escaped_formula}` | "
            f"{source_sheets} | {f['category']} | `{f['rule_code']}` | {anomaly_list} |"
        )
    fmap += ["", "## Distribuzione per categoria", ""]
    for k, v in report["category_counts"].items():
        fmap.append(f"- {k}: {v}")
    fmap += ["", "## Regole provvisorie di trasferimento inter-foglio", ""]
    for r in report["provisional_rules"]:
        fmap.append(
            f"- `{r['target_key']}` <- `{r['source_key']}` | `{r['original_formula']}` | {r['status']}"
        )
    p = out_dir / "formula-map.generated.md"
    p.write_text("\n".join(fmap) + "\n", encoding="utf-8")
    paths.append(p)

    graph = [
        "# Grafo delle dipendenze (generato automaticamente)",
        "",
        f"- Nodi: {report['dependency_graph']['node_count']}",
        f"- Archi: {report['dependency_graph']['edge_count']}",
        f"- Cicli: {len(report['dependency_graph']['cycles'])}",
        "",
        "## Archi sorgente -> destinazione",
        "",
        "| Origine | Destinazione | Riferimento |",
        "|---|---|---|",
    ]
    for e in report["dependency_graph"]["edges"]:
        graph.append(f"| `{e['from']}` | `{e['to']}` | `{e['raw']}` |")
    graph += ["", "## Anomalie", ""]
    for a in report["anomalies"]:
        graph.append(f"- **{a['id']}** [{a['severity']}] {a['origin']}: {a['description']}")
    p = out_dir / "dependency-graph.generated.md"
    p.write_text("\n".join(graph) + "\n", encoding="utf-8")
    paths.append(p)

    return paths


def main() -> int:
    ap = argparse.ArgumentParser(description="Analisi reverse-engineering del workbook budget MEX")
    ap.add_argument("workbook", type=Path, help="Percorso del file .xlsx")
    ap.add_argument("--json-out", type=Path, default=Path("analysis-output/workbook-analysis.json"))
    ap.add_argument("--docs-out", type=Path, default=None, help="Directory per i report Markdown generati")
    ap.add_argument("--strict", action="store_true", help="Exit 1 se sono presenti anomalie di gravità alta")
    args = ap.parse_args()

    report = analyze_workbook(args.workbook)
    args.json_out.parent.mkdir(parents=True, exist_ok=True)
    args.json_out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    generated = render_markdowns(report, args.docs_out) if args.docs_out else []

    high = sum(1 for a in report["anomalies"] if a["severity"] == "HIGH")
    print(f"Analisi completata: {args.workbook}")
    print(f"  Fogli: {len(report['workbook']['sheets'])} | Formule: {len(report['formulas'])} | "
          f"Archi: {report['dependency_graph']['edge_count']} | Anomalie: {len(report['anomalies'])} (HIGH: {high})")
    print(f"  JSON: {args.json_out}")
    for p in generated:
        print(f"  MD:   {p}")
    if args.strict and high:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
