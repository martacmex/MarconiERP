# Struttura del workbook — FASE 1

**Stato: ANALISI SUL FILE REALE NON ESEGUITA (file sorgente assente).**

## 1. Riferimento e stato di reperimento

| Campo | Valore |
|---|---|
| Nome file atteso | `Copia di bozza budget 2026 con trimestrale 1.xlsx` |
| Posizioni verificate | root del repository `/home/user/MarconiERP`, `/home/user`, `/tmp`, `/tmp/arena-workspace`, `/code`, albero Git di `origin/main`, API GitHub del repo `martacmex/MarconiERP` |
| Esito | **File non presente** in nessuna posizione |
| Unico dato strutturale confermato dalla specifica | Esistenza di almeno due fogli: `Budget 2026` e `Foglio1`, e della relazione `'Budget 2026'!P53 = Foglio1!C78` |

Conformemente al vincolo *«Non inventare informazioni economiche o regole
contabili»*, questo documento non riporta valori, fornitori, importi o
coordinatenze non verificati. Tutte le sezioni contrassegnate
`DA COMPLETARE SU FILE REALE` saranno compilate eseguendo l'analyzer sul
workbook originale.

> **Riservatezza**: il workbook reale **non deve** essere committato nel
> repository (`.gitignore` esclude `*.xlsx`). Va analizzato in una posizione
> locale o in `analysis-output/` (esclusa dal versionamento).

## 2. Struttura attesa (fonte: specifica funzionale)

| Foglio | Contenuto dichiarato dalla specifica | Verifica sul file |
|---|---|---|
| `Budget 2026` | Anagrafiche di professionisti e società; descrizioni degli incarichi; tipologie di incarico; budget storici; budget 2026; indicazioni ammortamenti; registrazioni mensili; totali trimestrali; residui; riepiloghi per categoria | DA COMPLETARE SU FILE REALE |
| `Foglio1` | Registrazioni analitiche di spese societarie organizzate per mese; origine di formule di trasferimento verso `Budget 2026` | DA COMPLETARE SU FILE REALE |

## 3. Cosa l'analyzer estraeAutomaticamente

`scripts/analyze_workbook.py` (openpyxl 3.1+, `data_only=False` e
`data_only=True`) produce `analysis-output/workbook-analysis.json` e, con
`--docs-out`, tre report Markdown generati. Per ogni foglio:

| Elemento | Metodo di estrazione | Stato sul file reale |
|---|---|---|
| Nome, stato, dimensioni | `ws.title`, `ws.sheet_state`, `ws.max_row`, `ws.max_column` | DA COMPLETARE |
| Valori e formule | `cell.value` (`data_only=False`), `cell.value` (`data_only=True`) | DA COMPLETARE |
| Celle unite | `ws.merged_cells.ranges` | DA COMPLETARE |
| Righe nascoste | `ws.row_dimensions[r].hidden` | DA COMPLETARE |
| Colonne nascoste | `ws.column_dimensions[c].hidden` | DA COMPLETARE |
| Commenti | `cell.comment.text`, `cell.comment.author` | DA COMPLETARE |
| Collegamenti esterni | `xl/externalLinks/_rels/*.rels` nel pacchetto OOXML + `wb._external_links` | DA COMPLETARE |
| Nomi definiti | `wb.defined_names` | DA COMPLETARE |
| Validazioni / formattazione condizionale | `ws.data_validations`, `ws.conditional_formatting` | DA COMPLETARE |
| Errori Excel | token `#REF!`, `#VALUE!`, `#NAME?`, `#DIV/0!`, `#N/A`, `#NUM!`, `#NULL!`, `#SPILL!`, `#CALC!` in formula o valore in cache | DA COMPLETARE |
| Checksum del file | SHA-256 | DA COMPLETARE |

Tabella riepilogativa da compilare (valori attualmente **non disponibili**):

| Foglio | Stato | Righe | Colonne | Formule | Celle unite | Righe nascoste | Colonne nascoste | Commenti | Errori |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `Budget 2026` | — | — | — | — | — | — | — | — | — |
| `Foglio1` | — | — | — | — | — | — | — | — | — |

## 4. Esempio noto di struttura (fonte: specifica utente)

```
'Budget 2026'!P53  =  Foglio1!C78
```

- Foglio di destinazione: `Budget 2026`, cella `P53`.
- Foglio sorgente: `Foglio1`, cella `C78`.
- Tipologia: collegamento diretto tra fogli (trasferimento di importo).
- Stato di verifica: **non confermato sul file**, riportato dalla specifica.
- Trasformazione applicativa prevista: regola di associazione fra una registrazione
  analitica del `Foglio1` e la voce di budget identificata da un ID applicativo
  indipendente (non da `P53`/`C78`), con conservazione del mapping sorgente.

## 5. Procedura di completamento

1. Ottenere il file originale dal referente MEX e posizionarlo fuori dal repo
   (es. `/tmp/budget.xlsx`). Verificarne l'integrità con SHA-256.
2. Eseguire:

   ```bash
   .venv/bin/python scripts/analyze_workbook.py /tmp/budget.xlsx \
     --json-out analysis-output/workbook-analysis.json \
     --docs-out docs/excel-analysis
   ```

3. Verificare in `workbook-structure.generated.md` conteggi, celle unite,
  righe/colonne nascoste, commenti, link esterni ed errori.
4. Aggiornare le tabelle di questo documento e i documenti correlati
   (`formula-map.md`, `dependency-graph.md`, `budget-rules.md`,
   `import-rules.md`) con i dati reali, marcando le anomalie confermate.
5. Sottoporre al Controllore le formule `FORMULA_NON_CLASSIFICABILE` e le
   anomalie di gravità alta prima di derivare regole applicative definitive.

## 6. Criteri di accettazione della Fase 1

- [ ] Workbook originale acquisito e checksum registrato (fuori dal repo).
- [ ] Tutti i fogli, i valori, le formule, le celle unite, le righe/colonne
      nascoste, i commenti, i link esterni e gli errori estratti.
- [ ] Ogni formula mappata con destinazione, formula originale, sorgenti,
      foglio di provenienza, categoria, significato gestionale, anomalie.
- [ ] Grafo delle dipendenze e catene di provenienza ricostruite.
- [ ] Tutte le relazioni analoghe a `'Budget 2026'!P53 = Foglio1!C78`
      identificate e trasformate in regole provvisorie.
- [ ] Anomalie catalogate con ID, descrizione, gravità, origine, stato, data.
- [ ] Nessun identificativo applicativo basato su numero di riga Excel.
- [ ] Nessun dato economico reale committato nel repository.

## 7. Questioni aperte

- **OQ-01**: Il workbook contiene collegamenti esterni o macro? L'analyzer li
  rileva, ma la loro risoluzione richiede i file collegati.
- **OQ-02**: Quali fogli/celle sono «dettaglio elementare» e quali sono
  «riepiloghi derivati» da non duplicare nel database?
- **OQ-03**: Le righe/colonne nascoste e i commenti contengono istruzioni
  contabili vincolanti o solo note di lavoro?
