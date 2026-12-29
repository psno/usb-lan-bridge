# -*- coding: utf-8 -*-
"""Win10 公共机 18081 打印服务看门狗（Python 3.8，仅标准库）。
每 30 秒检查 127.0.0.1:18081/health，失联则用 schtasks /Run 拉起 HermesPrintService，
失败再回退 Start-Process。单实例锁，避免重复拉起。
"""
import http.client
import json
import msvcrt
import os
import subprocess
import sys
import time

BASE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(BASE, "watchdog.log")
PY = os.path.join(BASE, "python.exe")
SVC = os.path.join(BASE, "hermes_print_service.py")
LOCK = os.path.join(BASE, "watchdog.lock")

_lock_fh = open(LOCK, "a+")
try:
    msvcrt.locking(_lock_fh.fileno(), msvcrt.LK_NBLCK, 1)
except Exception:
    sys.exit(0)


def w(msg):
    line = "[%s] %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg)
    try:
        with open(LOG, "a", encoding="utf-8", errors="replace") as f:
            f.write(line + "\n")
    except Exception:
        pass


def healthy():
    try:
        conn = http.client.HTTPConnection("127.0.0.1", 18081, timeout=4)
        conn.request("GET", "/health")
        resp = conn.getresponse()
        body = resp.read().decode("utf-8", errors="replace")
        conn.close()
        return resp.status == 200 and bool(json.loads(body).get("ok"))
    except Exception:
        return False


def run_quiet(args):
    try:
        subprocess.Popen(args, cwd=BASE, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as e:
        w("spawn err: %r" % (e,))


w("watchdog started pid=%d" % os.getpid())
while True:
    try:
        if not healthy():
            w("18081 DOWN, restarting via schtasks")
            run_quiet(["schtasks", "/Run", "/TN", "HermesPrintService"])
            time.sleep(6)
            if not healthy():
                w("fallback Start-Process")
                run_quiet([PY, SVC])
                time.sleep(4)
            w("after recovery healthy=%s" % healthy())
        time.sleep(30)
    except Exception as e:
        w("loop err: %r" % (e,))
        time.sleep(10)
