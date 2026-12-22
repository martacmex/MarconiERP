# Fixture di test

**Solo dati sintetici.** È vietato committare il workbook MEX originale,
esportazioni contabili, CSV reali o qualsiasi dato economico riservato
(`.gitignore` esclude `*.xlsx`, `*.csv`, `*.xls*`).

## Fixture Correnti (FASE 1)

- `generate_synthetic_workbook.py`: genera `synthetic_budget_workbook.xlsx`
  con etichette `SYNTHETIC-*`, importi artificiali (es. 100, 300, 50) e
  coordinate che riproducono **solo la struttura** dell'esempio della specifica
  (`'Budget 2026'!P53 = Foglio1!C78`). Contiene inoltre casi deliberatamente
  anomali (`#REF!`, riferimento esterno, divisione non protetta, formula
  deviante dal pattern, colonna nascosta, commento, cella unita) per testare
  l'analyzer.

Il file `.xlsx` non è salvato nel repository: viene generato a runtime dai
test in una directory temporanea.

Per rigenerarlo manualmente:

```bash
.venv/bin/python -m tests.fixtures.generate_synthetic_workbook
```

## Policy per le fasi successive

- Ogni fixture deve contenere la stringa `SYNTHETIC` in nome file o etichette.
- Nessun nome di fornitore, importo, incarico o categoria del workbook reale
  può essere copiato nelle fixture.
- I dataset di confronto Fase 5 useranno valori sintetici noti e formule
  Excel valide, con le formule danneggiate escluse dal confronto e
  documentate.
