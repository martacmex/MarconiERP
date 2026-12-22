# Roadmap di implementazione — MEX Budget Control

Piano in sei fasi con dipendenze, criteri di accettazione verificabili e
regola di passaggio («Completa e verifica una fase prima di passare alla
successiva»).

## Stato attuale

- **FASE 1**: parziale — toolchain di analisi, documentazione di impianto,
  test su fixture sintetica e piano Fase 2 completati. **Bloccata** sul punto
  di analisi dei dati reali per assenza del workbook
  `Copia di bozza budget 2026 con trimestrale 1.xlsx` (decisione D-013).
- **FASE 2–6**: non avviate. Attendere autorizzazione esplicita al termine
  della Fase 1.

```mermaid
flowchart LR
    F1[FASE 1 Analisi Excel] --> F2[FASE 2 Fondamenta]
    F2 --> F3[FASE 3 Importazione]
    F3 --> F4[FASE 4 Classificazione]
    F4 --> F5[FASE 5 Calcoli e Report]
    F5 --> F6[FASE 6 Interfaccia e Collaudo]
```

## FASE 1 — Analisi Excel

| # | Attività | Stato | Criterio di accettazione |
|---|---|---|---|
| 1.1 | Analisi repository, README, stato Git, branch | ✅ Completata | Branch `arena/e4da31d5-marconierp`, repo inizialmente vuoto |
| 1.2 | Reperimento workbook | ⛔ Bloccato | File assente; documentato in `workbook-structure.md` e D-013 |
| 1.3 | Tool openpyxl (fogli, celle, formule, unite, nascoste, commenti, link esterni, errori) | ✅ Completato | `scripts/analyze_workbook.py`, 11 test verdi su fixture sintetica |
| 1.4 | Estrazione formule e classificazione nelle 10 categorie | ✅ Completato (motore) | Categorie e regole deterministiche in `formula-map.md` |
| 1.5 | Grafo dipendenze e provenienza | ✅ Completato (motore) | JSON `nodes`/`edges`/`cycles` + DFS inverso |
| 1.6 | Logiche di calcolo e anomalie | ✅ Completato (motore) | 11 controlli automatici implementati e testati |
| 1.7 | Documentazione richiesta + AGENTS.md + decision log | ✅ Completata | Tutti i file prodotti; parti dipendenti dal file marcate |
| 1.8 | Esecuzione sul workbook reale e validazione con Controllore | ⛔ Da fare | Tutti i documenti compilati con dati reali, anomalie confermate |
| 1.9 | Commit e PR | ✅ / ◐ | Commit locale; PR se permessi disponibili |

**Uscita dalla Fase 1**: consegna del file Excel + esecuzione analyzer +
revisione regole/anomalie con il Controllore + autorizzazione Fase 2.

## FASE 2 — Fondamenta software

Vedi piano dettagliato in `docs/architecture/system-design.md` §7.

- Struttura `backend/`, `frontend/`, `docker-compose.yml`, `.env.example`.
- Modelli ORM e migrazione iniziale Alembic.
- Auth + RBAC + `AUDIT_LOG`.
- Skeleton frontend e CI.
- **Accettazione**: `docker compose up --build`, `/health` 200,
  `alembic upgrade head` / `downgrade base`, test backend/frontend verdi.

## FASE 3 — Importazione

- Adapter Excel (inclusa traduzione delle relazioni inter-foglio in regole
  applicative), CSV, export contabile; *preview* prima del salvataggio.
- Normalizzazione `Decimal`, validazione, rilevamento duplicati cross-file,
  report di importazione Excel, annullamento controllato.
- **Accettazione**: doppio import idempotente; duplicati cross-file segnalati;
  nessuna cancellazione automatica; ogni movimento tracciato alla fonte.
- **Test**: importazione Excel/CSV, normalizzazione, duplicati, reversibilità.

## FASE 4 — Classificazione

- Anagrafiche (fornitori, categorie, incarichi), regole di associazione con
  priorità e approvazione, coda di revisione, interfaccia `BudgetClassifier`.
- **Accettazione**: fornitore con incarico unico → `AUTOMATICA`; più incarichi
  → `SUGGERITA` + segnalazione; nessuna regola → `DA_CLASSIFICARE`; ogni
  allocazione conserva regola, data, origine, approvazione.
- **Test**: classificazione automatica/suggested/manuale, ambiguità, audit.

## FASE 5 — Calcoli e report

- `BudgetCalculator`: consuntivi mensili/trimestrali/annuali, residui,
  scostamenti, percentuale utilizzo (budget zero → `N/D`), costi operativi
  e capitalizzabili; distinzione fatture/competenza/pagamenti/impegni.
- Controlli automatici (§10 specifica) e report mensili/trimestrali/annuali,
  per categoria, fornitore, incarico + export Excel.
- **Accettazione**: confronto con formule Excel **valide** su dataset
  sintetico, differenze documentate, nessun risultato derivato memorizzato.
- **Test**: aggregazioni, residuo, budget zero, importi negativi, versionamento,
  confronto con Excel.

## FASE 6 — Interfaccia e collaudo

- Dashboard, Budget, Importazioni, Movimenti (filtri), Classificazione, Report.
- **Accettazione**: tutti i flussi utilizzabili con i tre ruoli, dati
  corretti, anteprima/validazione import, gestione anomalie, export Excel,
  test integrati backend/frontend verdi.

## Criteri di accettazione trasversali

1. Nessuna funzionalità è dichiarata completata se i relativi test falliscono.
2. Ogni funzionalità ha criteri verificabili e documentazione aggiornata.
3. Nessun dato economico reale è committato.
4. Ogni decisione funzionale non deducibile dal workbook è registrata come
   questione aperta in `docs/decisions/decision-log.md`.
5. PR descrive: funzionalità, file modificati, test eseguiti, limitazioni,
   decisioni aperte.
