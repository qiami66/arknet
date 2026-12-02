# arknet

16 条美国 AnyTLS 线路的订阅自动刷新。GitHub Actions 定时用 6 个账号重新签一遍凭据，把结果推回本仓库。

## 订阅地址

仓库公开，直接拉 raw：

| 客户端 | 地址 |
|---|---|
| 小火箭 / 通用 base64 | `https://raw.githubusercontent.com/qiami66/arknet/main/sub_live_base64.txt` |
| 明文 anytls 列表 | `https://raw.githubusercontent.com/qiami66/arknet/main/shadowrocket_anytls_live.txt` |
| Clash / mihomo ≥ v1.18.6 | `https://raw.githubusercontent.com/qiami66/arknet/main/clash_config.yaml` |
| FlClash | `https://raw.githubusercontent.com/qiami66/arknet/main/flclash_config.yaml` |
| Clash Verge 覆写（Merge） | `https://raw.githubusercontent.com/qiami66/arknet/main/clash_verge_merge.yaml` |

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
| 其余 `.yaml` / `.txt` / `.md` | `refresh_all.py` 的生成物，不用手改 |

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

## 工作流

`.github/workflows/refresh.yml`：`schedule` 起来 → 把 `ACCOUNTS_JSON` 还原成 `accounts.json` → `python refresh_all.py` → 6 个产物有变动就 commit + push。

GitHub 对 `schedule` 有节流，`*/30` 实际跑成 2 小时左右一次。凭据寿命 8~10 小时，够用。

## 说明

仓库是公开的，`nodes_full.json` 里是明文线路凭据。要收就转 Private，转完客户端别再用 raw 地址拉订阅。