# AGENTS.md — MEX Budget Control

Istruzioni operative per agenti AI e sviluppatori che lavorano su questo
repository. Leggere questo file **prima** di modificare codice o documentazione.

## 1. Stato del progetto

| Fase | Nome | Stato |
|---|---|---|
| 1 | Analisi Excel | **In corso**: toolchain e documentazione di impianto completate; analisi sul workbook reale **bloccata** per assenza del file `Copia di bozza budget 2026 con trimestrale 1.xlsx` |
| 2 | Fondamenta software | Non avviata (piano tecnico in `docs/architecture/system-design.md`) |
| 3 | Importazione | Non avviata |
| 4 | Classificazione | Non avviata |
| 5 | Calcoli e report | Non avviata |
| 6 | Interfaccia e collaudo | Non avviata |

**Regola di ingresso alla Fase 2:** completare l'analisi sul workbook reale
(eseguire `scripts/analyze_workbook.py`, revisionare anomalie e regole con il
Controllore, aggiornare i documenti di `docs/excel-analysis/`), poi attendere
autorizzazione esplicita.

## 2. Architettura del progetto

- **Monolite modulare**, non microservizi. Backend e frontend sono progetti
  separati nello stesso repository, collegati da API REST JSON.
- **Backend**: Python 3.12+, FastAPI, SQLAlchemy 2 (ORM + Core), Alembic,
  Pydantic v2, `decimal.Decimal`, openpyxl, pandas.
- **Database**: PostgreSQL, `NUMERIC(18,2)` per importi, nessun `float`
  per dati monetari.
- **Frontend**: React + TypeScript + Vite + Tailwind CSS.
- **Test**: pytest/httpx (backend e analyzer), Vitest (frontend).
- **Infrastruttura**: Docker + Docker Compose.

Struttura prevista (da realizzare in Fase 2):

```
backend/
  app/{api,core,models,schemas,services,repositories,importers,rules,reports,database}/
  tests/
  alembic/
frontend/
  src/{components,pages,services,hooks,types}/
docs/{architecture,business-rules,excel-analysis,api,decisions}/
scripts/
tests/fixtures/
docker-compose.yml
.env.example
```

La struttura attuale è ridotta alla Fase 1 (`scripts/`, `tests/`, `docs/`).
Eventuali adattamenti alla struttura vanno registrati in
`docs/decisions/decision-log.md`.

## 3. Convenzioni di sviluppo

- **Lingua**: codice, identificativi, commenti tecnici e test in inglese;
  documentazione funzionale e messaggi destinati agli utenti in italiano.
- **Importi**: sempre `Decimal` in Python e `NUMERIC` in PostgreSQL.
  Arrotondamento esplicito (`ROUND_HALF_UP`, 2 decimali per EUR) solo al
  momento della registrazione e della reportistica; mai `float()` su importi.
- **Identità**: chiavi primarie applicative `UUID` (v4/o ID deterministici
  basati su chiave naturale normalizzata). **È vietato** usare il numero di
  riga o colonna Excel come identificativo permanente. La coordinata Excel
  vive solo in `source_cell_mappings` come metadato di provenienza.
- **Provenienza**: ogni dato economico conserva `source_document_id`,
  `external_reference` e, per le importazioni Excel, il mapping
  `(application_id, source_sheet, source_cell, original_formula, rule_code)`.
- **Derivati**: totali, residui, consuntivi e scostamenti sono **calcolati**
  dai dati elementari dal servizio di calcolo; non si memorizzano copie
  indipendenti dei risultati derivati.
- **Modifiche economiche**: ogni INSERT/UPDATE/DELETE su entità economiche
  produce una riga in `audit_log` (vecchio valore, nuovo valore, attore,
  timestamp), senza dati sensibili non necessari nei log applicativi.
- **Anomalie**: rilevate e segnalate, **mai corrette automaticamente**.
- **Commit**: piccoli e descrittivi (`feat:`, `fix:`, `docs:`, `test:`,
  `chore:`). Nessun force push. Lavorare sul branch assegnato; PR con
  descrizione di funzionalità, file modificati, test, limitazioni, decisioni
  aperte.
- **Dati reali**: non committare mai workbook, CSV contabili, `.env`,
  credenziali o dump del database. Usare esclusivamente fixture sintetiche
  con etichetta `SYNTHETIC`.

## 4. Regole di business (sintesi)

Dettaglio in `docs/business-rules/budget-rules.md` e
`docs/business-rules/import-rules.md`.

1. **Acquisizione unica**: ogni fonte è letta una sola volta tramite adapter
   dedicato; checksum SHA-256 + chiave naturale per idempotenza.
2. **Collegamenti inter-foglio**: l'esempio noto dalla specifica è
   `'Budget 2026'!P53 = Foglio1!C78`; va trasformato in regola applicativa
   dopo verifica sul workbook reale. Tutte le relazioni analoghe vanno
   identificate con `scripts/analyze_workbook.py`.
3. **Classificazione deterministica**: AUTOMATICA (regola approvata, senza
   ambiguità), SUGGERITA (proposta da confermare), MANUALE. In assenza di
   regola affidabile lo stato è `DA_CLASSIFICARE`; non si inventano
   associazioni. Nessuna classificazione AI autonoma su dati economici.
4. **Distinzione temporale e contabile**: fattura, competenza, pagamento e
   impegno contrattuale hanno campi e stati distinti. Il flag di ammortamento
   presente in Excel **non** determina da solo il trattamento contabile.
5. **Budget zero**: percentuale di utilizzo non calcolabile come divisione;
   gestione esplicita (`None`/`N/D`) senza `#DIV/0!`.
6. **Revisioni**: `BUDGET_VERSIONS` conserva storico e revisioni; ogni
   `BUDGET_LINE` appartiene a una versione.
7. **Controlli**: duplicati, fornitore mancante, voce mancante, budget
   inesistente, superamento stanziamento, importi negativi anomali, date
   incoerenti, incarichi scaduti, differenze dettaglio/riepilogo, formule
   Excel non valide, riferimenti esterni mancanti.

## 5. Struttura database (prevista)

Entità principali e vincoli in `docs/architecture/data-model.md`:

- `suppliers`, `budget_categories` (gerarchia `parent_id`), `assignments`
- `budget_versions`, `budget_lines`
- `source_documents`, `source_cell_mappings`, `import_batches`
- `transactions`, `allocation_rules`, `transaction_allocations`
- `anomalies`, `audit_log`, `users`

Vincoli chiave: FK con `ON DELETE RESTRICT` sui dati economici, indici su
periodi/fornitori/stati, `UNIQUE` su chiavi naturali di importazione,
`CHECK (amount <> 0)` dove appropriato, `NUMERIC(18,2)` per tutti gli
importi, `UNIQUE (source_document_id, external_reference)` con gestione
esplicita dei duplicati ambigui.

## 6. Comandi di avvio

**Attuale (Fase 1):**

```bash
python3 -m venv .venv
.venv/bin/pip install openpyxl pytest
.venv/bin/pytest -q tests/test_analyze_workbook.py
.venv/bin/python scripts/analyze_workbook.py <file.xlsx> \
    --json-out analysis-output/workbook-analysis.json --docs-out docs/excel-analysis
```

**Previsti (Fase 2, dopo autorizzazione):**

```bash
cp .env.example .env
docker compose up --build
# Backend: http://localhost:8000/docs
# Frontend: http://localhost:5173
```

## 7. Comandi di test

```bash
.venv/bin/pytest -q                    # Fase 1: analyzer; Fase 2+: backend
cd frontend && npm test -- --run      # Fase 2+: Vitest
cd frontend && npm run build          # Fase 2+: build TypeScript/Vite
```

Ogni funzionalità dichiarata completata deve avere test-passanti e criteri di
accettazione verificabili. Non dichiarare completata una funzionalità con test
fallenti.

## 8. Regole per le migrazioni (Fase 2+)

- Una migrazione Alembic per ogni modifica di schema, con `upgrade()` e
  `downgrade()` reversibili.
- Sempre generare la revisione con `alembic revision --autogenerate -m "..."`,
  poi **ispezionare manualmente** il file generato (rimuovere operazioni
  spurie, verificare indici e vincoli, verificare `NUMERIC`).
- Applicare con `alembic upgrade head`; mai modificare una migrazione già
  applicata in un ambiente condiviso: creare una nuova revisione.
- Nessuna cancellazione o riscrittura automatica di dati economici in
  migrazione; eventuali backfill sono script espliciti, revisionati e
  tracciati.

## 9. Procedure di importazione (Fase 3+)

1. Ricezione file (upload o Dropbox di importazione) e salvataggio fuori dal
   repository.
2. Calcolo checksum SHA-256 e creazione di `source_documents`.
3. Identificazione formato e selezione dell'adapter (`excel`, `csv`,
   `accounting_export`).
4. Lettura e normalizzazione (date ISO, importi Decimal, codici fiscali,
   description trim/casefold).
5. Validazione strutturale e registrazione di `anomalies`.
6. Rilevamento duplicati: stesso checksum + stessa chiave naturale su
   **tutti** i documenti già importati, non solo sul file corrente.
7. Classificazione (AUTOMATICA / SUGGERITA / MANUALE / DA_CLASSIFICARE).
8. Salvataggio transazionale e `audit_log`.
9. Report di importazione (lette, accettate, duplicate, scartate, da
   classificare, anomalie).
10. Reversibilità solo tramite procedura controllata con ruolo ADMIN e log
    dell'operazione; mai cancellazione implicita a causa di un re-import.

## 10. Limitazioni note

- **Workbook sorgente assente**: l'analisi delle formule reali, delle
  anomalie effettive e delle regole economiche del file
  `Copia di bozza budget 2026 con trimestrale 1.xlsx` non è ancora stata
  eseguita. L'unico riferimento concreto disponibile è l'esempio della
  specifica `'Budget 2026'!P53 = Foglio1!C78`.
- Nessun dato economico reale è presente nel repository; le fixture sono
  sintetiche ed etichettate.
- Non esistono ancora backend, frontend, database o migrazioni: Fase 2 non avviata.
- Le regole di competenza, capitalizzazione e ammortamento richiedono
  conferma del Controllore (questioni aperte in `docs/decisions/decision-log.md`).
- L'analyzer di Fase 1 è un tool di analisi offline, non ancora integrato
  nell'importer applicativo.
