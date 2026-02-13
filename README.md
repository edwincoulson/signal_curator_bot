# Signal Curator (Paper Trading)

Bot de paper trading para Polymarket con arquitectura event-driven + state machine + policy engine explicable.

## Ejecutar

Desde `~/Desktop`:

```bash
python3 -m signal_curator_bot.app.main --config signal_curator_bot/config.yaml --duration-minutes 30 --sleep-per-event 0.02
```

O usando script:

```bash
bash signal_curator_bot/scripts/run_paper_30m.sh
```

## Tests

```bash
python3 -m unittest signal_curator_bot.tests.test_policy_engine -v
```

## Artefactos

- Ledger append-only: `signal_curator_bot/output/immutable_ledger.jsonl`
- Resumen CSV: `signal_curator_bot/output/portfolio_summary.csv`
- Reporte final: `signal_curator_bot/output/final_report.json`

## Notas de seguridad

- Solo paper trading.
- Integración Gamma/CLOB en modo lectura.
- Sin colocación real de órdenes.
