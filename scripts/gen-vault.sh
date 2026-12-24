#!/usr/bin/env bash
# Generates group_vars/all/vault.yml with random secrets. Refuses to overwrite.
set -euo pipefail
cd "$(dirname "$0")/.."
target="group_vars/all/vault.yml"
if [[ -e "$target" ]]; then
  echo "$target already exists, not overwriting" >&2
  exit 1
fi
umask 077
cat > "$target" <<EOF
---
gateway_api_keys:
  - "sk-$(openssl rand -hex 24)"
grafana_admin_password: "$(openssl rand -hex 16)"
vllm_hf_token: ""
EOF
echo "Wrote $target (mode 600). Encrypt it with: ansible-vault encrypt $target"
