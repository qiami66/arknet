# arknet

16 条美国 AnyTLS 线路的订阅自动刷新。GitHub Actions 定时用 6 个账号续签凭据，把结果推回本仓库；Cloudflare Worker 每 30 分钟叫醒它。

## 订阅地址

仓库公开，两个镜像任选。`raw.githubusercontent.com` 常被墙，`github.io` 一般能通：

| 客户端 | raw 镜像 | Pages 镜像 |
|---|---|---|
| 小火箭 / 通用 base64 | `https://raw.githubusercontent.com/qiami66/arknet/main/sub_live_base64.txt` | `https://qiami66.github.io/arknet/sub_live_base64.txt` |
| 明文 anytls 列表 | `https://raw.githubusercontent.com/qiami66/arknet/main/shadowrocket_anytls_live.txt` | `https://qiami66.github.io/arknet/shadowrocket_anytls_live.txt` |
| Clash / mihomo ≥ v1.18.6 | `https://raw.githubusercontent.com/qiami66/arknet/main/clash_config.yaml` | `https://qiami66.github.io/arknet/clash_config.yaml` |
| FlClash | `https://raw.githubusercontent.com/qiami66/arknet/main/flclash_config.yaml` | `https://qiami66.github.io/arknet/flclash_config.yaml` |
| Clash Verge 覆写（Merge） | `https://raw.githubusercontent.com/qiami66/arknet/main/clash_verge_merge.yaml` | `https://qiami66.github.io/arknet/clash_verge_merge.yaml` |

节点用 IP 直连 + 填 SNI，绕开 DNS 污染。`ipv6: false`、`fake-ip`、国内直连规则都在配置里写好了。

## 文件

| 文件 | 作用 |
|---|---|
| `refresh_all.py` | 重签 16 条 + 生成全部格式，唯一执行入口 |
| `client.py` | 复刻 `X-Content-Security` 请求签名 + 响应 AES 解密 |
| `crypto_ecb.py` | 纯 Python AES-256 / RSA PKCS#1 v1.5，零依赖 |
| `anytls_probe.py` | AnyTLS 认证探针，验活靠它 |
| `nodes_full.json` | 唯一数据源，16 条线路的当前凭据 |
| `assets/client-bff-rsa-prod2.public.pem` | 接口签名公钥 |
| 其余 `.yaml` / `.txt` | `refresh_all.py` 的生成物，不用手改 |

## 需要的东西

仓库 secret `ACCOUNTS_JSON`，就是 6 个账号：

```json
{"accounts":[{"label":"uplie5c68bp","email":"uplie5c68bp@gmail.com","password":"Aa123456!"}]}
```

## 手动跑

本机装 Python 3.10+，纯标准库，零依赖。

```bash
python refresh_all.py             # 重签全部
python refresh_all.py --check     # 不重签，只验活
python refresh_all.py --list      # 看槽位分配
python refresh_all.py --account uplie5c68bp   # 只重签一个账号名下的 3 条
```

## 刷新链路

```
Cloudflare Worker arknet-keepalive   cron */30 * * * *
  └─ 20 分钟内已有一条运行 → 跳过（等上一轮落地，别插队）
  └─ 否则 repository_dispatch 叫醒 GitHub
       ↓
GitHub Actions refresh.yml
  ├─ 还原 accounts.json（来自 secret ACCOUNTS_JSON）
  ├─ 逐条握手探活，每条探两次（约 15~30 秒）
  ├─ 16/16 全在线 → 跳过重签，什么都不提交
  └─ 掉一条        → 重签 16 条 → 提交 6 个产物 → Pages 几秒更新
       ↓
客户端按自己的间隔拉订阅（Clash Verge 当前 30 分钟）
```

`schedule` 也留着（`7,37 * * * *`），但 GitHub 对公开仓库的定时任务节流很狠，实测几小时才跑一次，靠它兜底，真正按点的是 Worker。

**核心原则：少刷。** 每重签一次，客户端手里的旧凭据立即作废；一个账号管 3 条线，一重签三条全换。所以只在真的掉线时才刷。

## 手动一键重签

`工具\arknet-强制重签.ps1`（在工作区，不在本仓库）：立刻叫醒 GitHub 跑一轮，等它落地，再从本机实测 16 条能不能握手。桌面有同名快捷方式。

## 说明

仓库是公开的，`nodes_full.json` 里是明文线路凭据。要收就转 Private，转完客户端别再用 raw / Pages 地址拉订阅。
