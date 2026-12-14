#!/usr/bin/env bash
# 在 GitHub runner 上执行：取回参数 → SSH 到目标机装 xray → 输出 DEPLOYED <pbk> <sid> <port>
set -euo pipefail
JOB="${1:?job token}"
API_BASE="${API_BASE:?}"

curl -fsS -H "authorization: Bearer $JOB" "$API_BASE/v1/deploy/job" -o /tmp/job.json
HOST=$(jq -r '.host' /tmp/job.json)
PORT=$(jq -r '.port // 22' /tmp/job.json)
USER=$(jq -r '.user // "root"' /tmp/job.json)
PASS=$(jq -r '.pass' /tmp/job.json)
SVC=$(jq -r '.svc_port // 443' /tmp/job.json)
AGENT_KEY=$(jq -r '.agent_key // ""' /tmp/job.json)

[ -n "$HOST" ] && [ -n "$PASS" ] || { echo "NOSUPPORT:任务参数缺失"; exit 3; }

export SSHPASS="$PASS"
sshpass -e ssh -o StrictHostKeyChecking=no -o ConnectTimeout=15 \
  -o PreferredAuthentications=password,keyboard-interactive -o PubkeyAuthentication=no -o NumberOfPasswordPrompts=1 \
  -p "$PORT" "$USER@$HOST" \
  "SVC_PORT=$SVC AGENT_KEY=$AGENT_KEY bash -s" < "$(dirname "$0")/remote-deploy.sh"
