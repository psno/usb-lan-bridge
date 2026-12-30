#!/usr/bin/env python3
"""向控制桥（Arch / 手机中继 / 任意 Linux 或 Windows 主机）下发命令并取回结果。

环境变量：
  HERMES_BRIDGE_TOKEN  客户端鉴权令牌（不内置密钥）
  HERMES_BRIDGE_HOST   控制桥地址，默认 127.0.0.1
  HERMES_BRIDGE_PORT   默认 18080

用法：
  python3 hermes_ctl.py --host 100.x.y.z --token <token> "Get-Printer"
  python3 hermes_ctl.py --host 100.x.y.z --token <token> --target PC-XXX "hostname"
  python3 hermes_ctl.py --host 100.x.y.z --token <token> --health
"""
import argparse
import http.client
import json
import os
import sys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('command', nargs='?', default='')
    ap.add_argument('--host', default=os.environ.get('HERMES_BRIDGE_HOST', '127.0.0.1'))
    ap.add_argument('--port', type=int, default=int(os.environ.get('HERMES_BRIDGE_PORT', '18080')))
    ap.add_argument('--token', default=os.environ.get('HERMES_BRIDGE_TOKEN', ''))
    ap.add_argument('--target', default='', help='client_id / hostname / IP；不填则派给任一空闲 agent')
    ap.add_argument('--timeout', type=int, default=120)
    ap.add_argument('--health', action='store_true')
    args = ap.parse_args()

    if not args.token:
        sys.exit('ERROR: set HERMES_BRIDGE_TOKEN or pass --token')
    if not args.health and not args.command:
        sys.exit('usage: hermes_ctl.py [--host H] [--token T] [--target ID] <command> | --health')

    conn = http.client.HTTPConnection(args.host, args.port, timeout=args.timeout + 30)
    headers = {'X-Hermes-Token': args.token, 'Content-Type': 'application/json; charset=utf-8'}
    if args.health:
        conn.request('GET', '/health', headers=headers)
    else:
        body = json.dumps({'command': args.command, 'target': args.target,
                           'timeout': args.timeout}, ensure_ascii=False).encode('utf-8')
        conn.request('POST', '/exec', body=body, headers=headers)
    resp = conn.getresponse()
    print(resp.read().decode('utf-8', errors='replace'))
    conn.close()


if __name__ == '__main__':
    main()
