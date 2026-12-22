# Regole di business — Importazione — FASE 1

**Stato: bozza di impianto derivata dalla specifica funzionale.**
L'analisi delle registrazioni reali del workbook non è stata eseguita (file
assente). Esempi concreti sono disponibili solo dove la specifica li fornisce;
tutti gli altri sono marcati `DA CONFERMARE SU FILE REALE`.

## 1. Architettura ad adapter

Ogni fonte ha un adapter dedicato che implementa l'interfaccia comune
`SourceAdapter`:

```
SourceAdapter
  ├── identify(path, metadata) -> FormatInfo
  ├── read(path) -> Iterable[RawRecord]
  ├── normalize(raw) -> NormalizedRecord
  └── validate(normalized) -> list[ValidationIssue]
```

Adapter previsti: `ExcelWorkbookAdapter` (openpyxl/pandas, con gestione delle
relazioni inter-foglio), `CsvAdapter`, `AccountingExportAdapter` (formati
strutturati di esportazione contabile, **senza presumere API disponibili**),
e un punto di estensione per fonti future. Il `SourceDocument` conserva
`source_type`, `original_filename`, `checksum` SHA-256, `imported_at`,
`import_status`, `metadata` (JSON).

## 2. Sequenza obbligatoria di importazione (11 passi)

| # | Passo | Regola | Tracciabilità |
|---|---|---|---|
| 1 | Ricezione del file | Upload o area di importazione; il file originale non è mai committato | `source_documents.original_filename` |
| 2 | Calcolo checksum | SHA-256 del contenuto binario | `source_documents.checksum` |
| 3 | Identificazione formato | Estensione + sniffing strutturale; selezione adapter | `source_documents.source_type`, `metadata` |
| 4 | Lettura registrazioni | openpyxl per Excel (formule e valori), csv/pandas per gli altri | `import_batches.records_read` |
| 5 | Normalizzazione | Date ISO 8601, importi `Decimal`, trim/casefold descrizioni, normalizzazione codici fiscali/P.IVA; **nessun arrotondamento silenzioso** | `import_batches` |
| 6 | Validazione | Campi obbligatori, tipi, coerenza date, importi negativi, formule Excel non valide | `anomalies`, `import_batches.issues` |
| 7 | Rilevamento duplicati | Confronto su **tutti** i `source_documents` e `transactions` già importati, non solo sul file corrente | `anomalies` con stato `DA_VERIFICARE` |
| 8 | Classificazione | Regole deterministiche ordinate per priorità; esito `AUTOMATICA`, `SUGGERITA`, `MANUALE`, `DA_CLASSIFICARE` | `transaction_allocations.rule_id`, `allocation_method` |
| 9 | Associazione alle voci di budget | Solo su regole approvate e non ambigue; nessuna associazione inventata | `transaction_allocations` |
| 10 | Salvataggio | Transazione DB atomica per batch + `audit_log` per ogni modifica economica | `audit_log` |
| 11 | Report di importazione | Conteggi: lette, accettate, duplicate, scartate, da classificare, anomalie; download Excel | `import_batches` |

## 3. Regole di idempotenza e duplicati

| ID | Regola | Esempio concreto |
|---|---|---|
| **IR-01** | Lo stesso file (stesso SHA-256) non genera nuovi movimenti a un secondo import: il batch è riconosciuto e restituisce il report precedente o `SKIPPED_IDENTICAL_DOCUMENT` | **DA CONFERMARE SU FILE REALE**: verificare se esistono più copie del workbook con checksum diverso ma contenuto equivalente. |
| **IR-02** | Chiave naturale di movimento: `(source_type, external_reference o (document_date, supplier_key, amount, normalized_description))`; l'unicità è verificata **cross-file**, non solo entro lo stesso `source_document_id` | **DA CONFERMARE SU FILE REALE**: verificare la presenza di un identificativo documento/protocollo nelle registrazioni del `Foglio1`. |
| **IR-03** | Duplicato esatto (stessa chiave naturale, stesso importo, stessa fonte) → segnalato, **non** inserito automaticamente due volte | **DA CONFERMARE SU FILE REALE**: conteggio duplicati atteso da verificare sui dati reali. |
| **IR-04** | Registrazioni legittimamente identiche (es. due fatture uguali emesse in momenti diversi) **non vanno mai eliminate automaticamente**: in caso di ambiguità si crea `anomalies` con stato `DA_VERIFICARE` e si richiede revisione | **DA CONFERMARE SU FILE REALE**. |
| **IR-05** | Le associazioni tra `Foglio1` e `Budget 2026` sono trasformate in regole applicative e conservate in `source_cell_mappings` con formula originale e `rule_code` | **Unico esempio noto (specifica utente)**: `'Budget 2026'!P53 = Foglio1!C78` → regola provvisoria `XREF-TRANSFER`, stato `PROVVISORIA_DA_CONFERMARE`. |
| **IR-06** | Reversibilità: annullamento di un import solo tramite procedura controllata (ruolo `ADMIN`), con log dell'operatore, motivo e righe interessate; i movimenti già approvati/classificati manualmente richiedono conferma esplicita | Regola di processo, non derivata dal workbook. |

## 4. Classificazione durante l'import

| ID | Regola | Esempio concreto |
|---|---|---|
| **IR-07** | Fornitore riconosciuto + un solo incarico attivo compatibile → `AUTOMATICA`, `allocation_method = SUPPLIER_SINGLE_ASSIGNMENT` | **DA CONFERMARE SU FILE REALE**. |
| **IR-08** | Fornitore con più incarichi compatibili → `SUGGERITA`, segnalazione `AMBIGUOUS_SUPPLIER_ASSIGNMENTS`, nessuna allocazione automatica | **DA CONFERMARE SU FILE REALE**. |
| **IR-09** | Pattern descrittivo corrispondente a `ALLOCATION_RULES` approvata (priorità crescente) → `SUGGERITA` o `AUTOMATICA` se regola marcata `approved` e senza conflitti | **DA CONFERMARE SU FILE REALE**: pattern ricavabili dalle descrizioni del `Foglio1`. |
| **IR-10** | Nessuna regola affidabile → `DA_CLASSIFICARE`, nessuna `transaction_allocations` creata | **DA CONFERMARE SU FILE REALE**. |

Ogni classificazione conserva: `rule_id`, `created_at`, `allocation_method`
(origine), `reviewed` e approvazione manuale (attore + timestamp in
`AUDIT_LOG`). L'interfaccia `BudgetClassifier` permette in futuro un
classificatore LLM, che **non può** scrivere autonomamente importi o
associazioni economiche senza approvazione umana.

## 5. Anomalie di importazione

Ogni anomalia ha: `id` (deterministico), `description`, `severity`
(`HIGH`/`MEDIUM`/`LOW`/`INFO`), `origin` (file/cella/riga), `status`
(`DA_VERIFICARE`, `CONFERMATA`, `RISOLTA`, `IGNORATA`), `detected_at`.

Controlli richiesti dalla specifica e loro origine:

| Anomalia | Fase | Esempio (sintetico, da test Fase 3) |
|---|---|---|
| Movimento duplicato | 7 | Due righe con stessa chiave naturale in due file diversi |
| Movimento senza fornitore | 6 | `supplier_id = NULL` |
| Movimento senza voce di budget | 8 | Stato `DA_CLASSIFICARE` |
| Budget inesistente | 8/9 | Nessun `BUDGET_LINES` per l'esercizio del movimento |
| Superamento stanziamento | Fase 5 | `consuntivo > annual_amount` |
| Importo negativo anomalo | 6 | `amount < 0` senza nota di credito approvata |
| Date incoerenti | 6 | `accounting_date > payment_date` |
| Incarichi scaduti | 8 | `end_date < accounting_date` |
| Differenza dettaglio/riepilogo | 4/6 | Valore in cache Excel ≠ somma dei riferimenti |
| Formule Excel non valide | 4/6 | `#REF!`, `#NAME?`, pattern interrotto |
| Riferimenti esterni mancanti | 4/6 | `[1]!C78` o target di `xl/externalLinks` assente |

L'analyzer di Fase 1 implementa già il rilevamento statico delle ultime tre
categorie sul workbook Excel; i controlli transazionali saranno implementati
nell'import engine di Fase 3.

## 6. Criteri di accettazione (Fase 3)

- [ ] Importare due volte lo stesso file non crea movimenti duplicati.
- [ ] Duplicati cross-file rilevati e segnalati senza cancellazione automatica.
- [ ] Registrazioni ambigue restano `DA_CLASSIFICARE`.
- [ ] Ogni movimento conserva `source_document_id` e `external_reference`.
- [ ] Ogni modifica economica produce `AUDIT_LOG`.
- [ ] Report di importazione esportabile in Excel.
- [ ] Annullamento di import eseguito solo tramite procedura controllata e
      tracciata.
