# GPU Inference Playbook

Ansible reference playbook (benchmarks and Nsight profiles included) that turns a bare Ubuntu 22.04/24.04 server with NVIDIA
GPUs into a production-style LLM inference host, plus a measured comparison of tensor
parallel and data parallel serving on 4x T4 over PCIe.

[![ansible-lint](https://img.shields.io/badge/ansible--lint-production%20profile-brightgreen)](.ansible-lint)
[![license](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

## What you get

- Pinned NVIDIA driver and CUDA toolkit, with driver replacement that stays idempotent.
- vLLM as a systemd service with configurable tensor parallelism.
- An authenticated, rate-limited, OpenAI-compatible gateway (nginx, TLS).
- GPU, node and vLLM metrics in Prometheus, with a Grafana dashboard provisioned.
- A default-deny firewall (nftables) with an allowlist egress proxy (squid).
- `verify.yml`: GPU count and topology, NCCL all-reduce, a test completion, policy checks.
- Benchmarks (`benchmark.yml`, `benchmark_dp.yml`) and Nsight Systems profiles
  (`profile.yml`, `profile_dp.yml`) that write their own result tables.
- Idempotent: a second run reports `changed=0` (checked on a real 4x T4 node).
- An English [runbook](docs/RUNBOOK.md) and a log of the [14 defects](docs/FIRST_RUN_BUGS.md)
  that only a real run found (the lint and syntax checks passed on all of them).

## Results in short

Qwen3-4B, fp16, vLLM 0.35.0, one AWS g4dn.12xlarge (4x T4 16 GB, PCIe, no NVLink),
512 input and 128 output tokens, 32 concurrent requests. One run per cell.

| Config | Output tok/s | vs 1 GPU | E2E p50 / p95 (s) | US$ per 1M output tokens |
|---|---|---|---|---|
| 1 GPU | 185.1 | 1.00x | 22.07 / 24.99 | 5.87 |
| TP=2 | 348.0 | 1.88x | 12.96 / 15.09 | 3.12 |
| TP=4 | 539.4 | 2.91x | 8.44 / 9.77 | 2.01 |
| DP=2 | 333.8 | 1.80x | 12.87 / 13.62 | 3.25 |
| DP=4 | 475.1 | 2.57x | 8.79 / 8.87 | 2.29 |

- On this node, with a 4B model and up to 32 concurrent requests, TP beat DP in throughput
  and in cost per token.
- Nsight Systems: NCCL takes 19% of GPU kernel time at TP=2 and 36% at TP=4. DP has none.
- DP matched TP in the tail (p95 close to p50) but with one run per cell this is a
  hypothesis, not a result. DP overtaking TP at higher concurrency was not measured.
- The TP numbers reproduced on a second instance within 2% in all nine cells.
- Not yet isolated: prefix caching was on and the random prompts repeat across runs (same seed), which may favor TP over DP. A re-run with caching off is planned; see the limitations in the results document.

![Grafana during the DP=4 run](docs/images/grafana-dp4.png)

Full tables, setup, caveats and what the data does not support:
[docs/BENCHMARK_RESULTS.md](docs/BENCHMARK_RESULTS.md). Raw JSON, timeline and Nsight
reports: [results/g4dn.12xlarge-4xT4/](results/g4dn.12xlarge-4xT4).

## Quick start

```bash
scripts/gen-vault.sh                       # API key and Grafana password
$EDITOR inventory/hosts.yml group_vars/all/main.yml
ansible-playbook site.yml                  # first run may reboot for the new driver
ansible-playbook site.yml                  # second run: expect changed=0
ansible-playbook verify.yml
```

Before exposing the host, set `firewall_admin_cidrs` in `group_vars/all/main.yml` to your
own address (the default allows the whole internet to reach SSH). To run everything on the
GPU host itself, including benchmarks and profiles, use `scripts/run_all.sh` inside tmux.

## Repository layout

```
site.yml, verify.yml                  provision and verify
benchmark.yml, benchmark_dp.yml       TP and DP throughput benchmarks
profile.yml, profile_dp.yml           Nsight Systems profiles
roles/                                common, egress_proxy, nvidia_driver, vllm,
                                      gateway, monitoring, firewall
tasks/, benchmark/templates/          steps and unit templates used by the benchmarks
scripts/                              run_all.sh, bench_table.py, nsys_summary.py, gen-vault.sh
results/                              raw data from the measured runs
docs/                                 RUNBOOK, BENCHMARK_RESULTS, FIRST_RUN_BUGS, images
```

What each role does is in [section 3 of the runbook](docs/RUNBOOK.md#3-run-order-and-what-each-role-does).

## Limits

- Single node. No autoscaling, no multi-node parallelism, no per-tenant quotas.
- Self-signed TLS certificate, no alerting rules.
- Validated on T4 only. Other GPUs (L4, A100, H100) are untested.
- The benchmark covers one model size, 4B. Output quality in fp16 was not evaluated.

More in [section 10 of the runbook](docs/RUNBOOK.md#10-known-gaps-before-calling-it-production).

## License

[MIT](LICENSE)
