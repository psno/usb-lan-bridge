#!/usr/bin/env python3
"""把命令发到 Arch 控制桥，等待 U 盘端 agent 执行并返回结果。

用法：python3 hermes_ctl.py "Get-Printer"
"""
import http.client
import json
import sys

TOKEN = "CHANGE_ME_INTERNAL_TOKEN"
cmd = " ".join(sys.argv[1:])
if not cmd:
    print("usage: hermes_ctl.py <powershell command>")
    sys.exit(1)

conn = http.client.HTTPConnection("127.0.0.1", 18080, timeout=180)
body = json.dumps({"command": cmd, "timeout": 120}, ensure_ascii=False).encode("utf-8")
conn.request("POST", "/exec", body=body, headers={
    "X-Hermes-Token": TOKEN, "Content-Type": "application/json; charset=utf-8"})
resp = conn.getresponse()
print(resp.read().decode("utf-8", errors="replace"))
conn.close()
