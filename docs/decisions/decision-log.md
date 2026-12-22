# Decision Log — MEX Budget Control

Registro delle decisioni architetturali e funzionali. **Non cambiare arbitrariamente**
stack, schema dati o convenzioni già approvate: ogni variazione richiede una
nuova decisione con motivazione e impatto.

Formato: `D-xxx` = decisione presa; `OQ-xx` = questione aperta (richiede
verifica sul workbook reale o approvazione del Controllore).

## 1. Decisioni prese

| ID | Data | Decisione | Motivazione | Stato |
|---|---|---|---|---|
| D-001 | 2026-12-22 | Stack: Python 3.12+, FastAPI, SQLAlchemy 2, Alembic, Pydantic v2, PostgreSQL; React, TypeScript, Vite, Tailwind; pytest/httpx/Vitest; Docker Compose | Specifica §4 | Approvata |
| D-002 | 2026-12-22 | Monolite modulare con backend e frontend separati, API REST, nessun microservizio | Specifica §4: semplicità di manutenzione anche da agenti AI | Approvata |
| D-003 | 2026-12-22 | Importi esclusivamente `Decimal` (Python) e `NUMERIC(18,2)` (PostgreSQL); JSON con stringhe decimali | Specifica §6: nessun floating point per importi monetari | Approvata |
| D-004 | 2026-12-22 | ID applicativi UUID indipendenti; numero di riga/colonna Excel conservato **solo** come metadato in `source_cell_mappings` | Specifica §3: la riga Excel non è identificativo permanente | Approvata |
| D-005 | 2026-12-22 | Import engine ad adapter (Excel, CSV, export contabile), pipeline in 11 passi, idempotenza via SHA-256 + chiave naturale cross-file | Specifica §7: nessuna API contabile presunta; duplicati anche tra file diversi | Approvata |
| D-006 | 2026-12-22 | Classificazione deterministica (AUTOMATICA/SUGGERITA/MANUALE/DA_CLASSIFICARE); interfaccia per futuro classificatore LLM senza scrittura autonoma | Specifica §8: non introdurre AI che modifichi dati economici | Approvata |
| D-007 | 2026-12-22 | Totali, residui e scostamenti calcolati dai dati elementari, non memorizzati come copie indipendenti | Specifica §9 | Approvata |
| D-008 | 2026-12-22 | Campi/stati distinti per fattura, competenza, pagamento e impegno contrattuale; `capitalization_flag` Excel non vincolante per la contabilità | Specifica §9 | Approvata |
| D-009 | 2026-12-22 | Anomalie mai corrette automaticamente: stato `DA_VERIFICARE` e revisione umana | Specifica §10 | Approvata |
| D-010 | 2026-12-22 | Workbook reale e documenti contabili esclusi dal repo; test con fixture sintetiche etichettate | Specifica §12: riservatezza | Approvata |
| D-011 | 2026-12-22 | Ruoli `ADMIN`, `CONTROLLER`, `VIEWER` + `AUDIT_LOG` su ogni modifica economica; password mai nel codice | Specifica §12 | Approvata |
| D-012 | 2026-12-22 | FASE 1 realizzata con analyzer openpyxl riproducibile (`scripts/analyze_workbook.py`), verificato su fixture sintetica; documentazione curata distinta dai report `.generated.md` | Consente di completare l'analisi non appena il workbook è disponibile, senza inventare dati | Approvata |
| D-013 | 2026-12-22 | **L'analisi sul workbook reale è sospesa**: file `Copia di bozza budget 2026 con trimestrale 1.xlsx` non presente nel workspace né su GitHub. Nessun dato economico ricostruito | Specifica: «Non inventare informazioni economiche o regole contabili» | **APERTA** — richiede il file |
| D-014 | 2026-12-22 | Non avviare FASE 2 prima del completamento della FASE 1 e di autorizzazione esplicita | Specifica §16/§17 | Approvata |

## 2. Questioni aperte

| ID | Questione | Origine | Azione richiesta |
|---|---|---|---|
| OQ-01 | Il workbook contiene collegamenti esterni, macro o file collegati? | Specifica §3 | Eseguire analyzer sul file reale; richiedere i file collegati |
| OQ-02 | Quali celle sono dettaglio elementare e quali riepiloghi derivati? | Specifica §3, §9 | Classificare le dipendenze dal grafo reale |
| OQ-03 | Righe/colonne nascoste e commenti contengono regole vincolanti? | Specifica §3 | Revisione con Controllore |
| OQ-04 | Definizione e segno di «residuo» e «scostamento» (effettivo vs impegnato)? | Specifica §9 | Conferma su formule reali + Controllore |
| OQ-05 | Le registrazioni mensili rappresentano fatture, competenza o pagamenti? | Specifica §9 | Conferma su colonne/intestazioni reali |
| OQ-06 | Regole approvate di capitalizzazione/ammortamento e decorrenza | Specifica §9 | Conferma del Controllore |
| OQ-07 | Mappatura «tipologie di incarico» → `BUDGET_CATEGORIES` | Specifica §2, §6 | Conferma su valori reali |
| OQ-08 | Gestione di voci con budget pari a zero nei riepiloghi | Specifica §9 | Conferma del Controllore (default proposto: `N/D`) |
| OQ-09 | Il `Foglio1` contiene identificativi fornitore o solo descrizioni? | Modello dati | Verifica struttura colonne `Foglio1` |
| OQ-10 | Una `budget_line` può collegarsi a più incarichi? | Modello dati | Verifica cardinalità su righe reali |
| OQ-11 | Supporto multivaluta o solo EUR? | Modello dati | Conferma del Controllore |
| OQ-12 | Quali sono le chiavi naturali di riconoscimento duplicati nei file contabili? | Specifica §7 | Verifica export contabili reali |

## 3. Regola di modifica

Per cambiare una decisione approvata: aggiungere una nuova riga `D-xxx` che
richiami la precedente, descrivere impatto su schema/API/test e aggiornare
`AGENTS.md` e i documenti interessati. Non riscrivere silenziosamente le
decisioni precedenti.
