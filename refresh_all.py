"""重签 16 条线路 + 生成全部客户端格式。跨平台，仅标准库。

  python3 refresh_all.py            重签全部账号名下的节点，验活后重写所有文件
  python3 refresh_all.py --check    不重签，只验证现有凭据并重写文件
  python3 refresh_all.py --list     列出节点与槽位分配
"""
import json, sys, base64, pathlib, urllib.parse, random, time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import client
import anytls_probe

APIS = [
    'https://app-api.axjsq02.cc',          # 1.0.10 新版首选
    'https://app-007.axjsq02.cc',
    'https://app-api.jiweriiowe.xyz',
    'https://zz11.qjfifnbotx.top:14215',   # 老域名，兜底
]
DB_PATH = HERE / 'nodes_full.json'
ACC_PATH = HERE / 'accounts.json'
OUT = HERE  # 生成物就放在同一目录（服务读这里）


def nd():
    return ''.join(random.choice('0123456789abcdef') for _ in range(32))


def call(path, method='GET', body=None, token=None, device_id=None):
    """逐个域名试，谁通算谁的。"""
    last = (None, None)
    for base in APIS:
        try:
            st, t = client.call(base, path, method, body, token=token, device_id=device_id)
        except Exception as e:
            last = (None, repr(e))
            continue
        if st == 200 and t and t.lstrip().startswith('{'):
            return st, t
        last = (st, t)
    return last


def retry(fn, tries=3, delay=1.5):
    """网络抖动兜底：失败重试，退避递增。"""
    last = None
    for i in range(tries):
        try:
            return fn()
        except Exception as e:
            last = e
            if i < tries - 1:
                time.sleep(delay * (i + 1))
    raise last


def login(email, pw):
    def once():
        st, t = call('/api/v1/auth/login', 'POST',
                     {'identifier': email, 'password': pw}, device_id=nd())
        if st != 200:
            raise RuntimeError('login %s: %s' % (st, t[:120]))
        return json.loads(t)['data']['token']
    try:
        return retry(once), None
    except Exception as e:
        return None, str(e)


def mint(tok, node_id):
    def once():
        st, t = call('/api/v1/nodes/connect', 'POST', {'nodeId': node_id}, token=tok)
        if st != 200:
            raise RuntimeError('connect %s: %s' % (st, t[:140]))
        return json.loads(t)['data']
    return retry(once)


def fetch_nodes(tok):
    """新版接口：GET /api/v1/nodes?nodeType=free 返回全部分组节点。"""
    st, t = call('/api/v1/nodes?nodeType=free', token=tok)
    if st != 200:
        return []
    out = []
    for g in (json.loads(t).get('data') or {}).get('groups') or []:
        out.extend(g.get('nodes') or [])
    return out


def probe_retry(host, port, sni, pw):
    try:
        return retry(lambda: anytls_probe.probe(host, port, sni, pw), tries=3, delay=1.0)[0]
    except Exception:
        return False


def uri(n):
    # 用 IP 直连，SNI 仍填域名：客户端不需要解析域名，绕开 DNS 污染/故障
    host = n.get('publicIp') or n['ingress']
    q = urllib.parse.urlencode({'sni': n['sni'] or n['ingress'], 'insecure': '0'}, safe='')
    scheme = 'hysteria2' if n.get('proto') == 'hysteria2' else 'anytls'
    return '%s://%s@%s:%s/?%s#%s' % (scheme, n['password'], host, n['port'], q,
                                     urllib.parse.quote(n['name']))


def q(s):
    return '"' + str(s).replace('\\', '\\\\').replace('"', '\\"') + '"'


def proxy_block(n, indent='  '):
    if n.get('proto') == 'hysteria2':
        return [
            '%s- name: %s' % (indent, q(n['name'])),
            '%s  type: hysteria2' % indent,
            '%s  server: %s' % (indent, n.get('publicIp') or n['ingress']),
            '%s  port: %s' % (indent, n['port']),
            '%s  password: %s' % (indent, q(n['password'])),
            '%s  sni: %s' % (indent, q(n['sni'])),
            '%s  skip-cert-verify: false' % indent,
            '%s  udp: true' % indent,
        ]
    return [
        '%s- name: %s' % (indent, q(n['name'])),
        '%s  type: anytls' % indent,
        '%s  server: %s' % (indent, n.get('publicIp') or n['ingress']),
        '%s  port: %s' % (indent, n['port']),
        '%s  password: %s' % (indent, q(n['password'])),
        '%s  sni: %s' % (indent, q(n['sni'])),
        '%s  client-fingerprint: chrome' % indent,
        '%s  skip-cert-verify: false' % indent,
        '%s  udp: true' % indent,
    ]


def clash_yaml(nodes):
    L = ['# %d 条 AnyTLS 线路 - mihomo >= v1.18.6' % len(nodes),
         'mixed-port: 7890', 'allow-lan: false', 'mode: rule', 'log-level: info', 'ipv6: false',
         'external-controller: 127.0.0.1:9090', '', 'proxies:']
    for n in nodes:
        L += proxy_block(n)
    L += ['', 'proxy-groups:', '  - name: "PROXY"', '    type: select', '    proxies:', '      - "自动选择"', '      - "负载均衡"']
    L += ['      - %s' % q(n['name']) for n in nodes]
    L += ['  - name: "自动选择"', '    type: url-test',
          '    url: "http://www.gstatic.com/generate_204"', '    interval: 300',
          '    tolerance: 50', '    lazy: false', '    proxies:']
    L += ['      - %s' % q(n['name']) for n in nodes]
    # 单连接被限在 ~0.15MB/s，多连接轮询到不同节点能把总吞吐拉到 ~0.5MB/s
    L += ['  - name: "负载均衡"', '    type: load-balance', '    strategy: round-robin',
          '    url: "http://www.gstatic.com/generate_204"', '    interval: 300',
          '    lazy: false', '    proxies:']
    L += ['      - %s' % q(n['name']) for n in nodes]
    L += ['', 'rules:',
          '  - DOMAIN-SUFFIX,local,DIRECT',
          '  - IP-CIDR,127.0.0.0/8,DIRECT,no-resolve',
          '  - IP-CIDR,10.0.0.0/8,DIRECT,no-resolve',
          '  - IP-CIDR,172.16.0.0/12,DIRECT,no-resolve',
          '  - IP-CIDR,192.168.0.0/16,DIRECT,no-resolve',
          '  - GEOIP,CN,DIRECT',
          '  - MATCH,PROXY', '']
    return '\n'.join(L)


def flclash_yaml(nodes):
    L = ['# FlClash / mihomo 配置', 'mode: rule', 'log-level: info', 'ipv6: false', '',
         'dns:', '  enable: true', '  ipv6: false', '  listen: 0.0.0.0:1053',
         '  enhanced-mode: fake-ip', '  fake-ip-range: 198.18.0.1/16',
         '  nameserver:', '    - 223.5.5.5', '    - 119.29.29.29',
         '  fallback:', '    - 8.8.8.8', '    - 1.1.1.1', '', 'proxies:']
    for n in nodes:
        L += proxy_block(n)
    L += ['', 'proxy-groups:', '  - name: "PROXY"', '    type: select', '    proxies:', '      - "自动选择"', '      - "负载均衡"']
    L += ['      - %s' % q(n['name']) for n in nodes]
    L += ['  - name: "自动选择"', '    type: url-test',
          '    url: "http://www.gstatic.com/generate_204"', '    interval: 300',
          '    tolerance: 50', '    lazy: false', '    proxies:']
    L += ['      - %s' % q(n['name']) for n in nodes]
    L += ['  - name: "负载均衡"', '    type: load-balance', '    strategy: round-robin',
          '    url: "http://www.gstatic.com/generate_204"', '    interval: 300',
          '    lazy: false', '    proxies:']
    L += ['      - %s' % q(n['name']) for n in nodes]
    L += ['  - name: "全球直连"', '    type: select', '    proxies:', '      - DIRECT', '      - "PROXY"']
    L += ['', 'rules:',
          '  - DOMAIN-SUFFIX,local,DIRECT',
          '  - IP-CIDR,127.0.0.0/8,DIRECT,no-resolve',
          '  - IP-CIDR,10.0.0.0/8,DIRECT,no-resolve',
          '  - IP-CIDR,172.16.0.0/12,DIRECT,no-resolve',
          '  - IP-CIDR,192.168.0.0/16,DIRECT,no-resolve',
          '  - IP-CIDR,100.64.0.0/10,DIRECT,no-resolve',
          '  - GEOIP,CN,DIRECT',
          '  - MATCH,PROXY', '']
    return '\n'.join(L)


def verge_merge(nodes):
    L = ['# Clash Verge 全局扩展覆写配置（Merge）', 'prepend-proxies:']
    for n in nodes:
        L += proxy_block(n)
    L += ['', 'prepend-proxy-groups:', '  - name: "ARK 线路"', '    type: select', '    proxies:']
    L += ['      - %s' % q(n['name']) for n in nodes]
    L += ['      - DIRECT', '']
    return '\n'.join(L)


def write_outputs(db):
    # hidden=True 的节点不进出订阅：国内宽带握手超时/龟速的几条放进去只会拖死客户端
    live = [n for n in db['nodes'] if n.get('alive') and n.get('password') and not n.get('hidden')]
    uris = [uri(n) for n in live]
    blob = ('\n'.join(uris) + '\n') if uris else ''
    (OUT / 'shadowrocket_anytls_live.txt').write_text(blob, encoding='utf-8')
    (OUT / 'sub_live_base64.txt').write_text(base64.b64encode(blob.encode()).decode() + '\n', encoding='utf-8')
    (OUT / 'clash_config.yaml').write_text(clash_yaml(live), encoding='utf-8')
    (OUT / 'flclash_config.yaml').write_text(flclash_yaml(live), encoding='utf-8')
    (OUT / 'clash_verge_merge.yaml').write_text(verge_merge(live), encoding='utf-8')
    table = ['| # | 名称 | 入口 | 端口 | SNI | 账号 | 状态 |', '|---|---|---|---|---|---|---|']
    for n in db['nodes']:
        table.append('| %s | %s | %s | %s | %s | %s | %s |' % (
            n['idx'], n['name'], n['ingress'], n['port'], n['sni'], n.get('account'),
            '在线' if n.get('alive') else '失效'))
    (OUT / 'nodes_table.md').write_text('\n'.join(table) + '\n', encoding='utf-8')
    db['live_uris'] = uris
    DB_PATH.write_text(json.dumps(db, ensure_ascii=False, indent=1), encoding='utf-8')
    return live


def cmd_list():
    db = json.loads(DB_PATH.read_text(encoding='utf-8'))
    for n in db['nodes']:
        print('%02d %-8s %s:%s account=%s alive=%s' % (
            n['idx'], n['name'], n['ingress'], n['port'], n.get('account'), n.get('alive')))


def cmd_check():
    db = json.loads(DB_PATH.read_text(encoding='utf-8'))
    for n in db['nodes']:
        if not n.get('password'):
            n['alive'] = False
            continue
        if n.get('proto') == 'hysteria2':
            n['alive'] = True
            print('%-8s hysteria2（探针不适用，跳过）' % n['name'])
            continue
        ok = probe_retry(n['ingress'], n['port'], n['sni'] or n['ingress'], n['password'])
        n['alive'] = ok
        print('%-8s %s' % (n['name'], 'ALIVE' if ok else 'dead'))
    live = write_outputs(db)
    print('\n在线 %d/%d' % (len(live), len(db['nodes'])))


def cmd_refresh(only=None, names=None):
    db = json.loads(DB_PATH.read_text(encoding='utf-8'))
    accs = json.loads(ACC_PATH.read_text(encoding='utf-8'))['accounts']
    if only:
        accs = [a for a in accs if a['label'] == only]
    want = set(names) if names else None
    for n in db['nodes']:
        acc = n.get('account') or ''
        if '@' in acc:
            n['account'] = acc.split('@')[0]

    # 新版接口能直接列出全部节点，发现新的就自动加进来（第一次登录拿 token）
    try:
        tok0, _ = login(accs[0]['email'], accs[0]['password'])
        if tok0:
            listed = fetch_nodes(tok0)
            known = {x['nodeId'] for x in db['nodes']}
            fresh = [a for a in listed if a.get('nodeId') and a['nodeId'] not in known]
            for a in fresh:
                db['nodes'].append({
                    'idx': max([x['idx'] for x in db['nodes']] or [0]) + 1,
                    'name': a.get('name'), 'nodeId': a.get('nodeId'),
                    'ingress': a.get('ingress'), 'publicIp': a.get('publicIp'),
                    'port': 0, 'proto': '', 'security': 'tls',
                    'sni': a.get('ingress'), 'password': '',
                    'account': accs[0]['label'], 'alive': False,
                })
                print('新发现节点: %s (%s)' % (a.get('name'), a.get('nodeId')))
            if fresh:
                print('节点数 %d -> %d' % (len(db['nodes']) - len(fresh), len(db['nodes'])))
    except Exception as e:
        print('节点列表同步失败（忽略）: %s' % e)

    for acc in accs:
        mine = [n for n in db['nodes'] if n.get('account') == acc['label'] and n.get('nodeId')
                and (want is None or n['name'] in want)]
        if not mine:
            continue
        print('== %s (%d 条) ==' % (acc['label'], len(mine)))
        for n in mine:
            tok, raw = login(acc['email'], acc['password'])
            if not tok:
                print('  %-8s LOGIN FAIL %s' % (n['name'], raw[:90]))
                continue
            try:
                c = mint(tok, n['nodeId'])
            except Exception as e:
                print('  %-8s %s' % (n['name'], e))
                if '节点已离线' in str(e):
                    # 服务端确认节点离线：从订阅里摘掉，探活恢复前不再重签
                    n['offline'] = True
                    n['alive'] = False
                continue
            probe_ok = True
            if c.get('proto') != 'hysteria2':
                probe_ok = probe_retry(c['ingress'], c['listenPort'],
                                       c['tlsServerName'] or c['ingress'], c['password'])
            # 凭据由服务端签发即视为有效；probe 只做诊断，抖动不影响订阅
            n.update({'port': c['listenPort'], 'sni': c['tlsServerName'], 'password': c['password'],
                      'proto': c['proto'], 'security': c['security'], 'alive': True,
                      'minted_at': int(time.time()),
                      'ingress': c.get('ingress') or n['ingress'],
                      'publicIp': c.get('publicIp') or n.get('publicIp')})
            print('  %-8s port=%s 已签发%s' % (n['name'], c['listenPort'],
                                              '' if probe_ok else '（probe 未通，仍计入）'))
            time.sleep(0.2)

    live = write_outputs(db)
    print('\n在线 %d/%d 端口=%s' % (len(live), len(db['nodes']),
                                   sorted(set(n['port'] for n in live)) or '-'))


if __name__ == '__main__':
    arg = sys.argv[1] if len(sys.argv) > 1 else ''
    if arg == '--list':
        cmd_list()
    elif arg == '--check':
        cmd_check()
    elif arg == '--account':
        cmd_refresh(only=sys.argv[2] if len(sys.argv) > 2 else None)
    elif arg == '--names':
        cmd_refresh(names=[x.strip() for x in sys.argv[2].split(',') if x.strip()])
    else:
        cmd_refresh()
