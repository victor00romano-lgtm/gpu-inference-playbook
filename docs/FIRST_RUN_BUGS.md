# What real runs found

Everything below passed `ansible-lint` (production profile) and `--syntax-check`
and still failed on a real g4dn.12xlarge (4x T4, Ubuntu 24.04). Each one was
fixed in the repo. Log kept in the order they appeared.

| # | Where | Symptom | Cause | Fix |
|---|-------|---------|-------|-----|
| 1 | egress_proxy (squid) | `squid -k parse` fails, service will not start | `huggingface.co` and `.huggingface.co` listed together; the dot form already covers the bare domain | Removed the bare entry from `egress_allowed_domains` |
| 2 | nvidia_driver | `No package matching 'cuda-toolkit-12-8' is available` | `cache_valid_time` kept the apt cache from refreshing after the CUDA keyring added its repo | Dropped `cache_valid_time` from the toolkit task (`update_cache: true` only) |
| 3 | nvidia_driver | Driver purged and reinstalled on every run (not idempotent) | On Ubuntu 24.04 `nvidia-driver-570-server` is a transitional package that pulls the 580 server driver, so the pinned 570 never matches the running 580 | Pin branch 580 (supports T4 and L4); replace logic compares the running major version to the pin |
| 4 | nvidia_driver | `reboot` module refuses: "would reboot the control node" | Playbook run with `-c local` on the target itself | `block/rescue` around the reboot with a clear message: run `sudo reboot`, reconnect, run again (it resumes) |
| 5 | gateway (nginx) | `nginx -t`: `could not build map_hash, increase map_hash_bucket_size: 64` | Long `Bearer <key>` strings do not fit the default bucket | `map_hash_bucket_size 256;` at the top of the api-keys conf |
| 6 | verify.yml | `Destination directory verify-output/gpu01 does not exist` | `copy` does not create the local destination directory | Create it first with `file: state=directory` (delegate_to localhost); use `playbook_dir`-absolute paths |
| 7 | verify.yml | `nftables is not running` although the ruleset was loaded | `nftables.service` is a oneshot unit; it exits after loading the rules, so `service_facts` reports it as stopped | Check `nft list ruleset` for `table inet filter` and `policy drop` instead of the unit state |
| 8 | benchmark.yml | `chmod: invalid mode: 'A+user:vllm:rx:allow'` when running a task as the `vllm` user | Becoming an unprivileged user needs `setfacl` (package `acl`) to share Ansible's temp files; without it Ansible falls back to a BSD-style `chmod A+` that GNU chmod rejects. Pipelining does not help with `-c local` | Added `acl` to the common base packages |
| 9 | profile.yml (Nsight) | `set_fact` fails: `object of type 'dict' has no attribute 'stdout'` | The second search for `nsys` sat in a block that was skipped (nsys was already installed), and a skipped task still overwrites the variable it registers | The second search registers its own variable and the result falls back to the first one |
| 10 | profile.yml (Nsight) | vLLM dies two seconds after start: `--cpuctxsw switch is not supported by the launch command after NVIDIA Nsight Systems v2021.5` | The script picked an `nsys` by path order and got a 2021.5 copy; that version does not take the option on `launch` | Pick the newest `nsys` by the version it reports (install one from the CUDA repo if older than 2023), and move `--sample=none --cpuctxsw=none` to `nsys start` |
| 11 | profile.yml (Nsight) | Run looks stuck at "waiting for /health" for up to 30 minutes | The wait does not know the service already died | Check 25 s after start that the service is still active, and fail right there if not |
| 12 | profile.yml (Nsight) | vLLM dies at start: `Session name 'vllmprof' is already in use` | A leftover nsys session from an interrupted run (Ctrl+C) kept the fixed name `vllmprof` taken, even after its processes were killed | Killing the processes was not enough (the name stayed taken), so every run now uses a fresh session name built from the start time |
| 13 | profile.yml (Nsight) | TP=1 profiled fine, then vLLM for TP=2 died in 2 s with `Session name '...' is already in use` | The fix for defect 12 was half right: the name was unique per run but identical for TP=1, 2 and 4 (and for GPU 0 at every DP size), and the previous step's session was still registered | One session name per step: `<run>t<TP>` for TP, `<run>d<DP>g<GPU>` for DP |
| 14 | profile.yml (Nsight) | TP=2 ran its load, then `nsys stats` failed: `tp2.nsys-rep does not exist` | The fix for 13 was applied with `sed`, which missed the `nsys start` and `nsys stop` lines. The service launched session `...t2` while start and stop used the old name, so no capture existed. Lint and syntax checks passed anyway | Same name at launch, start and stop, verified with `grep` after the change |

## Not bugs, but worth knowing

- Ansible 2.21 prints an `INJECT_FACTS_AS_VARS` deprecation warning
  (uses of `ansible_distribution_version` etc.). Harmless for now.
- Applying the nftables ruleset drops the SSH session that applied it
  (`Connection reset`). Run inside tmux; a new connection works.
- EC2 security group egress must allow outbound traffic for the first run
  (apt, PyPI, Hugging Face go through the proxy only after the firewall role).

## Lessons

- Lint and `--syntax-check` do not find defects that depend on the real host (packages,
  systemd behaviour, tools with state outside the process). Run on the real hardware early.
- After an automated text replacement, grep for every site the change should have touched.
  Defect 14 was a half-applied rename that every static check accepted.
- Tools that keep state outside the process (nsys sessions) need a name unique per use,
  not per run.

## Evidence

- First full run: `ok=70 changed=26 failed=0`
- Second run: `ok=63 changed=0 failed=0` (idempotent)
