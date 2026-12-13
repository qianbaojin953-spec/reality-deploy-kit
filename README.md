# vless-node-deployer

用 GitHub Actions 一键把一台干净的 Linux 机器变成可用的 VLESS + REALITY 节点：
自动识别发行版装依赖、生成 REALITY 密钥与 UUID、写 Xray 配置、开防火墙、起服务。

适合自建少量节点、又不想在本地装运维环境的人：点一次 workflow，等一两分钟拿结果。

## 为什么用 Actions 当部署机

不需要一台常驻的跳板机。GitHub 的 runner 天然是干净的 Linux 环境，跑完即销毁，
既不用维护，也不会成为新的单点。

## 支持范围

- 仅 Linux：Debian / Ubuntu、RHEL 系（CentOS、Rocky、Alma）、Alpine、Arch
- 非 Linux 会被识别并返回 `NOSUPPORT`
- 需要 root 或可 sudo 的账号、**密码登录**
- 目标端口被占时自动改用 8443 / 2087 / 2096 / 9443

## 秒密怎么传

SSH 密码不进仓库，也不作为 workflow input（公开仓库的 run 详情能看到 inputs）。

1. 由上游服务生成一次性 `job` 令牌，把 `{host, port, user, pass}` 暂存到它自己的存储里（短 TTL）
2. workflow 只拿 `job`，向该服务取回参数
3. 部署日志回传给该服务，参数随即作废

脱离上游也能用：把 `deploy.sh` 里的取参数部分换成本地变量即可。

## 用法

1. 仓库 Settings → Variables 加一条 `API_BASE`，填上游服务地址
2. Actions 页面选 `deploy-node` → Run workflow → 填 `job`
3. 成功后尾行输出 `DEPLOYED <publicKey> <shortId> <port>`，据此拼 `vless://` 链接

## 目录

| 文件 | 作用 |
|---|---|
| `.github/workflows/deploy-node.yml` | 手动触发、取参数、调用脚本、回传结果 |
| `deploy.sh` | runner 侧：取参数 → SSH |
| `remote-deploy.sh` | 目标机侧：装依赖、生成密钥、写配置、开防火墙、起服务 |

## 注意

- REALITY 默认 dest 用 `www.microsoft.com`，可自行改
- 配置里带 `api` 与 `stats`，方便上游按用户统计流量
- 生成的私钥只落在目标机，公钥与 shortId 才回传

## License

MIT
