#!/usr/bin/env python3
"""Turn vllm bench serve JSON files into a Markdown table (results.md).

Input files are named tp<N>-c<M>.json (tensor parallel) or dp<N>-c<M>.json
(data parallel). With only one family the table is the plain per-request table.
With both, results.md gets one table per family plus a comparison of output
tokens/s against the single-GPU baseline (TP=1).

A last table gives the end-to-end latency per request (p50 and p95, nearest
rank, taken from the per-request latencies that vllm bench serve stores in each
JSON) and, with --price-per-hour, the cost of one million output tokens at that
hourly price. Time to first token is not stored per request, so it has no p95.

    bench_table.py <results dir> [--price-per-hour 3.91]
"""
import argparse
import json
import math
import re
import sys
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("results_dir")
ap.add_argument("--price-per-hour", type=float, default=None,
                help="instance price in USD per hour; adds a cost-per-million-tokens column")
args = ap.parse_args()
d = Path(args.results_dir)
FAMILIES = {"tp": "Tensor parallel", "dp": "Data parallel"}
rows = {"tp": [], "dp": []}
for f in sorted(d.glob("*-c*.json")):
    m = re.fullmatch(r"(tp|dp)(\d+)-c(\d+)\.json", f.name)
    if not m:
        continue
    rows[m[1]].append((int(m[2]), int(m[3]), json.loads(f.read_text())))


def g(r, k):
    v = r.get(k)
    return "-" if v is None else f"{v:.1f}"


def table(fam):
    label = fam.upper()
    out = [f"| Concurrency | {label} | Completed | Output tok/s | Req/s | TTFT median ms | "
           "TTFT p99 ms | TPOT median ms | TPOT p99 ms |",
           "|---|---|---|---|---|---|---|---|---|"]
    for n, c, r in sorted(rows[fam], key=lambda x: (x[1], x[0])):
        out.append(f"| {c} | {n} | {r.get('completed', '-')} | {g(r, 'output_throughput')} | "
                   f"{g(r, 'request_throughput')} | {g(r, 'median_ttft_ms')} | {g(r, 'p99_ttft_ms')} | "
                   f"{g(r, 'median_tpot_ms')} | {g(r, 'p99_tpot_ms')} |")
    return out


def comparison():
    tput = {(fam, n, c): r.get("output_throughput") for fam in rows for n, c, r in rows[fam]}
    levels = sorted({c for fam in rows for _, c, _ in rows[fam]})
    head = ["| Config |"] + [f" tok/s @ c={c} | x vs TP=1 |" for c in levels]
    out = ["".join(head), "|---|" + "---|---|" * len(levels)]
    for fam in ("tp", "dp"):
        for n in sorted({n for n, _, _ in rows[fam]}):
            cells = [f"| {fam.upper()}={n} |"]
            for c in levels:
                v, base = tput.get((fam, n, c)), tput.get(("tp", 1, c))
                cells.append(f" {'-' if v is None else f'{v:.1f}'} | "
                             f"{'-' if v is None or not base else f'{v / base:.2f}x'} |")
            out.append("".join(cells))
    return out


def pct(values, p):
    """Nearest-rank percentile; None if there are no values."""
    if not values:
        return None
    v = sorted(values)
    return v[min(len(v) - 1, math.ceil(p * len(v)) - 1)]


def latency_cost():
    price = args.price_per_hour
    head = "| Config | Concurrency | Requests | Output tok/s | E2E p50 s | E2E p95 s |"
    out = [head + (" USD per 1M output tokens |" if price else ""),
           "|---|---|---|---|---|---|" + ("---|" if price else "")]
    for fam in ("tp", "dp"):
        for n, c, r in sorted(rows[fam], key=lambda x: (x[1], x[0])):
            lat = r.get("latencies") or []
            p50, p95, t = pct(lat, 0.5), pct(lat, 0.95), r.get("output_throughput")
            cell = lambda v: "-" if v is None else f"{v:.2f}"
            line = (f"| {fam.upper()}={n} | {c} | {len(lat) or '-'} | "
                    f"{'-' if t is None else f'{t:.1f}'} | {cell(p50)} | {cell(p95)} |")
            if price:
                line += f" {'-' if not t else f'{price / (t * 3600) * 1e6:.2f}'} |"
            out.append(line)
    return out


present = [f for f in ("tp", "dp") if rows[f]]
if not present:
    sys.exit(f"no tp*-c*.json or dp*-c*.json files in {d}")
if len(present) == 1:
    lines = table(present[0])
else:
    lines = []
    for fam in present:
        lines += [f"## {FAMILIES[fam]}", ""] + table(fam) + [""]
    lines += ["## Output tokens/s against TP=1 (one GPU)", ""] + comparison()
lines += ["", "## End-to-end latency per request" + (" and cost" if args.price_per_hour else ""), ""]
lines += latency_cost()
text = "\n".join(lines) + "\n"
(d / "results.md").write_text(text)
print(text)
