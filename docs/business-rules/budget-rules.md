# Regole di business — Budget e calcoli — FASE 1

**Stato: bozza di impianto; regole dedotte dalla specifica funzionale.**
I dettagli dipendenti dal workbook (`Copia di bozza budget 2026 con trimestrale
1.xlsx`), assente al momento dell'analisi, sono marcati
`DA CONFERMARE SU FILE REALE`. **Nessun valore economico o coefficiente è
stato inventato.**

## 1. Principi generali

- **BR-00 — Acquisizione unica**: ogni dato economico entra nel sistema una
  sola volta dalla fonte originale; tutti i moduli riusano la stessa riga di
  `TRANSACTIONS` / `BUDGET_LINES`.
- **BR-00b — Derivazione da dati elementari**: consuntivi, trimestri, residui,
  scostamenti e riepiloghi sono calcolati dal servizio di calcolo a partire
  dalle registrazioni attribuite; non esistono copie indipendenti memorizzate
  dei risultati derivati.
- **BR-00c — Tracciabilità**: ogni associazione conserva regola applicata,
  data, origine della classificazione ed eventuale approvazione manuale; ogni
  modifica economica è registrata in `AUDIT_LOG`.

## 2. Regole di budget e calcolo

| ID | Regola | Formula / definizione applicativa | Esempio concreto |
|---|---|---|---|
| **BR-01** | Budget annuale per voce | `annual_amount` di `BUDGET_LINES` appartenente a `BUDGET_VERSIONS` con `fiscal_year` e `status` approvato | **DA CONFERMARE SU FILE REALE**: importo stanziato per ciascuna voce del foglio `Budget 2026`. Esempio strutturale noto dalla specifica: la colonna di budget 2026 del foglio `Budget 2026` (valori non disponibili). |
| **BR-02** | Versionamento e revisioni | Ogni revisione incrementa `version_number` e crea nuove `BUDGET_LINES`; le versioni precedenti restano consultabili e non vengono sovrascritte | **DA CONFERMARE SU FILE REALE**: verificare se il workbook contiene più colonne di budget storico/previsione e come sono denominate. |
| **BR-03** | Trasferimento automatico da foglio dettaglio | Una registrazione analitica del `Foglio1` alimenta automaticamente la corrispondente cella di `Budget 2026` senza reinserimento | **Unico esempio noto (specifica utente)**: `'Budget 2026'!P53 = Foglio1!C78`. Da verificare e generalizzare a tutte le relazioni analoghe. |
| **BR-04** | Consuntivo mensile | Per ogni mese $m$ e voce $b$: $\sum \text{allocated\_amount}$ delle allocazioni con `accounting_date` in $m$ (o competenza configurata) | **DA CONFERMARE SU FILE REALE**: verificare quali colonne del `Budget 2026` rappresentano i mesi e se i valori sono collegati al `Foglio1`. |
| **BR-05** | Consuntivo trimestrale | Somma dei tre consuntivi mensili del trimestre: $Q_t = M_{3t-2} + M_{3t-1} + M_{3t}$ | **DA CONFERMARE SU FILE REALE**: verificare le formule di totale trimestrale e confrontarle con la somma dei tre mesi (il confronto include solo formule valide). |
| **BR-06** | Consuntivo annuale | Somma dei consuntivi mensili (equivalente alla somma dei quattro trimestri) dell'esercizio | **DA CONFERMARE SU FILE REALE**: identificare la cella/columna di totale annuo. |
| **BR-07** | Residuo | $\text{Residuo} = \text{Budget annuale} - \text{Consuntivo attribuito}$ | **DA CONFERMARE SU FILE REALE**: verificare l'esatta definizione di «consuntivo attribuito» usata nel foglio `Budget 2026` (impegnato vs effettivo). |
| **BR-08** | Scostamento | $\text{Scostamento} = \text{Consuntivo attribuito} - \text{Budget annuale}$ (segno: positivo = superamento), oppure differenza fra budget e consuntivo come definita dal Controllore | **DA CONFERMARE SU FILE REALE**: verificare se il workbook calcola scostamenti assoluti o percentuali e con quale segno. **Questione aperta OQ-04.** |
| **BR-09** | Percentuale di utilizzo | $\text{Utilizzo} = \text{Consuntivo} / \text{Budget}$ se $\text{Budget} \neq 0$; altrimenti `N/D` (nessuna divisione, nessun `#DIV/0!`) | **DA CONFERMARE SU FILE REALE**: il workbook potrebbe contenere divisioni non protette; l'analyzer le segnala come `DIVISIONE_SENZA_PROTEZIONE_ZERO` e non vanno replicate. |
| **BR-10** | Costi capitalizzabili / in ammortamento | Importi classificati con `capitalization_flag` su `BUDGET_LINES` e regola di competenza/capitalizzazione **approvata**; il flag Excel da solo **non** determina il trattamento contabile definitivo | **DA CONFERMARE SU FILE REALE**: il foglio `Budget 2026` contiene «indicazioni relative agli ammortamenti»; riportare le colonne/etichette esatte e la loro interpretazione con il Controllore. |
| **BR-11** | Costi operativi | Importi classificati come costi dell'esercizio, distinti dagli investimenti | **DA CONFERMARE SU FILE REALE**: verificare i riepiloghi per categoria presenti nel foglio `Budget 2026`. |
| **BR-12** | Distinzione fattura / competenza / pagamento / impegno | Campi separati: `document_date` (fattura), `accounting_date` (competenza), `payment_date` (pagamento), `contractual_amount` su `ASSIGNMENTS` (impegno contrattuale). Stati distinti; nessuna fusione automatica | **DA CONFERMARE SU FILE REALE**: verificare se le «registrazioni mensili» del workbook rappresentano fatture, competenza o pagamenti. **Questione aperta OQ-05.** |

## 3. Regole di attribuzione e classificazione

| ID | Regola | Esempio concreto |
|---|---|---|
| **BR-13** | Fornitore riconosciuto + un solo incarico attivo compatibile → associazione `AUTOMATICA` | **DA CONFERMARE SU FILE REALE**: enumerare i fornitori del `Budget 2026` e i relativi incarichi. |
| **BR-14** | Fornitore con più incarichi compatibili → `SUGGERITA` con segnalazione per revisione; nessuna scelta automatica | **DA CONFERMARE SU FILE REALE**: identificare casi di fornitori con più righe/incarichi. |
| **BR-15** | Descrizione contenente pattern di regola approvata (`ALLOCATION_RULES`, priorità ordinata) → proposta sulla `BUDGET_LINE` target | **DA CONFERMARE SU FILE REALE**: elenco delle descrizioni analitiche del `Foglio1` e delle descrizioni incarico. |
| **BR-16** | Nessuna regola affidabile → stato `DA_CLASSIFICARE`; **non si inventa l'associazione** | **DA CONFERMARE SU FILE REALE**: quantificare le registrazioni del `Foglio1` senza corrispondenza diretta. |
| **BR-17** | Nessuna classificazione AI autonoma su dati economici; interfaccia `BudgetClassifier` predisposta per integrazione futura con approvazione umana | Regola architetturale, non derivata dal workbook (decisione D-006). |

## 4. Controlli automatici collegati

| Controllo (specifica §10) | Origine dati applicativa | Azione |
|---|---|---|
| Movimenti duplicati | `source_documents.checksum` + chiave naturale fra tutti i documenti | Segnala `ANOMALIE`, richiede revisione |
| Movimenti senza fornitore | `transactions.supplier_id IS NULL` | Segnala, blocca classificazione automatica |
| Movimenti senza voce di budget | nessuna `transaction_allocations` | Stato `DA_CLASSIFICARE` + anomalia |
| Budget inesistente | nessuna `budget_lines` per l'esercizio | Segnala, impedisce calcolo residuo |
| Superamento stanziamento | `consuntivo > annual_amount` | Segnala, non corregge |
| Importi negativi anomali | `amount < 0` (salvo regole approvate di nota di credito) | Segnala per verifica |
| Date incoerenti | `document_date > payment_date`, date fuori esercizio | Segnala |
| Incarichi scaduti | `end_date < data movimento` con incarico ancora usato | Segnala |
| Differenze dettaglio/riepilogo | confronto tra dettaglio e totale in cache Excel / totali applicativi | Segnala |
| Formule Excel non valide | `#REF!`, `#NAME?`, `#VALUE!`, pattern interrotto | Esclude il risultato dal confronto |
| Riferimenti esterni mancanti | `xl/externalLinks`, `[n]!` | Segnala, richiede file sorgente |

## 5. Confronto motore di calcolo ↔ formule Excel (Fase 5)

Il dataset sintetico di test confronterà i risultati del motore di calcolo
con i valori delle formule Excel **valide** del workbook. Regola di esclusione:
ogni cella con anomalia di gravità alta o classificata
`FORMULA_NON_CLASSIFICABILE` non è considerata referenza di correttezza; le
differenze riscontrate saranno documentate in `docs/excel-analysis/` con
causa (formula danneggiata, valore in cache obsoleto, cambio di definizione
contabile, errore di attribuzione).

## 6. Questioni aperte

- **OQ-04**: Segno e definizione esatta di «scostamento» e «residuo» nel
  workbook (residuo su effettivo o su impegnato?).
- **OQ-05**: Natura contabile delle «registrazioni mensili» (fatture,
  competenza o pagamenti) e trattamento degli impegni contrattuali.
- **OQ-06**: Regole approvate di capitalizzazione/ammortamento e loro
  decorrenza.
- **OQ-07**: Definizione di «tipologia di incarico» e mappatura alle categorie
  economiche `BUDGET_CATEGORIES`.
- **OQ-08**: Comportamento dei budget a zero e delle voci senza stanziamento
  nel calcolo della percentuale di utilizzo.
