# 节点自动部署器

部署器说明。上游服务收到加节点请求后触发本仓库的 `deploy-node` workflow，runner 通过 SSH 进入目标机装 Xray + REALITY，结果回传上游。

## 支持范围

- **只支持 Linux**（Debian/Ubuntu、RHEL/CentOS/Rocky/Alma、Alpine、Arch 均已适配安装方式）
- 非 Linux 会被识别并回「非 Linux 系统」
- 需要 root 或可 sudo 的 SSH 账号、密码登录
- 目标机 443 被占会自动换 8443/2087/2096/9443

## 密钥怎么走

密码**不进仓库、也不进 workflow inputs**（公开仓库的 run 详情能看到 inputs）：

1. 上游生成一次性 `job` 令牌，把 `{host,port,user,pass,svc_port}` 存进 KV，15 分钟过期
2. workflow 只拿 `job`，用 `curl` 取回参数
3. 部署完把日志回传，参数随即作废

## 文件

| 文件 | 作用 |
|---|---|
| `.github/workflows/deploy-node.yml` | 手动触发、取参数、调用脚本、回传结果 |
| `deploy.sh` | runner 侧：取参数 → SSH |
| `remote-deploy.sh` | 目标机侧：装环境、生成密钥、写配置、开防火墙、起服务 |

## 自测

Actions 页面 → `deploy-node` → Run workflow → 填上游生成的 job 令牌。
