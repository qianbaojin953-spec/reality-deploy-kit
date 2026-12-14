#!/usr/bin/env bash
# 目标机上执行；只支持 Linux。成功时输出：DEPLOYED <pbk> <sid> <port>
set -e
[ "$(uname -s)" = "Linux" ] || { echo "NOSUPPORT:非 Linux 系统"; exit 3; }
if [ -r /etc/os-release ]; then . /etc/os-release; fi

FAMILY=other
command -v apt-get >/dev/null && FAMILY=deb
command -v dnf >/dev/null && FAMILY=rhel
command -v yum >/dev/null && [ "$FAMILY" = other ] && FAMILY=rhel
command -v apk >/dev/null && FAMILY=alpine
command -v pacman >/dev/null && FAMILY=arch

case "$FAMILY" in
  deb) export DEBIAN_FRONTEND=noninteractive; apt-get update -qq >/dev/null 2>&1 || true
       apt-get install -y -qq curl unzip xxd >/dev/null 2>&1 || apt-get install -y -qq curl unzip bsdextrautils >/dev/null 2>&1 || true ;;
  rhel) dnf install -y -q curl unzip vim-common >/dev/null 2>&1 || yum install -y -q curl unzip vim-common >/dev/null 2>&1 || true ;;
  alpine) apk add --no-cache curl unzip xxd >/dev/null 2>&1 || true ;;
  arch) pacman -Sy --noconfirm curl unzip vim >/dev/null 2>&1 || true ;;
esac
command -v curl >/dev/null || { echo "NOSUPPORT:缺少 curl"; exit 4; }

PORT="${SVC_PORT:-443}"
# 先停掉旧实例，避免它占着 443 让本次被迫换端口
command -v systemctl >/dev/null && systemctl stop xray >/dev/null 2>&1 || true
pkill -f "xray run" >/dev/null 2>&1 || true
sleep 1
if command -v ss >/dev/null && ss -ltn 2>/dev/null | grep -q ":$PORT "; then
  for c in 8443 2087 2096 9443; do ss -ltn 2>/dev/null | grep -q ":$c " || { PORT=$c; break; }; done
fi

command -v xray >/dev/null || bash -c "$(curl -sL https://github.com/XTLS/Xray-install/raw/main/install-release.sh)" @ install >/dev/null 2>&1
command -v xray >/dev/null || { echo "NOSUPPORT:xray 安装失败"; exit 5; }

K=$(xray x25519); PBK=$(sed -n 's/^.*PublicKey): //p' <<<"$K"); [ -n "$PBK" ] || PBK=$(sed -n 's/^.*PublicKey: //p' <<<"$K")
PRI=$(sed -n 's/^PrivateKey: //p' <<<"$K")
command -v xxd >/dev/null && SID=$(head -c8 /dev/urandom | xxd -p) || SID=$(head -c8 /dev/urandom | od -An -tx1 | tr -d ' \n')
UUID=$(cat /proc/sys/kernel/random/uuid)

mkdir -p /usr/local/etc/xray
cat > /usr/local/etc/xray/config.json <<JSON
{"log":{"loglevel":"warning"},"api":{"tag":"api","services":["HandlerService","StatsService"]},"stats":{},"policy":{"levels":{"0":{"statsUserUplink":true,"statsUserDownlink":true}}},"inbounds":[{"tag":"vless-in","listen":"0.0.0.0","port":$PORT,"protocol":"vless","settings":{"clients":[{"id":"$UUID","flow":"xtls-rprx-vision","email":"seed","level":0}],"decryption":"none"},"streamSettings":{"network":"tcp","security":"reality","realitySettings":{"show":false,"dest":"www.microsoft.com:443","xver":0,"serverNames":["www.microsoft.com"],"privateKey":"$PRI","shortIds":["$SID"]}}},{"tag":"api","listen":"127.0.0.1","port":10085,"protocol":"dokodemo-door","settings":{"address":"127.0.0.1"}}],"outbounds":[{"protocol":"freedom","tag":"direct"},{"protocol":"blackhole","tag":"block"}],"routing":{"rules":[{"type":"field","inboundTag":["api"],"outboundTag":"api"}]}}
JSON

command -v firewall-cmd >/dev/null && { firewall-cmd --permanent --add-port=$PORT/tcp >/dev/null 2>&1; firewall-cmd --reload >/dev/null 2>&1; } || true
command -v ufw >/dev/null && ufw allow $PORT/tcp >/dev/null 2>&1 || true

systemctl enable xray >/dev/null 2>&1 || true
systemctl restart xray; sleep 2
systemctl is-active xray >/dev/null || { echo "NOSUPPORT:xray 启动失败"; exit 6; }
# 顺带装本机 agent（加用户/统计/回取），供上游调用
if [ -n "${AGENT_KEY:-}" ]; then
  mkdir -p /opt/xagent
  curl -fsSL "https://raw.githubusercontent.com/${REPO:-qianbaojin953-spec/reality-deploy-kit}/main/agent.py" -o /opt/xagent/agent.py || true
  cat > /etc/systemd/system/xagent.service <<U
[Unit]
Description=xray agent
After=network.target xray.service
[Service]
Environment=PORT=8080
Environment=AGENT_KEY=$AGENT_KEY
Environment=FLOW=xtls-rprx-vision
ExecStart=/usr/bin/python3 /opt/xagent/agent.py
Restart=always
[Install]
WantedBy=multi-user.target
U
  command -v python3 >/dev/null || (command -v apt-get >/dev/null && apt-get install -y -qq python3 >/dev/null 2>&1)
  systemctl daemon-reload 2>/dev/null || true
  systemctl enable xagent >/dev/null 2>&1 || true
  systemctl restart xagent
  command -v ufw >/dev/null && ufw allow 8080/tcp >/dev/null 2>&1 || true
fi

echo "DEPLOYED $PBK $SID $PORT"
