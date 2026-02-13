from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any


def build_final_report(jsonl_path: str, csv_path: str, out_path: str) -> dict[str, Any]:
    decisions: list[dict[str, Any]] = []
    snapshots: list[dict[str, Any]] = []

    jp = Path(jsonl_path)
    if jp.exists():
        for line in jp.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("record_type") == "decision_card":
                decisions.append(row)
            elif row.get("record_type") == "snapshot":
                snapshots.append(row)

    equity_curve: list[dict[str, float | str]] = []
    cp = Path(csv_path)
    if cp.exists():
        with cp.open("r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                equity_curve.append({"ts": row["ts"], "equity": float(row["equity"])})

    peak = float("-inf")
    max_dd = 0.0
    for p in equity_curve:
        eq = float(p["equity"])
        peak = max(peak, eq)
        if peak > 0:
            dd = (peak - eq) / peak
            max_dd = max(max_dd, dd)

    exposure = snapshots[-1].get("exposure_by_market", {}) if snapshots else {}

    reason_counter: Counter[str] = Counter()
    for d in decisions:
        for r in d.get("reasons", []):
            reason_counter[r] += 1

    report = {
        "equity_curve": equity_curve,
        "max_drawdown": round(max_dd, 6),
        "latest_exposure_by_market": exposure,
        "top_decision_reasons": reason_counter.most_common(10),
        "decisions_total": len(decisions),
    }

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, ensure_ascii=True), encoding="utf-8")
    return report
