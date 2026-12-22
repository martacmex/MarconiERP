# MEX Budget Control

Gestionale web per il controllo del budget annuale di Marconi Express (MEX),
destinato a sostituire progressivamente il workbook Excel
`Copia di bozza budget 2026 con trimestrale 1.xlsx`.

**Stato corrente: FASE 1 (Analisi Excel) — parzialmente completata.**
Il file Excel di riferimento **non è presente** nel repository né nell'ambiente di
lavoro. Non sono stati inventati dati economici o regole contabili. È stato
realizzato lo strumento riproducibile di reverse engineering, verificato su
fixture sintetica, e la documentazione di impianto con le lacune esplicitamente
contrassegnate.

Vedi [AGENTS.md](AGENTS.md) per le convenzioni di sviluppo e
[docs/implementation-roadmap.md](docs/implementation-roadmap.md) per il piano
delle sei fasi.

## Struttura attuale

```
scripts/analyze_workbook.py              Analizzatore openpyxl (fogli, formule, grafo, anomalie)
tests/test_analyze_workbook.py           Test dell'analyzer (fixture sintetica)
tests/fixtures/generate_synthetic_workbook.py  Generatore fixture sintetica
docs/                                    Documentazione di Fase 1 e piano Fase 2
.github/workflows/excel-analysis.yml     Verifica automatica dell'analyzer
```

La struttura completa `backend/`, `frontend/`, `alembic/`, `docker-compose.yml`
sarà creata nella FASE 2, dopo autorizzazione e completamento dell'analisi sul
workbook reale.

## Analizzare il workbook reale

Posizionare il file `.xlsx` fuori dal repository (es. `/tmp/`) ed eseguire:

```bash
python3 -m venv .venv && .venv/bin/pip install openpyxl pytest
.venv/bin/pytest -q tests/test_analyze_workbook.py
.venv/bin/python scripts/analyze_workbook.py /percorso/Copia\ di\ bozza\ budget\ 2026\ con\ trimestrale\ 1.xlsx \
    --json-out analysis-output/workbook-analysis.json \
    --docs-out docs/excel-analysis
```

Il file `.xlsx` **non va committato** (`.gitignore` lo esclude): può contenere
informazioni riservate. I report JSON/Markdown generati sono anch'essi esclusi
dal versionamento; la documentazione curata viene aggiornata a partire da essi.

## Principio fondamentale

> Un dato deve essere acquisito una sola volta dalla fonte originale e
> successivamente riutilizzato da tutti i moduli applicativi.

Nessun inserimento manuale duplicato, nessun identificativo basato sul numero
di riga Excel, nessun importo in floating point, nessuna correzione automatica
delle anomalie economiche.

## Documentazione

- [Analisi workbook](docs/excel-analysis/workbook-structure.md)
- [Mappa formule](docs/excel-analysis/formula-map.md)
- [Grafo dipendenze](docs/excel-analysis/dependency-graph.md)
- [Regole di budget](docs/business-rules/budget-rules.md)
- [Regole di importazione](docs/business-rules/import-rules.md)
- [Modello dati](docs/architecture/data-model.md)
- [Design di sistema](docs/architecture/system-design.md)
- [Decisioni architetturali](docs/decisions/decision-log.md)
- [Roadmap](docs/implementation-roadmap.md)
