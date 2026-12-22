# Modello dati — MEX Budget Control — FASE 1

**Stato: progettazione (da implementare in Fase 2 con Alembic).**
Il modello deriva dalla specifica funzionale e dalle regole di dominio; le
cardinalità effettive fra fornitori, incarichi e voci di budget saranno
confermate sul workbook reale (§ Questioni aperte).

## 1. Convenzioni transversali

- Tutte le tabelle hanno `id UUID PRIMARY KEY DEFAULT gen_random_uuid()`,
  `created_at TIMESTAMPTZ NOT NULL DEFAULT now()`, `updated_at TIMESTAMPTZ NOT NULL DEFAULT now()`.
- **Importi**: `NUMERIC(18,2) NOT NULL` (EUR), mai `FLOAT`/`REAL`; in Python
  sempre `decimal.Decimal`. Percentuali e aliquote: `NUMERIC(9,4)`.
- **Date**: `DATE` per date contabili; `TIMESTAMPTZ` per audit e import.
- **Integrità**: `FOREIGN KEY ... ON DELETE RESTRICT` su entità economiche;
  `ON DELETE SET NULL` solo su campi opzionali di classificazione; deletion
  logica (`active`/`status`) dove lo storico è rilevante.
- **Indici**: su chiavi naturali, FK, date contabili e stati; indice unico
  per l'idempotenza.
- **Identità indipendente da Excel**: nessuna colonna chiave basata su numero
  di riga. La provenienza Excel è conservata in `source_cell_mappings`.

## 2. Diagramma ER (sintesi)

```mermaid
erDiagram
    USERS ||--o{ AUDIT_LOG : performs
    SUPPLIERS ||--o{ ASSIGNMENTS : has
    SUPPLIERS ||--o{ TRANSACTIONS : issues
    BUDGET_CATEGORIES |o--o{ BUDGET_CATEGORIES : parent
    BUDGET_CATEGORIES ||--o{ BUDGET_LINES : classifies
    BUDGET_VERSIONS ||--o{ BUDGET_LINES : contains
    ASSIGNMENTS |o--o{ BUDGET_LINES : funds
    BUDGET_LINES ||--o{ ALLOCATION_RULES : target
    SUPPLIERS |o--o{ ALLOCATION_RULES : scoped
    SOURCE_DOCUMENTS ||--o{ TRANSACTIONS : origin
    SOURCE_DOCUMENTS ||--o{ SOURCE_CELL_MAPPINGS : origin
    SOURCE_DOCUMENTS ||--o{ IMPORT_BATCHES : reports
    TRANSACTIONS ||--o{ TRANSACTION_ALLOCATIONS : allocated_by
    BUDGET_LINES ||--o{ TRANSACTION_ALLOCATIONS : receives
    ALLOCATION_RULES |o--o{ TRANSACTION_ALLOCATIONS : applied
    ANOMALIES }o--o{ SOURCE_DOCUMENTS : detected_on
```

## 3. Entità principali (specifica §6)

### `suppliers` — Anagrafica fornitori

| Colonna | Tipo | Vincoli |
|---|---|---|
| `id` | UUID | PK |
| `name` | VARCHAR(255) | NOT NULL |
| `vat_number` | VARCHAR(32) | NULL, pattern validato, index |
| `tax_code` | VARCHAR(32) | NULL, index |
| `supplier_type` | VARCHAR(32) | NOT NULL (`PERSON`, `COMPANY`, `OTHER` — valori da confermare sul workbook) |
| `active` | BOOLEAN | NOT NULL DEFAULT TRUE |
| `created_at`, `updated_at` | TIMESTAMPTZ | NOT NULL |

Indice unico parziale su `upper(trim(name))` WHERE `active` (per prevenire
duplicazioni anagrafiche); `CHECK (vat_number IS NOT NULL OR tax_code IS NOT NULL)`.

### `budget_categories` — Categorie economiche

| Colonna | Tipo | Vincoli |
|---|---|---|
| `id` | UUID | PK |
| `code` | VARCHAR(32) | NOT NULL, UNIQUE |
| `name` | VARCHAR(255) | NOT NULL |
| `parent_id` | UUID | FK → `budget_categories.id` ON DELETE RESTRICT |
| `description` | TEXT | NULL |
| `active` | BOOLEAN | NOT NULL DEFAULT TRUE |

`CHECK (parent_id IS NULL OR parent_id <> id)`; indice su `parent_id`.

### `assignments` — Incarichi e contratti

| Colonna | Tipo | Vincoli |
|---|---|---|
| `id` | UUID | PK |
| `supplier_id` | UUID | FK → `suppliers.id` ON DELETE RESTRICT, NOT NULL |
| `description` | TEXT | NOT NULL |
| `assignment_type` | VARCHAR(64) | NOT NULL (tipologie da confermare sul workbook) |
| `start_date` | DATE | NULL |
| `end_date` | DATE | NULL |
| `contractual_amount` | NUMERIC(18,2) | NULL, `CHECK (>= 0)` — **impegno contrattuale**, distinto da fatture e pagamenti |
| `status` | VARCHAR(32) | NOT NULL (`DRAFT`, `ACTIVE`, `EXPIRED`, `TERMINATED`) |
| `notes` | TEXT | NULL |

`CHECK (end_date IS NULL OR start_date IS NULL OR end_date >= start_date)`;
indici su `(supplier_id, status)`, `end_date`.

### `budget_versions` — Versioni del budget

| Colonna | Tipo | Vincoli |
|---|---|---|
| `id` | UUID | PK |
| `fiscal_year` | INTEGER | NOT NULL, `CHECK (1900 <= fiscal_year <= 2100)` |
| `version_number` | INTEGER | NOT NULL, `CHECK (version_number >= 1)` |
| `status` | VARCHAR(32) | NOT NULL (`DRAFT`, `APPROVED`, `SUPERSEDED`) |
| `approval_date` | DATE | NULL |
| `created_at` | TIMESTAMPTZ | NOT NULL |

`UNIQUE (fiscal_year, version_number)`; indice parziale unico su
`fiscal_year` WHERE `status = 'APPROVED'` (una sola versione approvata per
esercizio).

### `budget_lines` — Voci di budget

| Colonna | Tipo | Vincoli |
|---|---|---|
| `id` | UUID | PK |
| `budget_version_id` | UUID | FK → `budget_versions.id` ON DELETE RESTRICT, NOT NULL |
| `category_id` | UUID | FK → `budget_categories.id` ON DELETE RESTRICT, NULL |
| `assignment_id` | UUID | FK → `assignments.id` ON DELETE RESTRICT, NULL |
| `description` | TEXT | NOT NULL |
| `annual_amount` | NUMERIC(18,2) | NOT NULL DEFAULT 0, `CHECK (>= 0)` salvo regole approvate |
| `capitalization_flag` | BOOLEAN | NOT NULL DEFAULT FALSE (**indicazione**, non trattamento contabile definitivo) |
| `notes` | TEXT | NULL |

Indici su `(budget_version_id, category_id)`, `assignment_id`.
Chiave applicativa stabile per il riconoscimento fra revisioni:
`natural_key = hash(fiscal_year, category_id, assignment_id, normalized_description)`
(mai coordinata Excel).

### `source_documents` — Documenti di origine

| Colonna | Tipo | Vincoli |
|---|---|---|
| `id` | UUID | PK |
| `source_type` | VARCHAR(32) | NOT NULL (`EXCEL`, `CSV`, `ACCOUNTING_EXPORT`) |
| `original_filename` | VARCHAR(512) | NOT NULL |
| `checksum` | CHAR(64) | NOT NULL (SHA-256) |
| `imported_at` | TIMESTAMPTZ | NOT NULL DEFAULT now() |
| `import_status` | VARCHAR(32) | NOT NULL (`RECEIVED`, `VALIDATED`, `IMPORTED`, `FAILED`, `REVERSED`) |
| `metadata` | JSONB | NOT NULL DEFAULT '{}' (fogli, dimensioni, categoria, righe) |

`UNIQUE (source_type, checksum)` per l'idempotenza a livello di file.

### `transactions` — Movimenti economici

| Colonna | Tipo | Vincoli |
|---|---|---|
| `id` | UUID | PK |
| `source_document_id` | UUID | FK → `source_documents.id` ON DELETE RESTRICT, NOT NULL |
| `external_reference` | VARCHAR(128) | NULL (protocollo / riga origine) |
| `supplier_id` | UUID | FK → `suppliers.id` ON DELETE RESTRICT, NULL |
| `document_date` | DATE | NULL (data fattura/documento) |
| `accounting_date` | DATE | NULL (competenza) |
| `payment_date` | DATE | NULL (pagamento) |
| `description` | TEXT | NOT NULL |
| `amount` | NUMERIC(18,2) | NOT NULL |
| `currency` | CHAR(3) | NOT NULL DEFAULT 'EUR' |
| `transaction_type` | VARCHAR(32) | NOT NULL (`INVOICE`, `ACCRUAL`, `PAYMENT`, `CREDIT_NOTE`, `OTHER`) |
| `status` | VARCHAR(32) | NOT NULL (`RAW`, `DA_CLASSIFICARE`, `CLASSIFIED`, `REVIEWED`, `RECONCILED`, `ANOMALOUS`) |

`natural_key_hash CHAR(64)` calcolato su `(source_type, external_reference,
document_date, supplier_key, amount, normalized_description)` per
rilevamento duplicati **cross-file**; indice su `(natural_key_hash)`,
`(accounting_date, status)`, `supplier_id`.
`CHECK (document_date IS NULL OR payment_date IS NULL OR payment_date >= document_date)`
(altre incoerenze segnalate come anomalie, non bloccate in automatico).

### `allocation_rules` — Regole di associazione automatica

| Colonna | Tipo | Vincoli |
|---|---|---|
| `id` | UUID | PK |
| `name` | VARCHAR(255) | NOT NULL |
| `priority` | INTEGER | NOT NULL, `CHECK (priority >= 0)` |
| `supplier_id` | UUID | FK → `suppliers.id` ON DELETE RESTRICT, NULL |
| `description_pattern` | VARCHAR(512) | NULL (pattern letterale/regex semplice) |
| `target_budget_line_id` | UUID | FK → `budget_lines.id` ON DELETE RESTRICT, NULL |
| `active` | BOOLEAN | NOT NULL DEFAULT TRUE |
| `created_at` | TIMESTAMPTZ | NOT NULL |
| `approved` | BOOLEAN | NOT NULL DEFAULT FALSE (solo regole approvate producono `AUTOMATICA`) |

`CHECK (supplier_id IS NOT NULL OR description_pattern IS NOT NULL)`;
indice su `(priority, active)`.

### `transaction_allocations` — Associazioni movimenti ↔ voci

| Colonna | Tipo | Vincoli |
|---|---|---|
| `id` | UUID | PK |
| `transaction_id` | UUID | FK → `transactions.id` ON DELETE RESTRICT, NOT NULL |
| `budget_line_id` | UUID | FK → `budget_lines.id` ON DELETE RESTRICT, NOT NULL |
| `allocated_amount` | NUMERIC(18,2) | NOT NULL, `CHECK (allocated_amount <> 0)` |
| `allocation_method` | VARCHAR(32) | NOT NULL (`AUTOMATICA`, `SUGGERITA`, `MANUALE`) |
| `rule_id` | UUID | FK → `allocation_rules.id` ON DELETE SET NULL, NULL |
| `reviewed` | BOOLEAN | NOT NULL DEFAULT FALSE |
| `approved_by` | UUID | FK → `users.id` ON DELETE SET NULL, NULL |
| `approved_at` | TIMESTAMPTZ | NULL |
| `created_at` | TIMESTAMPTZ | NOT NULL |

Indice su `(transaction_id)`, `(budget_line_id)`;
`CHECK (allocation_method = 'MANUALE' OR rule_id IS NOT NULL)`.

### `audit_log` — Tracciabilità

| Colonna | Tipo | Vincoli |
|---|---|---|
| `id` | BIGSERIAL | PK |
| `entity_type` | VARCHAR(64) | NOT NULL |
| `entity_id` | UUID | NOT NULL |
| `action` | VARCHAR(32) | NOT NULL (`CREATE`, `UPDATE`, `DELETE`, `APPROVE`, `IMPORT`, `REVERSE`) |
| `old_value` | JSONB | NULL (dati sensibili oscurati) |
| `new_value` | JSONB | NULL |
| `actor_id` | UUID | FK → `users.id` ON DELETE SET NULL, NULL |
| `timestamp` | TIMESTAMPTZ | NOT NULL DEFAULT now() |

Indice su `(entity_type, entity_id, timestamp)`, `timestamp`.

## 4. Entità di supporto necessarie

### `users` — Autenticazione e ruoli

`id UUID PK`, `email VARCHAR(255) UNIQUE NOT NULL`, `password_hash VARCHAR(255) NOT NULL`
(argon2/bcrypt, **mai** password in chiaro), `role VARCHAR(16) NOT NULL`
(`ADMIN`, `CONTROLLER`, `VIEWER`), `active BOOLEAN NOT NULL DEFAULT TRUE`,
`last_login_at TIMESTAMPTZ NULL`, timestamps.

### `source_cell_mappings` — Ponte Excel ↔ ID applicativi

Conserva la mappatura richiesta dalla specifica §3 senza usare la riga Excel
come chiave:

| Colonna | Tipo | Vincoli |
|---|---|---|
| `id` | UUID | PK |
| `application_entity_type` | VARCHAR(64) | NOT NULL (`BUDGET_LINE`, `TRANSACTION`, `SUMMARY_CELL`) |
| `application_id` | UUID | NOT NULL (FK polimorfica non applicabile: integrità verificata a livello di servizio) |
| `source_document_id` | UUID | FK → `source_documents.id` ON DELETE RESTRICT |
| `source_sheet` | VARCHAR(255) | NOT NULL (es. `Budget 2026`, `Foglio1`) |
| `source_cell` | VARCHAR(32) | NOT NULL (es. `P53`, `C78`) |
| `original_formula` | TEXT | NULL (es. `=Foglio1!C78`) |
| `business_rule_code` | VARCHAR(64) | NULL (es. `XREF-TRANSFER`) |
| `source_value_hash` | CHAR(64) | NULL (per rilevare modifiche del file sorgente) |

`UNIQUE (source_document_id, source_sheet, source_cell)`; indice su
`(application_entity_type, application_id)`.

### `import_batches` — Report di importazione

`id UUID PK`, `source_document_id UUID FK`, `adapter VARCHAR(64)`,
`records_read INTEGER`, `records_accepted INTEGER`, `records_duplicate INTEGER`,
`records_rejected INTEGER`, `records_to_classify INTEGER`,
`anomaly_count INTEGER`, `started_at`, `finished_at`, `status VARCHAR(32)`,
`report_metadata JSONB`.

### `anomalies` — Anomalie rilevate

`id UUID PK` (con `anomaly_code VARCHAR(64) UNIQUE` deterministico),
`kind VARCHAR(64) NOT NULL`, `description TEXT NOT NULL`,
`severity VARCHAR(16) NOT NULL` (`HIGH`, `MEDIUM`, `LOW`, `INFO`),
`origin VARCHAR(512) NOT NULL` (file/cella/entità),
`status VARCHAR(32) NOT NULL DEFAULT 'DA_VERIFICARE'`,
`detected_at TIMESTAMPTZ NOT NULL DEFAULT now()`,
`resolved_at TIMESTAMPTZ NULL`, `resolved_by UUID FK → users.id`,
`source_document_id UUID FK → source_documents.id NULL`,
`entity_type VARCHAR(64) NULL`, `entity_id UUID NULL`.

Indice su `(status, severity, detected_at)`.

## 5. Regole di integrità e coerenza economica

1. La somma di `transaction_allocations.allocated_amount` per una
   `transaction` non può superare `transactions.amount` (controllo di servizio,
   non solo DB constraint, perché le allocazioni possono essere parziali e
   revisionate).
2. Una `transaction` con `status = CLASSIFIED` deve avere almeno una
   `transaction_allocations`.
3. Una `transaction_allocations` può riferirsi solo a `budget_lines` la cui
   `budget_version.fiscal_year` coincida con l'esercizio di competenza del
   movimento, salvo eccezioni approvate e registrate.
4. `BUDGET_CATEGORIES` non può formare cicli di `parent_id`.
5. Nessun totale derivato è persistito: residui, scostamenti, consuntivi
   mensili/trimestrali/annuali sono calcolati dal servizio di calcolo (Fase 5).

## 6. Questioni aperte sullo schema

- **OQ-09**: Relazione effettiva fra `Foglio1` e anagrafiche dei fornitori:
  il `Foglio1` contiene identificativi fornitore o solo descrizioni?
- **OQ-10**: Una `budget_line` può essere collegata a più incarichi o solo a
  uno? (In caso affermativo si introdurrà una tabella di ponte
  `budget_line_assignments` nella Fase 2.)
- **OQ-11**: Serve il supporto a più valute o solo EUR? (Attualmente
  `currency CHAR(3) DEFAULT 'EUR'` senza tassi di cambio.)
