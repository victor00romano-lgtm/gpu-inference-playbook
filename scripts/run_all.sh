#!/usr/bin/env bash
# Runs the whole thing on the GPU host itself, in order, and resumes after the reboot:
#   setup -> site.yml (+ reboot) -> verify.yml -> benchmark_dp.yml -> profile.yml -> profile_dp.yml -> benchmark.yml
# Run it inside tmux, from the playbook folder:   ./scripts/run_all.sh
# After the reboot, reconnect, open tmux again and run the same command: finished stages are skipped.
# Skip the TP benchmark repeat:  SKIP_TP=1 ./scripts/run_all.sh
# Start over from zero:          rm .run_all.state
set -uo pipefail
cd "$(dirname "$0")/.."

STATE=.run_all.state
LOGS=logs
EVID=evidence
AP=(ansible-playbook -i inventory/hosts.yml -c local)
mkdir -p "$LOGS" "$EVID"
touch "$STATE"

say() { printf '\n=== %s | %s\n' "$(date +%H:%M:%S)" "$*"; }
done_stage() { grep -qx "$1" "$STATE"; }
mark() { echo "$1" >> "$STATE"; }
fail() { say "STOPPED: $1"; say "Fix it and run ./scripts/run_all.sh again; finished stages are skipped."; exit 1; }

# run <stage> <logfile> <command...>: runs once, logs to $LOGS/<logfile>, stops on error.
run() {
  local stage=$1 log=$2; shift 2
  if done_stage "$stage"; then say "$stage already done, skipping"; return 0; fi
  say "$stage"
  "$@" 2>&1 | tee "$LOGS/$log"
  local rc=${PIPESTATUS[0]}
  [[ $rc -eq 0 ]] || fail "$stage failed (exit $rc), see $LOGS/$log"
  mark "$stage"
}

# 1. Tools
if ! done_stage setup; then
  say "setup: packages, ansible, secrets"
  sudo apt-get update -y && sudo apt-get install -y pipx python3-venv tmux acl openssl || fail "apt install"
  command -v ansible-playbook >/dev/null || { pipx install ansible-core && pipx ensurepath; }
  export PATH="$HOME/.local/bin:$PATH"
  command -v ansible-playbook >/dev/null || fail "ansible-playbook not found after pipx install"
  [[ -e group_vars/all/vault.yml ]] || ./scripts/gen-vault.sh
  mark setup
fi
export PATH="$HOME/.local/bin:$PATH"

# 2. site.yml, with one manual reboot when the driver was just replaced
if ! done_stage site; then
  say "site.yml"
  "${AP[@]}" site.yml 2>&1 | tee -a "$LOGS/site.log"
  rc=${PIPESTATUS[0]}
  if [[ $rc -eq 0 ]] && nvidia-smi -L >/dev/null 2>&1; then
    mark site
  elif ! nvidia-smi -L >/dev/null 2>&1 && ! done_stage rebooted; then
    mark rebooted
    say "Driver installed, rebooting now. Reconnect, run 'tmux new -As run', then ./scripts/run_all.sh"
    sleep 5
    sudo reboot
    exit 0
  else
    fail "site.yml failed (exit $rc), see $LOGS/site.log"
  fi
fi

# 3. Proof and numbers
run verify      verify.log      "${AP[@]}" verify.yml
nvidia-smi > "$EVID/nvidia.txt" 2>&1; nvidia-smi topo -m >> "$EVID/nvidia.txt" 2>&1

say "Take the Grafana screenshots now: DP runs next (DP=1, 2, 4), about 30 minutes"
run bench_dp    bench-dp.log    "${AP[@]}" benchmark_dp.yml
run profile     profile.log     "${AP[@]}" profile.yml
run profile_dp  profile-dp.log  "${AP[@]}" profile_dp.yml
if [[ "${SKIP_TP:-0}" != "1" ]]; then
  run bench_tp  bench-tp2.log   "${AP[@]}" benchmark.yml
fi

# 4. Collect everything in one folder
say "collecting evidence"
cp -r "$LOGS"/. "$EVID"/ 2>/dev/null
mkdir -p "$EVID/bench-output" "$EVID/verify-output"
cp -r bench-output/. "$EVID/bench-output/" 2>/dev/null
cp -r verify-output/. "$EVID/verify-output/" 2>/dev/null
say "DONE. Copy the folder '$EVID' to your computer, then TERMINATE the instance."
[[ -f bench-output/gpu01/timeline.log ]] && { echo; echo "Run times (use them to find each run in Grafana):"; cat bench-output/gpu01/timeline.log; }
echo "Main results: $EVID/bench-output/*/results.md and $EVID/bench-output/*/nsys/nsys-results.md"
