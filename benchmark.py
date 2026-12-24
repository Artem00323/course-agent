"""Measure the raw router on unseen phrasings before dialogue rules."""

import argparse
import json
import math
import statistics
import time
from pathlib import Path

from planner import EXAMPLES, plan

ROOT = Path(__file__).resolve().parent


def measure(backend):
    cases = [
        line.split("\t") for line in (ROOT / "intents.tsv").read_text().splitlines()
    ]
    assert len({q for _, q in cases}) == len(cases)
    assert all(label in EXAMPLES for label, _ in cases)
    rows = []
    for expected, query in cases:
        started = time.perf_counter()
        if backend.startswith("kev-"):
            from kev_client import decide

            pred, tokens, extra = decide(query, backend)
        else:
            try:
                pred, tokens = plan(query, backend)
                extra = {}
            except RuntimeError as err:
                pred, tokens, extra = None, None, {"error": str(err)}
        rows.append(
            dict(
                query=query,
                expected=expected,
                predicted=pred,
                tokens=tokens,
                ms=round((time.perf_counter() - started) * 1000, 3),
                **extra,
            )
        )
    dest = ROOT / "results" / "routing"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / (backend + ".jsonl")).write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    )
    summary(rows, backend)


def summary(rows, backend):
    times = [r["ms"] for r in rows]
    print(
        backend,
        sum(r["expected"] == r["predicted"] for r in rows),
        "/",
        len(rows),
        "median",
        round(statistics.median(times), 3),
        "p95",
        sorted(times)[math.ceil(0.95 * len(times)) - 1],
        "ms",
        "false action predictions",
        sum(
            r["predicted"] in ("refund", "certificate")
            and r["expected"] != r["predicted"]
            for r in rows
        ),
    )
    for label in EXAMPLES:
        group = [r for r in rows if r["expected"] == label]
        print(label, sum(r["predicted"] == label for r in group), "/", len(group))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "backend", choices=["local", "apple", "kev-0.8b", "kev-4b", "summary"]
    )
    backend = parser.parse_args().backend
    if backend == "summary":
        for path in sorted((ROOT / "results/routing").glob("*.jsonl")):
            summary([json.loads(s) for s in path.read_text().splitlines()], path.stem)
    else:
        measure(backend)
