#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
cd ..
python3 -m signal_curator_bot.app.main --config signal_curator_bot/config.yaml --duration-minutes 30 --sleep-per-event 0.02
