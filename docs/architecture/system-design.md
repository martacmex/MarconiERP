# Design di sistema e piano tecnico FASE 2 — FASE 1

**Stato: progettazione approvata per l'implementazione; Fase 2 non avviata.**

## 1. Principi architetturali

1. **Monolite modulare**: un solo backend FastAPI con moduli per dominio
   (`importers`, `rules`, `services/calculations`, `reports`, `api`),
   un solo database PostgreSQL, un solo frontend React. Nessun microservizio.
2. **Fonte unica di verità**: `SOURCE_DOCUMENTS` → `TRANSACTIONS` →
   `TRANSACTION_ALLOCATIONS` → calcoli derivati on-demand.
3. **Determinismo economico**: nessun calcolo o associazione opaca; ogni regola
   ha codice, priorità, stato di approvazione e tracciamento in `AUDIT_LOG`.
4. **Anomalie non distruttive**: il sistema segnala, non corregge dati
   economici in automatico.

## 2. Componenti

```mermaid
flowchart LR
    subgraph Sources
        XLSX[Excel .xlsx]
        CSV[CSV]
        ACC[Export contabile]
    end
    subgraph Backend[FastAPI monolite modulare]
        ADAPTERS[importers/adapters]
        NORM[Normalizzazione + Validazione]
        DEDUP[Rilevamento duplicati]
        CLASS[rules/Classificatore deterministico]
        CALC[services/Calcolo budget]
        REPORT[reports/Report + Export Excel]
        API[api/ REST + RBAC + Audit]
    end
    DB[(PostgreSQL)]
    subgraph Frontend[React + TS + Vite + Tailwind]
        UI[Dashboard / Budget / Importazioni / Movimenti / Classificazione / Report]
    end

    XLSX --> ADAPTERS
    CSV --> ADAPTERS
    ACC --> ADAPTERS
    ADAPTERS --> NORM --> DEDUP --> CLASS --> DB
    DB --> CALC --> REPORT --> API
    API --> UI
    UI --> API
```

### Moduli backend (previsti)

| Modulo | Responsabilità |
|---|---|
| `app/core/` | Configurazione Pydantic Settings, sicurezza (JWT/sessioni, argon2), logging strutturato senza dati sensibili, errori |
| `app/database/` | Engine SQLAlchemy 2, `Base`, sessione, dependency `get_db` |
| `app/models/` | Entità ORM (§ modello dati) |
| `app/schemas/` | DTO Pydantic v2 (input/output, `Decimal` -> stringa JSON per precisione) |
| `app/repositories/` | Query riusabili, nessuna logica di business |
| `app/importers/` | `base.py` (interfaccia `SourceAdapter`), `excel.py`, `csv.py`, `accounting_export.py`, `pipeline.py` (11 passi), `normalization.py`, `deduplication.py` |
| `app/rules/` | `classifier.py` (AUTOMATICA/SUGGERITA/MANUALE/DA_CLASSIFICARE), `llm_interface.py` (interfaccia futura, **nessuna scrittura autonoma**) |
| `app/services/` | `budget_calculator.py`, `anomaly_detector.py`, `audit.py`, `import_service.py`, `auth.py` |
| `app/reports/` | Riepiloghi mensili/trimestrali/annuali/per categoria/fornitore/incarico, export Excel (openpyxl) |
| `app/api/` | Router REST versionati (`/api/v1/...`), middleware RBAC e audit |
| `alembic/` | Migrazioni versionate |

### Moduli frontend (previsti)

`src/pages/` (Dashboard, Budget, Importazioni, Movimenti, Classificazione,
Report, Login), `src/components/` (tabella dati, filtri, badge stato/anomalia,
upload e anteprima import), `src/services/` (client API tipizzato),
`src/hooks/`, `src/types/` (tipi generati dai contract API).

## 3. Contratto API REST (piano, Fase 2+)

| Metodo | Percorso | Ruoli | Funzione |
|---|---|---|---|
| POST | `/api/v1/auth/login` | tutti | Autenticazione |
| GET | `/api/v1/me` | tutti | Profilo e ruolo |
| GET | `/api/v1/dashboard` | ADMIN, CONTROLLER, VIEWER | KPI: budget, consuntivo, residuo, utilizzo, non classificati, scostamenti |
| GET/POST/PATCH | `/api/v1/suppliers` | ADMIN, CONTROLLER (GET: +VIEWER) | Anagrafiche fornitori |
| GET/POST | `/api/v1/categories` | ADMIN, CONTROLLER (GET: +VIEWER) | Categorie economiche |
| GET/POST/PATCH | `/api/v1/assignments` | ADMIN, CONTROLLER (GET: +VIEWER) | Incarichi e contratti |
| GET/POST | `/api/v1/budget-versions` | ADMIN, CONTROLLER (GET: +VIEWER) | Versioni e revisioni |
| GET/POST/PATCH | `/api/v1/budget-lines` | ADMIN, CONTROLLER (GET: +VIEWER) | Voci di budget |
| POST | `/api/v1/imports/preview` | ADMIN, CONTROLLER | Anteprima e validazione prima del salvataggio |
| POST | `/api/v1/imports` | ADMIN, CONTROLLER | Importazione idempotente |
| GET | `/api/v1/imports/{id}/report` | ADMIN, CONTROLLER, VIEWER | Report di importazione |
| POST | `/api/v1/imports/{id}/reverse` | ADMIN | Annullamento controllato |
| GET | `/api/v1/transactions` | ADMIN, CONTROLLER, VIEWER | Elenco con filtri periodo/fornitore/categoria/stato/voce |
| GET | `/api/v1/classification/queue` | ADMIN, CONTROLLER | Movimenti `DA_CLASSIFICARE`/`SUGGERITA` |
| POST | `/api/v1/classification/allocations` | ADMIN, CONTROLLER | Approvazione manuale allocazione |
| GET/POST/PATCH | `/api/v1/allocation-rules` | ADMIN, CONTROLLER | Regole di associazione |
| GET | `/api/v1/reports/{period_type}` | ADMIN, CONTROLLER, VIEWER | Riepiloghi mensili/trimestrali/annuali/categoria/fornitore/incarico |
| GET | `/api/v1/reports/{period_type}/xlsx` | ADMIN, CONTROLLER, VIEWER | Export Excel |
| GET | `/api/v1/anomalies` | ADMIN, CONTROLLER, VIEWER | Anomalie e stati |
| GET | `/api/v1/audit-log` | ADMIN | Tracciabilità |

Importi JSON come stringhe decimali (`"1234.56"`) per evitare perdita di
precisione nel trasporto. Paginazione su tutti gli elenchi.

## 4. Motore di calcolo (Fase 5)

Servizio puro `BudgetCalculator`, senza stato derivato persistito:

```
budget_annual(v, line)     = line.annual_amount
consuntivo_mensile(v, m, line) = Σ allocations.allocated_amount
                                  where allocation.budget_line = line
                                    and transaction.accounting_date in m
consuntivo_trimestrale     = Σ 3 consuntivi mensili
consuntivo_annuale         = Σ 12 consuntivi mensili
residuo                    = budget_annual − consuntivo_attribuito
scostamento                = consuntivo_attribuito − budget_annual   (da confermare OQ-04)
percentuale_utilizzo       = consuntivo / budget if budget != 0 else None (N/D)
costi_operativi            = Σ voci con trattamento OPEX approvato
costi_in_ammortamento      = Σ voci con trattamento CAPEX approvato
```

Regole di competenza e capitalizzazione configurabili e approvabili
(`capitalization_flag` Excel non è sufficiente, cfr. BR-10). Fatture,
competenza, pagamenti e impegni restano separati (BR-12).

## 5. Sicurezza e tracciabilità

- **Ruoli**: `ADMIN` (configurazioni, utenti, annullamento import),
  `CONTROLLER` (import, classificazione, budget), `VIEWER` (sola lettura).
- **Autenticazione**: password hash con argon2; token firmati con scadenza;
  nessun segreto nel codice, tutto da `.env` (escluso dal repo).
- **Audit**: decoratore/dependency che registra ogni mutazione economica in
  `audit_log` con `old_value`/`new_value` e attore; log applicativi senza
  importi o dati personali non necessari.
- **Dati**: nessun workbook reale né CSV contabile nel repository; fixture
  sintetiche nei test.

## 6. Infrastruttura (Fase 2)

`docker-compose.yml` con servizi `db` (PostgreSQL 16, volume persistente,
healthcheck), `backend` (FastAPI + uvicorn, `alembic upgrade head` all'avvio
opzionale), `frontend` (Vite dev o build + nginx). Binding `0.0.0.0`,
origin/host allowlist estesa per il preview environment. `.env.example`
con variabili senza valori reali:
`DATABASE_URL`, `SECRET_KEY`, `ACCESS_TOKEN_EXPIRE_MINUTES`,
`APP_ENV`, `CORS_ORIGINS`, `UPLOAD_DIR`.

## 7. Piano tecnico della FASE 2 (da eseguire dopo autorizzazione)

Obiettivo: fondamenta software eseguibili, testate e migrabili, **senza**
ancora logica economica di importazione/calcolo.

| # | Attività | File / output | Criterio di accettazione |
|---|---|---|---|
| 2.1 | Struttura repo e configurazioni | `backend/`, `frontend/`, `docker-compose.yml`, `.env.example`, `.gitignore`, `pyproject.toml`, `requirements.txt`, `package.json` | `docker compose config` valido; nessun segreto nel repo |
| 2.2 | Backend minimo | `app/main.py`, `app/core/config.py`, `app/database/session.py`, `/health`, `/api/v1/me` | `pytest backend/tests` verde; `/health` risponde 200 |
| 2.3 | Modelli ORM completi | `app/models/*.py` secondo `data-model.md` | `alembic check` / import modelli senza errori |
| 2.4 | Migrazione iniziale | `alembic/env.py`, `alembic/versions/0001_initial.py` | `alembic upgrade head` e `downgrade base` su DB pulito |
| 2.5 | Autenticazione e RBAC | `app/core/security.py`, `app/api/deps.py`, `users`, `audit_log` | Test ruoli ADMIN/CONTROLLER/VIEWER con httpx |
| 2.6 | Schemi Pydantic e CRUD anagrafiche | `app/schemas/`, `app/api/v1/` | Test creazione fornitore/categoria/incarico/versione/voce |
| 2.7 | Frontend skeleton | `frontend/src/` (Vite + TS + Tailwind, layout, login, navigazione) | `npm run build` e `npm test -- --run` verdi |
| 2.8 | CI | `.github/workflows/ci.yml` (analyzer + backend + frontend + lint/build) | Tutti i job verdi |

**Dipendenza**: i dettagli di `assignment_type`, `supplier_type` e le
relazioni effettive fra `Foglio1` e `Budget 2026` vanno confermati sul workbook
reale prima di chiudere 2.3/2.4; in assenza, i campi restano enumerazioni
estendibili e marcate come aperte nel decision log.

## 8. Criteri di accettazione generali

- Ogni endpoint protetto secondo il ruolo; nessuna password nel codice.
- `NUMERIC`/`Decimal` su ogni importo; test specifico di precisione.
- Migrazioni reversibili e ispezionate.
- Documentazione aggiornata (`AGENTS.md`, `docs/decisions/decision-log.md`).
