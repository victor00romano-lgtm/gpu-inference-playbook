#!/usr/bin/env python3
"""Summarise Nsight Systems GPU kernel CSVs into nsys-results.md.

Files: tp<N>-kern_cuda_gpu_kern_sum.csv (one per TP size, all GPUs in one report) and
dp<N>-g<I>-kern_cuda_gpu_kern_sum.csv (one per DP replica). For each configuration: total GPU
kernel time (replicas added), the share spent in NCCL kernels (GPU-to-GPU communication,
which includes time spent waiting for the other GPUs), and for DP how evenly the replicas
were used (busiest vs least busy replica). Then the five biggest kernels.
"""
import csv
import re
import sys
from pathlib import Path

d = Path(sys.argv[1])
groups = {}
for f in sorted(d.glob("*-kern_cuda_gpu_kern_sum.csv")):
    m = re.match(r"(tp|dp)(\d+)(?:-g(\d+))?-kern_", f.name)
    if m:
        groups.setdefault((m[1], int(m[2])), []).append(f)
if not groups:
    sys.exit(f"no *-kern_cuda_gpu_kern_sum.csv in {d}")


def load(path):
    text = path.read_text().splitlines()
    start = next(i for i, ln in enumerate(text) if ln.startswith('"Time (%)"') or ln.startswith("Time (%)"))
    return list(csv.DictReader(text[start:]))


def t(r):
    return float(r["Total Time (ns)"])


summary = ["| Config | Replicas | GPU kernel time (s, all GPUs) | NCCL share | Compute share | Busiest / least busy replica |",
           "|---|---|---|---|---|---|"]
detail = []
for (fam, n) in sorted(groups, key=lambda k: (k[0] != "tp", k[1])):
    per_file = [load(f) for f in groups[(fam, n)]]
    rows = [r for rs in per_file for r in rs]
    total = sum(t(r) for r in rows)
    nccl = sum(t(r) for r in rows if "nccl" in r["Name"].lower())
    per = [sum(t(r) for r in rs) for rs in per_file]
    balance = f"{max(per) / min(per):.2f}x" if fam == "dp" and len(per) > 1 and min(per) > 0 else "-"
    summary.append(f"| {fam.upper()}={n} | {len(per_file)} | {total / 1e9:.2f} | {100 * nccl / total:.1f}% | "
                   f"{100 * (total - nccl) / total:.1f}% | {balance} |")
    agg = {}
    for r in rows:
        agg[r["Name"]] = agg.get(r["Name"], 0.0) + t(r)
    detail += [f"### {fam.upper()}={n}: top 5 kernels", "", "| Share | Kernel |", "|---|---|"]
    detail += [f"| {100 * v / total:.1f}% | `{k[:110]}` |" for k, v in sorted(agg.items(), key=lambda kv: -kv[1])[:5]] + [""]

note = ("Capture: 64 requests, concurrency 32, 512 in / 128 out, with Nsight on, so absolute speed is "
        "lower than in the benchmark tables. Only the split matters. NCCL time includes waiting for "
        "the other GPUs. For DP, a busiest/least-busy ratio near 1.00x means the load balancer spread "
        "the work evenly; with DP=1 there is nothing to compare.")
text = "\n".join(["## GPU time split under Nsight Systems", ""] + summary + ["", note, ""] + detail)
(d / "nsys-results.md").write_text(text + "\n")
print(text)
