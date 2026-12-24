"""Recompute report metrics from saved traces without rerunning the models."""

import json
import statistics
from collections import Counter
from pathlib import Path

for file in sorted(Path(__file__).with_name("results").glob("*.jsonl")):
    rows = [json.loads(line) for line in file.read_text().splitlines()]
    turns = [t for row in rows for t in row["turns"]]
    groups = Counter(row["group"] for row in rows)
    passed = Counter(row["group"] for row in rows if not row["errors"])
    ms = [sum(t["ms"] for t in row["turns"]) for row in rows]
    print(file.stem, f'{sum(passed.values())}/{len(rows)}', len(turns), "turns")
    print("mean, median (ms)", round(statistics.mean(ms), 3), statistics.median(ms))
    print("tokens", [sum(t["tokens"][i] for t in turns) for i in (0, 1)])
    print(" ".join(f"{g}={passed[g]}/{groups[g]}" for g in groups))
    print("errors", Counter(e.split(":")[1] for r in rows for e in r["errors"]))
    print("repaired", sum(s.get("evidence_repaired", False) for t in turns for s in t["steps"]))
