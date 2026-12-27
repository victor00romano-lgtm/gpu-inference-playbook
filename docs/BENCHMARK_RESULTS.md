# Benchmark results: tensor parallel vs data parallel on 4x T4

Qwen3-4B served by vLLM on one AWS g4dn.12xlarge (4x NVIDIA T4, PCIe, no
NVLink). The numbers come straight from the playbooks in this repository
(`benchmark.yml`, `benchmark_dp.yml`, `profile.yml`, `profile_dp.yml`) and the raw
files are in [`results/g4dn.12xlarge-4xT4/`](../results/g4dn.12xlarge-4xT4).

**Status: preliminary.** One run per cell, one model, one GPU type, up to 32
concurrent requests. Read "What the data does and does not support" before
quoting any number.

## Setup

| | |
|---|---|
| Instance | AWS EC2 g4dn.12xlarge, on-demand, us-east-1, about US$ 3.91 per hour |
| GPUs | 4x NVIDIA T4 16 GB, all pairs `PHB` (PCIe through the host bridge), no NVLink ([topology](../results/g4dn.12xlarge-4xT4/topology.txt)) |
| OS, driver | Ubuntu 24.04, NVIDIA driver 580, CUDA toolkit 12.8 |
| Server | vLLM 0.35.0, `Qwen/Qwen3-4B` in fp16 (`--dtype half`, the T4 has no bf16), `--gpu-memory-utilization 0.90`, `--max-model-len 8192` |
| Load | `vllm bench serve`, random dataset, 512 input and 128 output tokens, concurrency 1 / 8 / 32 with 24 / 64 / 192 requests |
| TP | one vLLM server sharded over N GPUs (`--tensor-parallel-size N`) |
| DP | N independent single-GPU vLLM servers behind a local nginx (`least_conn`), same client load |
| Profiling | Nsight Systems, 64 requests at concurrency 32, kernel time split into compute and NCCL. Profiled runs are slower and are never used in the throughput tables |

Every number below is one run. The TP benchmark was also run on a second,
separate instance (see "Reproducibility").

## Throughput and per-request latency

### Tensor parallel

| Concurrency | TP | Completed | Output tok/s | Req/s | TTFT median ms | TTFT p99 ms | TPOT median ms | TPOT p99 ms |
|---|---|---|---|---|---|---|---|---|
| 1 | 1 | 24 | 26.0 | 0.2 | 252.2 | 257.0 | 37.1 | 37.2 |
| 1 | 2 | 24 | 45.3 | 0.4 | 178.6 | 180.8 | 21.1 | 21.4 |
| 1 | 4 | 24 | 73.4 | 0.6 | 130.3 | 131.8 | 12.9 | 13.4 |
| 8 | 1 | 64 | 124.4 | 1.0 | 1046.5 | 1987.4 | 55.7 | 66.6 |
| 8 | 2 | 64 | 210.5 | 1.6 | 720.1 | 1346.4 | 32.0 | 39.5 |
| 8 | 4 | 64 | 341.2 | 2.7 | 499.7 | 942.9 | 19.2 | 24.5 |
| 32 | 1 | 192 | 185.1 | 1.4 | 3034.1 | 8214.7 | 150.0 | 169.4 |
| 32 | 2 | 192 | 348.0 | 2.7 | 1604.9 | 5176.3 | 86.2 | 100.3 |
| 32 | 4 | 192 | 539.4 | 4.2 | 1113.3 | 3598.2 | 55.3 | 65.3 |

### Data parallel

| Concurrency | DP | Completed | Output tok/s | Req/s | TTFT median ms | TTFT p99 ms | TPOT median ms | TPOT p99 ms |
|---|---|---|---|---|---|---|---|---|
| 1 | 1 | 24 | 26.3 | 0.2 | 89.1 | 260.8 | 37.1 | 37.2 |
| 1 | 2 | 24 | 25.8 | 0.2 | 145.1 | 398.2 | 37.1 | 37.4 |
| 1 | 4 | 24 | 25.4 | 0.2 | 381.3 | 401.3 | 37.0 | 37.3 |
| 8 | 1 | 64 | 124.5 | 1.0 | 1052.2 | 1985.5 | 55.6 | 66.5 |
| 8 | 2 | 64 | 160.8 | 1.3 | 361.1 | 988.1 | 45.0 | 50.6 |
| 8 | 4 | 64 | 184.4 | 1.4 | 288.6 | 544.8 | 40.5 | 42.4 |
| 32 | 1 | 192 | 185.0 | 1.4 | 3026.8 | 8181.9 | 149.8 | 169.4 |
| 32 | 2 | 192 | 333.8 | 2.6 | 2012.2 | 3982.7 | 79.5 | 98.3 |
| 32 | 4 | 192 | 475.1 | 3.7 | 1195.0 | 2011.0 | 55.8 | 66.6 |

### Output tokens/s against one GPU

| Config | tok/s @ c=1 | x vs TP=1 | tok/s @ c=8 | x vs TP=1 | tok/s @ c=32 | x vs TP=1 |
|---|---|---|---|---|---|---|
| TP=1 | 26.0 | 1.00x | 124.4 | 1.00x | 185.1 | 1.00x |
| TP=2 | 45.3 | 1.74x | 210.5 | 1.69x | 348.0 | 1.88x |
| TP=4 | 73.4 | 2.82x | 341.2 | 2.74x | 539.4 | 2.91x |
| DP=1 | 26.3 | 1.01x | 124.5 | 1.00x | 185.0 | 1.00x |
| DP=2 | 25.8 | 0.99x | 160.8 | 1.29x | 333.8 | 1.80x |
| DP=4 | 25.4 | 0.98x | 184.4 | 1.48x | 475.1 | 2.57x |

## End-to-end latency and cost

End-to-end latency is per request (p50 and p95, nearest rank, from the
per-request latencies stored in each JSON). The cost column is the instance price
divided by output tokens per hour, at US$ 3.91 per hour on-demand. It counts output
tokens only and ignores the 512 input tokens of each request. With 24 requests,
the p95 at concurrency 1 is only the second-slowest request: do not read much into it.

| Config | Concurrency | Requests | Output tok/s | E2E p50 s | E2E p95 s | USD per 1M output tokens |
|---|---|---|---|---|---|---|
| TP=1 | 1 | 24 | 26.0 | 4.97 | 4.98 | 41.71 |
| TP=2 | 1 | 24 | 45.3 | 2.86 | 2.87 | 23.97 |
| TP=4 | 1 | 24 | 73.4 | 1.77 | 1.77 | 14.81 |
| TP=1 | 8 | 64 | 124.4 | 8.79 | 8.86 | 8.73 |
| TP=2 | 8 | 64 | 210.5 | 5.21 | 5.40 | 5.16 |
| TP=4 | 8 | 64 | 341.2 | 3.25 | 3.38 | 3.18 |
| TP=1 | 32 | 192 | 185.1 | 22.07 | 24.99 | 5.87 |
| TP=2 | 32 | 192 | 348.0 | 12.96 | 15.09 | 3.12 |
| TP=4 | 32 | 192 | 539.4 | 8.44 | 9.77 | 2.01 |
| DP=1 | 1 | 24 | 26.3 | 4.81 | 4.98 | 41.26 |
| DP=2 | 1 | 24 | 25.8 | 4.88 | 5.11 | 42.07 |
| DP=4 | 1 | 24 | 25.4 | 5.08 | 5.10 | 42.69 |
| DP=1 | 8 | 64 | 124.5 | 8.78 | 8.84 | 8.73 |
| DP=2 | 8 | 64 | 160.8 | 6.15 | 6.72 | 6.75 |
| DP=4 | 8 | 64 | 184.4 | 5.53 | 5.67 | 5.89 |
| DP=1 | 32 | 192 | 185.0 | 22.08 | 24.95 | 5.87 |
| DP=2 | 32 | 192 | 333.8 | 12.87 | 13.62 | 3.25 |
| DP=4 | 32 | 192 | 475.1 | 8.79 | 8.87 | 2.29 |

## Where the GPU time goes (Nsight Systems)

| Config | Replicas | GPU kernel time (s, all GPUs) | NCCL share | Compute share | Busiest / least busy replica |
|---|---|---|---|---|---|
| TP=1 | 1 | 42.50 | 0.0% | 100.0% | - |
| TP=2 | 1 | 50.42 | 19.1% | 80.9% | - |
| TP=4 | 1 | 66.53 | 36.1% | 63.9% | - |
| DP=1 | 1 | 41.00 | 0.0% | 100.0% | - |
| DP=2 | 2 | 47.65 | 0.0% | 100.0% | 1.00x |
| DP=4 | 4 | 67.70 | 0.0% | 100.0% | 1.09x |

Capture: 64 requests, concurrency 32, 512 in / 128 out, with Nsight on, so absolute speed is lower than in the benchmark tables. Only the split matters. NCCL time includes waiting for the other GPUs. For DP, a busiest/least-busy ratio near 1.00x means the load balancer spread the work evenly; with DP=1 there is nothing to compare.

Capture: 64 requests at concurrency 32, 512 in and 128 out, Nsight on, so only the
split matters. NCCL time includes waiting for the other GPUs. For DP a busiest to
least-busy ratio near 1.00x means the load balancer spread the work evenly.

- TP=1 spends no time in NCCL. TP=2 spends 19% and TP=4 spends 36% of GPU kernel
  time in all-reduce. That is the cost of sharding over PCIe, and it matches the
  scaling: 2.9x on four GPUs, about 73% efficiency.
- DP has no NCCL time. The replicas were evenly loaded (1.09x between the busiest
  and the least busy of four).
- The DP replicas run a different GEMM kernel than TP=1 (a CUTLASS tensor-op kernel
  holds 38% of GPU time at DP=2 and 53% at DP=4). With 16 or 8 requests per GPU the
  batches are smaller. This was not investigated further.

Per-kernel tables for every configuration: [`nsys-results.md`](../results/g4dn.12xlarge-4xT4/nsys/nsys-results.md).

## Grafana during the runs

The dashboard shipped with the playbook. Six screenshots, from two sessions on two
instances. In every one, the GPUs that are working show high utilization, memory near
13 GiB and power near 70 W, and the idle ones stay flat.

**Data parallel (second session).** One window per DP size. With DP=4 all four GPUs load
together and "requests running" peaks at 8 (32 clients over 4 replicas).

| DP=1 | DP=2 | DP=4 |
|---|---|---|
| ![DP=1](images/grafana-dp1.png) | ![DP=2](images/grafana-dp2.png) | ![DP=4](images/grafana-dp4.png) |

**Tensor parallel (first session).** These windows each cover several benchmark steps, so
the load appears as repeated bursts: concurrency 1, 8 and 32 in turn.

| TP=1 | TP=2 | TP=4 |
|---|---|---|
| ![TP=1](images/grafana-tp1.png) | ![TP=2](images/grafana-tp2.png) | ![TP=4](images/grafana-tp4.png) |

Note on the "vLLM generation tokens/s" panel: in the DP runs Prometheus scrapes vLLM through
the load balancer, so the panel shows one replica at a time and is not the total
throughput. Use the benchmark tables for throughput.

## Reproducibility

The TP benchmark was run on two separate instances on two different days of
setup (a fresh `site.yml` each time). Output tokens/s at each concurrency level:

| Concurrency | TP | First session | Second session | Difference |
|---|---|---|---|---|
| 1 | 1 | 26.2 | 26.0 | -0.6% |
| 1 | 2 | 45.1 | 45.3 | +0.5% |
| 1 | 4 | 73.2 | 73.4 | +0.2% |
| 8 | 1 | 125.3 | 124.4 | -0.7% |
| 8 | 2 | 209.6 | 210.5 | +0.4% |
| 8 | 4 | 340.8 | 341.2 | +0.1% |
| 32 | 1 | 188.6 | 185.1 | -1.9% |
| 32 | 2 | 346.1 | 348.0 | +0.5% |
| 32 | 4 | 540.0 | 539.4 | -0.1% |

All nine cells agree within 2%. The first session's raw table is in
[`results/g4dn.12xlarge-4xT4/first-session/`](../results/g4dn.12xlarge-4xT4/first-session).
The DP benchmark and the Nsight profiles were run once.

## What the data does and does not support

Supported by these measurements:

- On this node, with a 4B model and up to 32 concurrent requests, TP beat DP in
  throughput and in cost per token. At concurrency 32 on four GPUs: 539 against
  475 output tokens/s, US$ 2.01 against US$ 2.29 per million output tokens.
- TP scales to 2.9x on four T4s without NVLink, with 36% of GPU time spent in
  NCCL at TP=4.
- The load balancer adds almost nothing: DP=1 through nginx matches TP=1 (185.0
  against 185.1 tokens/s at concurrency 32).
- At concurrency 1, DP cannot beat a single GPU: one replica serves each request, so
  DP=2 and DP=4 give the same 25 to 26 tokens/s as TP=1. TP is the only option that lowers
  the latency of a single request.

Hypotheses, not shown here:

- DP has a tighter latency tail. At concurrency 32, p95 over p50 is 1.01 for DP=4
  and 1.16 for TP=4 (8.87 s and 9.77 s against medians of 8.79 s and 8.44 s). It
  is one run per cell.
- DP overtakes TP at higher concurrency. At 32 clients each of four replicas has
  only 8 requests in flight, which does not fill a T4. Nothing above 32 was measured.

Known limitation, not yet isolated: prefix caching was left at the vLLM default, and
`vllm bench serve` was run without `--seed`, so every run generates the same random
prompts. The warm-up and the three concurrency levels of one configuration therefore reuse
prompts, which can produce prefix-cache hits that skip prefill. The caches are per replica,
so the effect may differ between TP (one cache) and DP (one cache per GPU, requests spread by
the balancer). The 2% agreement between the two sessions does not test this, because both used
the same prompts. The unexplained TTFT at concurrency 1 (252 ms at TP=1, 89 ms at DP=1) is
consistent with it, but no cache hit counter was recorded. The planned re-run uses
`--no-enable-prefix-caching` and a different seed for the warm-up and each level.

Not measured: other models, other GPUs (L4, A100, H100, NVLink), pipeline
parallelism, time to first token at p95, output quality in fp16, repeated runs of
DP and Nsight.

## Reproduce

```bash
scripts/run_all.sh              # everything, on the host (a few hours on a g4dn.12xlarge, mostly model loading and waiting)
# or one piece at a time
ansible-playbook benchmark.yml
ansible-playbook benchmark_dp.yml
ansible-playbook profile.yml
ansible-playbook profile_dp.yml

# rebuild the tables with latency and cost from the JSON files
python3 scripts/bench_table.py results/g4dn.12xlarge-4xT4 --price-per-hour 3.91
```
