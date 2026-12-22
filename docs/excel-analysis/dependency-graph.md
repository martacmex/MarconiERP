# Grafo delle dipendenze — FASE 1

**Stato: ANALISI SUL FILE REALE NON ESEGUITA (file sorgente assente).**
La struttura dati e gli algoritmi sono definiti e verificati su fixture
sintetica; i nodi e gli archi reali saranno popolati dall'analyzer.

## 1. Definizione formale

Sia $G = (V, E)$ il grafo diretto delle dipendenze del workbook:

- **Nodi $V$**: ogni cella che contiene una formula o che è referenziata da
  una formula. Identificatore del nodo: `"<Foglio>!<Coordinata>"` **solo come
  chiave di analisi**, mai come identificativo applicativo persistente.
- **Archi $E$**: per ogni riferimento in una formula, un arco
  `from = cella sorgente` → `to = cella destinazione`, con etichetta il
  riferimento testuale originale e il flag `is_range`.

Attributi di nodo: `sheet`, `coordinate`, `formula`, `cached_value`,
`category`, `rule_code`.
Attributi di arco: `from`, `to`, `raw`, `is_range`.

### Struttura JSON emessa (`dependency_graph`)

```json
{
  "nodes": {
    "Budget 2026!P53": {
      "sheet": "Budget 2026",
      "coordinate": "P53",
      "formula": "=Foglio1!C78",
      "cached_value": null,
      "category": "COLLEGAMENTO_TRA_FOGLI",
      "rule_code": "XREF-TRANSFER"
    },
    "Foglio1!C78": {
      "sheet": "Foglio1",
      "coordinate": "C78",
      "formula": null,
      "cached_value": null,
      "category": null,
      "rule_code": null
    }
  },
  "edges": [
    {"from": "Foglio1!C78", "to": "Budget 2026!P53", "raw": "Foglio1!C78", "is_range": false}
  ],
  "cycles": [],
  "node_count": 2,
  "edge_count": 1
}
```

> L'esempio sopra riproduce esclusivamente la relazione dichiarata nella
> specifica (`'Budget 2026'!P53 = Foglio1!C78`); `cached_value: null` indica
> che il valore reale non è disponibile.

## 2. Ricostruzione della provenienza

Per ricostruire l'origine di un risultato si percorre $G$ a ritroso dal nodo
di destinazione:

```
provenance(node):
    visit = DFS_PostOrder(predecessors(node), cycles=detect_cycles())
    return {upstream_nodes, ordered_edges, leaf_sources, cycles}
```

- `leaf_sources` sono le cellhe senza formula: i dati elementari acquisiti
  dalla fonte originale.
- Se il grafo contiene cicli, la catena è marcata `NON_RICOSTRUIBILE` e
  generata un'anomalia `DIPENDENZA_CIRCOLARE` (gravità alta).
- I valori in cache (`data_only=True`) sono usati **solo** per il controllo
  «differenze tra dettaglio e riepilogo»: somma dei riferimenti vs valore
  memorizzato. Un valore in cache non è mai una fonte di verità se la formula
  è danneggiata.

## 3. Esempio noto (fonte: specifica utente)

```
Foglio1!C78 ──(=Foglio1!C78)──▶ 'Budget 2026'!P53
```

- Origine: registrazione analitica in `Foglio1!C78` (foglio dettaglio).
- Destinazione: registrazione/consuntivo in `'Budget 2026'!P53` (foglio budget).
- Provenienza applicativa attesa: `SOURCE_DOCUMENTS` → `TRANSACTIONS` →
  `TRANSACTION_ALLOCATIONS` → `BUDGET_LINES`, con mapping
  `(application_id, "Budget 2026", "P53", "=Foglio1!C78", "XREF-TRANSFER")`
  e `(application_id, "Foglio1", "C78", null, null)`.
- Stato: **da confermare sul workbook reale**; eventuali nodi intermedi o
  celle di riepilogo che dipendono da `P53` sono da aggiungere dopo l'analisi.

## 4. Controlli sul grafo implementati

| Controllo | Esito | Gravità |
|---|---|---|
| Riferimento a foglio inesistente | anomalia `RIFERIMENTO_FOGLIO_MANCANTE` | Alta |
| Riferimento oltre dimensioni del foglio | anomalia `RIFERIMENTO_FUORI_DAL_FOGLIO` | Alta |
| Riferimento esterno (`[1]!`, URL, `file://`) | anomalia `COLLEGAMENTO_ESTERNO` | Alta |
| Ciclo di dipendenze (DFS) | anomalia `DIPENDENZA_CIRCOLARE` | Alta |
| `#REF!`, `#VALUE!`, `#NAME?`, ecc. | anomalia `FORMULA_EXCEL_NON_VALIDA` | Alta |
| Deviazione da pattern di formula ripetuto | anomalia `FORMULA_INCOERENTE_RISPETTO_ALLA_SEQUENZA` | Media |
| Divisione senza protezione di zero | anomalia `DIVISIONE_SENZA_PROTEZIONE_ZERO` | Media |
| Differenza fra valore in cache e somma dei riferimenti | anomalia `DIFFERENZA_DETTAGLIO_RIEPILOGO` | Media |
| Formula in riga/colonna nascosta | anomalia `FORMULA_IN_RIGA_O_COLONNA_NASCONDEST` | Bassa |

Tutte le anomalie hanno `id` deterministico (`ANOM-...`), `description`,
`severity`, `origin` (coordinata), `status = DA_VERIFICARE`, `detected_at`.
Nessuna anomalia economica viene corretta automaticamente.

## 5. Grafo applicativo (Fase 2+)

Il grafo Excel è una **fonte di conoscenza**, non la struttura del database.
Nel gestionale la provenienza è ricostruita a livello di entità:

```
SOURCE_DOCUMENTS ──▶ TRANSACTIONS ──▶ TRANSACTION_ALLOCATIONS ──▶ BUDGET_LINES
                          │                       │                     │
                          ▼                       ▼                     ▼
                      SUPPLIERS           ALLOCATION_RULES       BUDGET_VERSIONS
                                                                       │
                                                               BUDGET_CATEGORIES
```

Ogni totale (mensile, trimestrale, annuale, per categoria, per fornitore, per
incarico) è calcolato da `TRANSACTION_ALLOCATIONS` e `BUDGET_LINES`: nessun
nodo derivato memorizzato. `SOURCE_CELL_MAPPINGS` conserva il ponte tra ID
applicativo e coordinata Excel originale.

## 6. Criteri di accettazione

- [ ] Grafo completo generato dal workbook reale con `node_count`,
      `edge_count`, `cycles`.
- [ ] Provenienza di ogni cella di riepilogo ricostruibile fino alle foglie.
- [ ] Cicli e formule danneggiate segnalati ed esclusi dal confronto dei
      risultati.
- [ ] Mappatura ID applicativo ↔ coordinata Excel formalizzata in
      `source_cell_mappings` (progetto Fase 2).
