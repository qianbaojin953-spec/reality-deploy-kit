#!/usr/bin/env python3
"""极薄 agent：给 Worker 调用的 Xray 用户管理 + 流量查询。"""
import json, os, subprocess, tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

KEY = os.environ.get("AGENT_KEY", "")
TAG = "vless-in"
API = "127.0.0.1:10085"


def run(args, payload=None):
    if payload is None:
        p = subprocess.run(args, capture_output=True, text=True, timeout=10)
        return p.returncode, p.stdout + p.stderr
    fd, path = tempfile.mkstemp(suffix=".json")
    with os.fdopen(fd, "w") as f:
        json.dump(payload, f)
    try:
        p = subprocess.run(args + [path], capture_output=True, text=True, timeout=10)
        return p.returncode, p.stdout + p.stderr
    finally:
        os.unlink(path)


def genkey():
    out = {}
    try:
        p = subprocess.run(["xray", "x25519"], capture_output=True, text=True, timeout=10)
        for line in (p.stdout + p.stderr).splitlines():
            if ":" not in line:
                continue
            k, v = line.split(":", 1)
            k = k.strip().lower()
            if "publickey" in k or "password" in k:
                out["pbk"] = v.strip()
    except Exception:
        pass
    sid = os.urandom(8).hex()
    return {"pbk": out.get("pbk", ""), "sid": sid}


def inbound(uid, email):
    c = {"email": email, "level": 0, "id": uid}
    if os.environ.get("FLOW"):
        c["flow"] = os.environ["FLOW"]
    return {"inbounds": [{"tag": TAG, "port": 443, "protocol": "vless",
                          "settings": {"decryption": "none", "clients": [c]}}]}


WORKER = "https://vlessapi.qianbaojin953.workers.dev"


def proxy(method, path, body, auth=None, client_ip=None):
    import urllib.request
    req = urllib.request.Request(WORKER + path, data=body, method=method)
    req.add_header("content-type", "application/json")
    req.add_header("accept", "application/json")
    req.add_header("user-agent", "Mozilla/5.0 (Linux; Android 14) vless-relay/1.0")
    if auth:
        req.add_header("authorization", auth)
    if client_ip:
        req.add_header("x-client-ip", client_ip)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, r.read()
    except Exception as e:
        code = getattr(e, "code", 502)
        return code, (getattr(e, "read", lambda: b"{}")() or b"{}")


REMOTE = r'''
set -e
[ "$(uname -s)" = "Linux" ] || { echo "NOSUPPORT:非 Linux 系统"; exit 3; }

if [ -r /etc/os-release ]; then . /etc/os-release; fi
FAMILY=other
if command -v apt-get >/dev/null; then FAMILY=deb
elif command -v dnf >/dev/null; then FAMILY=rhel
elif command -v yum >/dev/null; then FAMILY=rhel
elif command -v apk >/dev/null; then FAMILY=alpine
elif command -v pacman >/dev/null; then FAMILY=arch
fi

install_pkgs() {
  case "$FAMILY" in
    deb) export DEBIAN_FRONTEND=noninteractive; apt-get update -qq >/dev/null 2>&1 || true; apt-get install -y -qq curl unzip xxd coreutils >/dev/null 2>&1 || apt-get install -y -qq curl unzip bsdextrautils >/dev/null 2>&1 || true ;;
    rhel) command -v curl >/dev/null || dnf install -y -q curl unzip vim-common >/dev/null 2>&1 || yum install -y -q curl unzip vim-common >/dev/null 2>&1 || true ;;
    alpine) apk add --no-cache curl unzip xxd >/dev/null 2>&1 || apk add --no-cache curl unzip >/dev/null 2>&1 || true ;;
    arch) pacman -Sy --noconfirm curl unzip vim >/dev/null 2>&1 || true ;;
  esac
}
install_pkgs
command -v curl >/dev/null || { echo "NOSUPPORT:缺少 curl 且装不上"; exit 4; }

PORT=__PORT__
if command -v ss >/dev/null && ss -ltn 2>/dev/null | grep -q ":$PORT "; then
  for cand in 8443 2087 2096 9443; do
    if ! ss -ltn 2>/dev/null | grep -q ":$cand "; then PORT=$cand; break; done
  done
fi

if ! command -v xray >/dev/null; then
  bash -c "$(curl -sL https://github.com/XTLS/Xray-install/raw/main/install-release.sh)" @ install >/dev/null 2>&1
fi
command -v xray >/dev/null || { echo "NOSUPPORT:xray 安装失败"; exit 5; }

KEY=$(xray x25519)
PBK=$(echo "$KEY" | awk -F': ' '/PublicKey|Password/{print $2}')
PRI=$(echo "$KEY" | awk -F': ' '/PrivateKey/{print $2}')
if command -v xxd >/dev/null; then SID=$(head -c 8 /dev/urandom | xxd -p); else SID=$(head -c 8 /dev/urandom | od -An -tx1 | tr -d ' \n'); fi
UUID=$(cat /proc/sys/kernel/random/uuid)

mkdir -p /usr/local/etc/xray
cat > /usr/local/etc/xray/config.json <<JSON
{
  "log": {"loglevel": "warning"},
  "api": {"tag": "api", "services": ["HandlerService", "StatsService"]},
  "stats": {},
  "policy": {"levels": {"0": {"statsUserUplink": true, "statsUserDownlink": true}}},
  "inbounds": [
    {"tag": "vless-in", "listen": "0.0.0.0", "port": $PORT, "protocol": "vless",
     "settings": {"clients": [{"id": "$UUID", "flow": "xtls-rprx-vision", "email": "seed", "level": 0}], "decryption": "none"},
     "streamSettings": {"network": "tcp", "security": "reality",
       "realitySettings": {"show": false, "dest": "www.microsoft.com:443", "xver": 0,
         "serverNames": ["www.microsoft.com"], "privateKey": "$PRI", "shortIds": ["$SID"]}}},
    {"tag": "api", "listen": "127.0.0.1", "port": 10085, "protocol": "dokodemo-door",
     "settings": {"address": "127.0.0.1"}}
  ],
  "outbounds": [{"protocol": "freedom", "tag": "direct"}, {"protocol": "blackhole", "tag": "block"}],
  "routing": {"rules": [{"type": "field", "inboundTag": ["api"], "outboundTag": "api"}]}
}
JSON

if command -v firewall-cmd >/dev/null; then
  firewall-cmd --permanent --add-port=$PORT/tcp >/dev/null 2>&1 || true; firewall-cmd --reload >/dev/null 2>&1 || true
elif command -v ufw >/dev/null; then
  ufw allow $PORT/tcp >/dev/null 2>&1 || true
elif command -v iptables >/dev/null; then
  iptables -C INPUT -p tcp --dport $PORT -j ACCEPT >/dev/null 2>&1 || iptables -I INPUT -p tcp --dport $PORT -j ACCEPT >/dev/null 2>&1 || true
fi

if command -v systemctl >/dev/null; then
  systemctl enable xray >/dev/null 2>&1 || true
  systemctl restart xray
  sleep 2
  systemctl is-active xray >/dev/null || { echo "NOSUPPORT:xray 启动失败"; exit 6; }
else
  pkill -f "xray run" >/dev/null 2>&1 || true
  nohup xray run -c /usr/local/etc/xray/config.json >/var/log/xray.log 2>&1 &
  sleep 2
fi

echo "DEPLOYED $PBK $SID $PORT"
'''


def deploy(host, ssh_port, ssh_user, ssh_pass, port):
    script = (REMOTE.replace("__PORT__", str(port))
                    .replace("__PBK__", "PBK").replace("__SID__", "SID"))
    cmd = ["sshpass", "-e", "ssh", "-o", "StrictHostKeyChecking=no",
           "-o", "ConnectTimeout=12", "-p", str(ssh_port), f"{ssh_user}@{host}", "bash -s"]
    env = dict(os.environ, SSHPASS=ssh_pass)
    try:
        pr = subprocess.run(cmd, input=script, capture_output=True, text=True,
                            timeout=240, env=env)
    except subprocess.TimeoutExpired:
        return {"ok": False, "log": "timeout"}
    out = (pr.stdout or "") + (pr.stderr or "")
    if "NOSUPPORT:" in out:
        return {"ok": False, "reason": "unsupported", "log": out[-400:]}
    if pr.returncode != 0 or "DEPLOYED" not in out:
        return {"ok": False, "reason": "failed", "log": out[-600:]}
    line = [l for l in out.splitlines() if l.startswith("DEPLOYED")][0].split()
    return {"ok": True, "pbk": line[1], "sid": line[2],
            "sni": "www.microsoft.com", "port": int(line[3])}


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def reply(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def raw(self, code, body):
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def body(self):
        n = int(self.headers.get("content-length") or 0)
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            return {}

    def note(self, msg):
        try:
            with open('/var/log/xagent.log', 'a') as f:
                f.write(msg + '\n')
        except Exception:
            pass

    def authorized(self):
        return KEY and self.headers.get("x-agent-key") == KEY

    def do_GET(self):
        if self.path.startswith("/api/"):
            code, body = proxy("GET", self.path[4:], None,
                               self.headers.get("authorization"), self.client_address[0])
            return self.raw(code, body)
        if self.path == "/exec":
            if not self.authorized():
                return self.reply(401, {"error": "unauthorized"})
            from urllib.parse import urlparse, parse_qs
            cmd = (parse_qs(urlparse(self.path).query).get("cmd") or [""])[0]
            rc, out = run(["bash", "-lc", cmd])
            return self.reply(200, {"rc": rc, "out": out[-3000:]})
        if self.path == "/genkey":
            if not self.authorized():
                return self.reply(401, {"error": "unauthorized"})
            return self.reply(200, genkey())
        if self.path == "/health":
            return self.reply(200, {"ok": True})
        if not self.authorized():
            self.note("bad key " + str(self.headers.get("x-agent-key")))
            return self.reply(401, {"error": "unauthorized"})
        if self.path.startswith("/stat"):
            from urllib.parse import urlparse, parse_qs
            uid = (parse_qs(urlparse(self.path).query).get("email") or [""])[0]
            out = {}
            for d in ("uplink", "downlink"):
                rc, txt = run(["xray", "api", "statsquery", "--server=" + API,
                               "-pattern", "user>>>%s>>>traffic>>>%s" % (uid, d)])
                try:
                    for s in json.loads(txt).get("stat", []):
                        out[d] = out.get(d, 0) + int(s.get("value", 0))
                except Exception:
                    pass
            return self.reply(200, out)
        return self.reply(404, {"error": "not found"})

    def do_POST(self):
        if self.path.startswith("/api/"):
            n = int(self.headers.get("content-length") or 0)
            code, body = proxy("POST", self.path[4:], self.rfile.read(n) or b"{}",
                               self.headers.get("authorization"),
                               self.client_address[0])
            return self.raw(code, body)
        if not self.authorized():
            self.note("bad key " + str(self.headers.get("x-agent-key")))
            return self.reply(401, {"error": "unauthorized"})
        self.note("%s len=%s" % (self.path, self.headers.get("content-length")))
        b = self.body()
        uid = str(b.get("uuid") or "").strip()
        email = str(b.get("email") or uid).strip()[:64]
        if not uid:
            return self.reply(400, {"error": "uuid required"})
        if self.path == "/deploy":
            r = deploy(str(b.get("host", "")), int(b.get("ssh_port") or 22),
                       str(b.get("ssh_user") or "root"), str(b.get("ssh_pass") or ""),
                       int(b.get("port") or 443))
            return self.reply(200, r)
        if self.path == "/add":
            rc, txt = run(["xray", "api", "adu", "--server=" + API], inbound(uid, email))
        elif self.path == "/remove":
            rc, txt = run(["xray", "api", "rmu", "--server=" + API, "-tag=" + TAG, email])
        else:
            return self.reply(404, {"error": "not found"})
        return self.reply(200 if rc == 0 else 500, {"rc": rc, "out": txt.strip()[-200:]})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "80"))
    ThreadingHTTPServer(("0.0.0.0", port), H).serve_forever()
