# Mappa delle formule — FASE 1

**Stato: ANALISI SUL FILE REALE NON ESEGUITA (file sorgente assente).**
L'unica formula documentata è quella fornita esplicitamente nella specifica.
Tutte le altre righe saranno generate da `scripts/analyze_workbook.py`.

## 1. Metodologia di classificazione

Per ogni formula l'analyzer registra i sette campi richiesti:

| Campo | Significato |
|---|---|
| A. Cella di destinazione | `target_sheet!target_cell` |
| B. Formula originale | Testo esatto della formula (`data_only=False`) |
| C. Celle sorgenti | Riferimenti singoli o intervalli estratti, espansi in coordinate |
| D. Foglio di provenienza | `source_sheets` (foglio corrente e/o altri fogli) |
| E. Tipologia di calcolo | Una delle 10 categorie sotto |
| F. Significato gestionale | Interpretazione deterministica basata su funzioni, contesto e parole chiave |
| G. Eventuali anomalie | `#REF!`, foglio mancante, riferimento esterno, divisione non protetta, deviazione dal pattern, ciclo, discrepanza dettaglio/riepilogo |

### Categorie obbligatorie e regole di assegnazione deterministiche

| Categoria | Criterio applicato dall'analyzer | Codice regola indicativo |
|---|---|---|
| `COLLEGAMENTO_TRA_FOGLI` | Riferimenti a un altro foglio, formula semplice o aritmetica su pochi riferimenti, senza `SUM` | `XREF-TRANSFER`, `XREF-COMPOUND` |
| `AGREGAZIONE_MENSILE` | Intestazione/riga con parole chiave mensili o `SUM` su insieme ristretto di celle | `MONTHLY-SUM` |
| `AGREGAZIONE_TRIMESTRALE` | Parole chiave `trimestre/trimestrale/t1..t4` o `SUM` su 3–4 celle | `QUARTERLY-SUM` |
| `AGREGAZIONE_ANNUALE` | Parole chiave `annuo/annuale/esercizio` o `SUM` su ≥12 celle | `ANNUAL-SUM` |
| `CALCOLO_RESIDUO` | Parole chiave `residuo/resid/rimanente/disponibile` o sottrazione da stanziamento | `RESIDUAL-BUDGET-MINUS-ACTUAL` |
| `CALCOLO_SCOSTAMENTO` | Parole chiave `scostamento/differenza/delta/variance` | `VARIANCE-ACTUAL-VS-BUDGET` |
| `CALCOLO_INVESTIMENTO` | Parole chiave `investimento/capitalizz/ammortament/capex` | `CAPEX-CLASSIFICATION` |
| `CALCOLO_COSTO_OPERATIVO` | Parole chiave `operativ/gestione/opex` | `OPEX-CLASSIFICATION` |
| `CALCOLO_BUDGET_COMPLESSIVO` | Parole chiave `totale budget/budget complessivo/generale/grand total` | `BUDGET-TOTAL` |
| `FORMULA_NON_CLASSIFICABILE` | Nessun criterio soddisfatto → revisione analitica obbligatoria | `UNCLASSIFIED` |

Le parole chiave sono euristiche di **prima passata**: una formula
classificata automaticamente non diventa una regola contabile approvata senza
verifica del Controllore. Le formule con `#REF!` o dipendenze esterne non sono
mai considerate fonte di verità per i calcoli applicativi.

## 2. Registrazioni documentate (unico esempio noto)

| # | A. Destinazione | B. Formula originale | C. Sorgenti | D. Foglio provenienza | E. Categoria | F. Significato gestionale | G. Anomalie / Note |
|---|---|---|---|---|---|---|---|
| 1 | `'Budget 2026'!P53` | `=Foglio1!C78` | `Foglio1!C78` | `Foglio1` | `COLLEGAMENTO_TRA_FOGLI` | Trasferimento automatico di una registrazione analitica mensile del `Foglio1` in una cella di registrazione del `Budget 2026`, senza reinserimento manuale. | **Da verificare sul file**: l'identità della voce di budget non può essere dedotta dalla coordinata `P53`; va ricostruita da categoria + fornitore + incarico + descrizione + esercizio e conservata in `source_cell_mappings`. Fonte del dato: specifica utente, non verificata sul workbook. |

## 3. Regole provvisorie di trasferimento inter-foglio

L'analyzer emette in `provisional_rules[]` una riga per ogni collegamento
diretto fra fogli, con stato `PROVVISORIA_DA_CONFERMARE`:

```json
{
  "rule_code": "XREF-TRANSFER",
  "target_sheet": "Budget 2026",
  "target_cell": "P53",
  "target_key": "Budget 2026!P53",
  "source_sheet": "Foglio1",
  "source_cell": "C78",
  "source_key": "Foglio1!C78",
  "original_formula": "=Foglio1!C78",
  "status": "PROVVISORIA_DA_CONFERMARE"
}
```

Questa è la struttura che consente di trasformare *tutte* le relazioni
analoghe in regole applicative. Il numero di riga resta solo metadato di
provenienza: la chiave applicativa è `application_id` (UUID) della voce di
budget / registrazione.

**Conteggio relazioni analoghe sul file reale: DA COMPLETARE.**

## 4. Generazione della mappa completa

```bash
.venv/bin/python scripts/analyze_workbook.py /tmp/budget.xlsx \
  --json-out analysis-output/workbook-analysis.json \
  --docs-out docs/excel-analysis
```

Il file `docs/excel-analysis/formula-map.generated.md` contiene l'elenco
esaustivo di tutte le formule con le colonne A–G, la distribuzione per
categoria e tutte le regole provvisorie. La presente pagina resta la
documentazione curata (interpretazione gestionale, verifiche, decisioni
aperte), mentre il file `.generated.md` è il dettaglio meccanico.

## 5. Criteri di accettazione

- [ ] Ogni formula del workbook presente nella mappa con A–G compilati.
- [ ] Nessuna coordinata Excel usata come identificativo permanente.
- [ ] Ogni formula `FORMULA_NON_CLASSIFICABILE` rivista e classificata o
      dichiarata anomalia.
- [ ] Ogni relazione analoga a `'Budget 2026'!P53 = Foglio1!C78` associata a
      una regola gestionale verificata.
- [ ] Le formule danneggiate (`#REF!`, link esterni rotti, pattern coerenti
      interrotti) escluse dalla validazione dei calcoli di confronto.
