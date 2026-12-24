# GPU inference host: runbook

Reference Ansible playbook that turns a clean Ubuntu 22.04/24.04 server with
NVIDIA GPUs into a single-node inference host: pinned driver and CUDA, vLLM as
a systemd service, an authenticated OpenAI-compatible gateway, GPU and service
metrics, a default-deny firewall with an egress proxy, and a verification
playbook.

**Status:** validated with `ansible-playbook --syntax-check` and `ansible-lint`
(production profile), and run end to end on real hardware:

| Date | Provider / instance | GPUs | OS | Result |
|------|---------------------|------|----|--------|
| 2026-12-21 | AWS EC2 g4dn.12xlarge | 4x T4 16 GB | Ubuntu 24.04 | `site.yml` ok=70 changed=26 failed=0; second run ok=63 **changed=0**; `verify.yml` ok=23 failed=0; `benchmark.yml` ok=29 failed=0 |
| 2026-12-23 | AWS EC2 g4dn.12xlarge (new instance) | 4x T4 16 GB | Ubuntu 24.04 | `scripts/run_all.sh` end to end: site, verify, DP benchmark, Nsight profiles (TP and DP), second TP benchmark within 2% of the first |

Fourteen defects only a real run could find are listed in
[FIRST_RUN_BUGS.md](FIRST_RUN_BUGS.md); throughput, latency, cost and Nsight
numbers are in [BENCHMARK_RESULTS.md](BENCHMARK_RESULTS.md). Other GPU generations
(L4, A100, H100) have not been run: add a row when you do.

## 1. Requirements

- Ubuntu 22.04 or 24.04, x86_64, one or more NVIDIA GPUs, SSH access as a user
  with passwordless sudo.
- Ansible core 2.15 or newer on the control machine (`deb822_repository` and
  `result_format` are used).
- Outbound HTTPS from the host to the domains in `egress_allowed_domains`.
- At least as many GPUs as `vllm_tensor_parallel_size`.

## 2. Quick start

```bash
# 1. Point the inventory at the host
$EDITOR inventory/hosts.yml

# 2. Secrets (API keys, Grafana password). Encrypt afterwards.
scripts/gen-vault.sh
ansible-vault encrypt group_vars/all/vault.yml     # optional but recommended

# 3. Review the settings that matter
$EDITOR group_vars/all/main.yml
#    nvidia_driver_branch, vllm_model, vllm_tensor_parallel_size,
#    firewall_admin_cidrs (set this to your own address!)

# 4. Provision. First run reboots the host if the driver stack is replaced.
ansible-playbook site.yml                 # add --ask-vault-pass if encrypted

# 5. Prove it is idempotent: the second run must report changed=0
ansible-playbook site.yml

# 6. Verify GPUs, NCCL, gateway, metrics and network policy
ansible-playbook verify.yml
```

## 3. Run order and what each role does

| Order | Role | Purpose |
|-------|------|---------|
| 1 | `common` | OS check, base packages, kernel headers, nouveau blacklist, time sync |
| 2 | `egress_proxy` | squid on loopback with a domain allowlist; apt is pointed at it |
| 3 | `nvidia_driver` | Detects the installed driver, replaces it when needed, installs and holds the pinned branch, installs the CUDA toolkit, reboots, asserts the version |
| 4 | `vllm` | Dedicated user and virtualenv, pinned vLLM, systemd unit, waits for `/health` |
| 5 | `gateway` | nginx with TLS and API-key auth in front of vLLM, rate limiting, streaming-safe proxying |
| 6 | `monitoring` | GPU exporter (NVML), node exporter, Prometheus, Grafana with a provisioned dashboard |
| 7 | `firewall` | nftables default-deny ingress and egress. Always last |

## 4. Driver handling

The `nvidia_driver` role reads `nvidia-smi` and compares the major branch with
`nvidia_driver_branch`.

- **Branch differs or no driver:** old `nvidia-*`, `libnvidia-*`, `cuda-*`,
  `libcudnn*` and `lambda-*` packages are purged, legacy apt sources matching
  `nvidia_legacy_apt_source_patterns` are removed, the pinned packages are
  installed and put on hold, and the host reboots.
- **Branch matches:** nothing is replaced.
- **`nvidia_force_replace: true`:** performs the full replacement once even when
  the branch matches. A marker file (`/var/lib/gpu-playbook/driver-replaced`)
  keeps later runs idempotent. Delete the marker to force it again.
- **NVLink/NVSwitch (SXM) systems:** set `nvidia_install_fabricmanager: true`.
  Not needed on PCIe cards.
- Cloud images such as Lambda Stack ship their own driver, CUDA and apt
  repository. Inspect first with `dpkg -l | grep -E 'nvidia|cuda|lambda'` and
  `ls /etc/apt/sources.list.d`, then extend `nvidia_legacy_package_regex` or
  `nvidia_stop_services` if the image has other consumers (Docker, Jupyter).

## 5. Network policy

- **Ingress:** default drop. SSH (`firewall_ssh_port`) and Grafana come from
  `firewall_admin_cidrs`; the gateway port from `firewall_gateway_cidrs`.
  Prometheus, node exporter, GPU exporter and vLLM listen on loopback only.
- **Egress:** default drop. Only the squid user may open ports 80/443, and squid
  only allows `egress_allowed_domains` plus `egress_extra_domains`. DNS, NTP and
  DHCP are allowed directly.
- Add provider-specific apt mirrors to `egress_extra_domains`. If a download
  fails with a 403 from squid, check `/var/log/squid/access.log`.
- **Lock-out protection:** the firewall role refuses an empty admin list and the
  ruleset is syntax-checked with `nft -c` before it is installed. Keep a second
  session open when you first apply it, and use the provider console as the
  fallback.
- IPv6 inbound is limited to ICMPv6 and replies. Allowlists are IPv4.

## 6. Operations

| Task | How |
|------|-----|
| Service status | `systemctl status vllm nginx prometheus grafana-server gpu-exporter squid nftables` |
| vLLM logs | `journalctl -u vllm -f` |
| Change model or TP | edit `vllm_model` / `vllm_tensor_parallel_size`, run `ansible-playbook site.yml --tags vllm` |
| Rotate API keys | edit `gateway_api_keys` in the vault, run `--tags gateway` (nginx reloads) |
| Open a domain for egress | add to `egress_extra_domains`, run `--tags egress_proxy` |
| Upgrade driver branch | change `nvidia_driver_branch`, run `--tags nvidia_driver`. Expect a reboot and vLLM downtime |
| Upgrade vLLM | change `vllm_version`, run `--tags vllm` |
| Grafana | `https` is not terminated here. Reach it over an SSH tunnel: `ssh -L 3000:127.0.0.1:3000 user@host` |

Grafana reads `GF_SECURITY_ADMIN_PASSWORD` only when its database is first
created. Changing the password later is done in Grafana.

## 7. Verification (`verify.yml`)

Checks, in order: GPU count against tensor parallelism, `nvidia-smi topo -m`
(saved under `verify-output/<host>/topology.txt`), an NCCL all-reduce across the
tensor-parallel GPUs, services running, gateway rejecting a missing key,
`/v1/models` and a test chat completion with a key, Prometheus targets all up,
GPU metrics present, direct egress blocked, proxy allowing an allowlisted
domain and blocking another.

Expected topology depends on hardware: NVLink (`NV#`) on SXM systems, `PHB`/`SYS`
on PCIe. On a virtualised instance the topology can look different from the
physical machine.

## 8. Troubleshooting

| Symptom | Check |
|---------|-------|
| `nvidia-smi` fails after the reboot | `dkms status`, `journalctl -k | grep -i nvidia`, Secure Boot enabled? |
| `apt` hangs or 403 | squid log; domain missing from the allowlist |
| vLLM stays in `activating` | `journalctl -u vllm`; model download blocked by the proxy, or not enough VRAM for `vllm_max_model_len` |
| NCCL check fails | `NCCL_DEBUG=INFO`; on SXM systems confirm `nvidia-fabricmanager` runs |
| Locked out over SSH | provider console, then `nft flush ruleset` and fix `firewall_admin_cidrs` |
| Second run shows changes | note the task name; the driver, pip and apt tasks are the usual suspects |

## 9. Design decisions

- **vLLM** for continuous batching, tensor parallelism and an OpenAI-compatible
  API with no custom serving code.
- **Tensor parallelism** inside one node keeps the model sharded over the fast
  interconnect and keeps the playbook single-host.
- **Branch pinning plus apt hold** instead of an exact driver build: it is
  reproducible enough and survives `unattended-upgrades`.
- **Own virtualenv under `/opt/vllm`** so system Python packages and any
  pre-installed ML stack cannot affect serving.
- **nginx key map** for auth: small, auditable, no extra service. Keys are
  compared as bearer tokens at the gateway; vLLM itself is not exposed.
- **Custom NVML exporter** keeps the playbook self-contained. DCGM exporter is
  the better choice for a fleet.
- **Egress proxy with an allowlist** limits what a compromised process can reach
  and documents exactly which hosts provisioning needs.

## 9a. Model notes

The default is `Qwen/Qwen3-4B` (Apache-2.0, about 8 GB in bf16). It fits on a
single 16 GB GPU, so TP and DP can be compared on the same card type.

- **Thinking mode** is on by default. Clients that want short answers pass
  `chat_template_kwargs: {enable_thinking: false}`; `verify.yml` does.
- **FP8:** `Qwen/Qwen3-4B-FP8` is a drop-in `vllm_model` value on GPUs with native
  FP8 (L4, L40S, H100). It is not usable on T4. Fine-grained FP8 with TP=2 has not
  been exercised here: record the result before relying on it.
- **T4 (no bf16):** the default `vllm_extra_args` is `["--dtype", "half"]`, targeting
  g4dn.12xlarge (4x T4 16 GB, PCIe only, no NVLink). Turing has no FlashAttention-2,
  so vLLM falls back to another attention backend. On the real run Qwen3-4B in fp16
  loaded and served at TP=1, 2 and 4. Output quality was not evaluated.
- Measured on 4x T4 over PCIe (see BENCHMARK_RESULTS.md): output tokens/s at concurrency 32
  went from 185.1 (TP=1) to 348.0 (TP=2) and 539.4 (TP=4), about 2.9x on four GPUs.
  Nsight shows 36% of GPU kernel time in NCCL at TP=4. Data parallel (one replica per
  GPU behind a local nginx) reached 475.1 tokens/s at DP=4, so on this setup and up to
  32 concurrent requests TP was faster and cheaper per token. DP cannot lower the
  latency of one request. Higher concurrency, larger models and other GPUs were not
  measured, so do not generalize from this one cell.

## 9b. Benchmarking and profiling

All of these run after `site.yml` and restore the normal service when they finish,
even if a step fails.

| Playbook | What it does | Output |
|---|---|---|
| `benchmark.yml` | serves the model at TP=1, 2 and 4, runs `vllm bench serve` at concurrency 1, 8 and 32 (512 in, 128 out) | `bench-output/<host>/*.json`, `results.md` |
| `benchmark_dp.yml` | one single-GPU vLLM per GPU behind a local nginx (`least_conn`), DP=1, 2 and 4, same load | same directory, same table |
| `profile.yml` | Nsight Systems capture at each TP size, GPU kernel time split into compute and NCCL | `nsys/*.csv`, `nsys-results.md` |
| `profile_dp.yml` | the same capture for every replica at each DP size, with a busiest/least-busy ratio | same |
| `scripts/run_all.sh` | everything above in order, including the reboot, and resumes where it stopped | `bench-output/`, `evidence/`, `logs/` |

Run on the target host inside tmux (`-i inventory/hosts.yml -c local`). The
reboot after the driver install cannot be done by Ansible when it runs on the same
machine, so `run_all.sh` stops there and continues when you run it again.

`python3 scripts/bench_table.py bench-output/<host> --price-per-hour 3.91` rebuilds the
tables and adds per-request p50 and p95 latency and the cost per million output
tokens. Profiled runs are slower than normal ones and are never used for throughput.

For other GPUs, check `vllm_extra_args` first: Ampere and newer GPUs can drop
`--dtype half`, and a 4x L4 node needs `-e '{"vllm_extra_args": []}'`.

## 10. Known gaps before calling it production

- Single node: no autoscaling, no multi-node tensor/pipeline parallelism, no
  request routing between models.
- Self-signed TLS certificate. Use ACME or your CA.
- No alerting rules or SLOs; dashboards only.
- API keys are shared secrets with a flat rate limit, not per-tenant quotas.
- No canary or rolling upgrade: changing the driver or model restarts vLLM.
- Backups of nothing: the host is meant to be rebuilt from this repository.
- Not yet exercised on every GPU generation; confirm package names for your
  Ubuntu release and driver branch.
