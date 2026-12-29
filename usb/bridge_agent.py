# -*- coding: utf-8 -*-
"""Hermes USB Bridge - U盘端执行代理（Win7/Win10 通用，Python 3.8+，仅标准库）。

设计原则：
  1. 所有关键动作写日志到 U 盘 logs/ 目录（UTF-8，ASCII 安全路径），便于事后插回 Win11 诊断。
  2. 任何异常都记录完整 traceback，主循环永不静默退出。
  3. 每次 poll 更新 heartbeat.txt，一眼看出心跳停在哪一秒。
  4. 支持 --selftest：本地自检 + 连通性测试，结果写 logs/selftest.txt。
"""
import http.client
import json
import os
import platform
import subprocess
import sys
import time
import traceback

BASE = os.path.dirname(os.path.abspath(__file__))
LOGDIR = os.path.join(BASE, "logs")
try:
    os.makedirs(LOGDIR, exist_ok=True)
except Exception:
    pass

TOKEN = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else "CHANGE_ME_INTERNAL_TOKEN"
ARCH = sys.argv[2] if len(sys.argv) > 2 and not sys.argv[2].startswith("--") else "CONTROLLER_HOST"
PORT = 18080
LOGFILE = os.path.join(LOGDIR, "agent.log")
HEARTBEAT = os.path.join(LOGDIR, "heartbeat.txt")
SELFTEST = os.path.join(LOGDIR, "selftest.txt")
RUNLOG = os.path.join(LOGDIR, "commands.log")

os.environ["PYTHONIOENCODING"] = "utf-8"


def log(msg, also_console=True):
    line = "[%s] %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg)
    try:
        with open(LOGFILE, "a", encoding="utf-8", errors="replace") as f:
            f.write(line + "\n")
    except Exception:
        pass
    if also_console:
        try:
            print(line.encode("ascii", "replace").decode(), flush=True)
        except Exception:
            pass


def write_heartbeat(status, extra=""):
    txt = "time=%s\nstatus=%s\narch=%s:%s\nbase=%s\n%s\n" % (
        time.strftime("%Y-%m-%d %H:%M:%S"), status, ARCH, PORT, BASE, extra)
    try:
        with open(HEARTBEAT, "w", encoding="utf-8", errors="replace") as f:
            f.write(txt)
    except Exception:
        pass


def write_runlog(job_id, cmd, result):
    line = json.dumps({
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "id": job_id, "command": cmd,
        "rc": result.get("exit_code"),
        "stdout": result.get("stdout", "")[:4000],
        "stderr": result.get("stderr", "")[:4000],
    }, ensure_ascii=False)
    try:
        with open(RUNLOG, "a", encoding="utf-8", errors="replace") as f:
            f.write(line + "\n")
    except Exception:
        pass


def http_req(method, path, body=None, timeout=25, host=None, port=None, extra_headers=None):
    conn = http.client.HTTPConnection(host or ARCH, port or PORT, timeout=timeout)
    headers = {"X-Hermes-Token": TOKEN}
    if extra_headers:
        headers.update(extra_headers)
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    conn.request(method, path, body=data, headers=headers)
    resp = conn.getresponse()
    raw = resp.read().decode("utf-8", errors="replace")
    conn.close()
    return resp.status, raw


CLIENT_ID = os.environ.get("HERMES_CLIENT_ID", "")
HOSTNAME = os.environ.get("COMPUTERNAME", "?")


def poll_headers():
    return {"X-Client-Id": CLIENT_ID or HOSTNAME, "X-Host": HOSTNAME,
            "X-Admin": str(is_admin()), "X-Busy": "1" if globals().get("_BUSY") else "0"}


def is_admin():
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def run_cmd(cmd, timeout):
    """执行命令，记录每个阶段，失败时返回详细错误而不是抛异常。"""
    exe = ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", cmd]
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    t0 = time.time()
    log("RUN start id=%s exe=powershell flags=%s cmd=%s" % (
        globals().get("_CUR_JOB", "?"), flags, repr(cmd[:200])))
    try:
        p = subprocess.Popen(exe, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             creationflags=flags)
        log("RUN spawned pid=%s" % p.pid)
        try:
            out_b, err_b = p.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            log("RUN TIMEOUT pid=%s after %.1fs, killing" % (p.pid, time.time() - t0))
            try:
                subprocess.call(["taskkill", "/T", "/F", "/PID", str(p.pid)],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                creationflags=flags)
            except Exception:
                p.kill()
            return {"exit_code": -1, "stdout": "", "stderr": "TIMEOUT after %ss" % timeout}
        rc = p.returncode
        # 先 utf-8，失败退 gbk/cp936
        try:
            out = out_b.decode("utf-8", errors="strict")
            err = err_b.decode("utf-8", errors="strict")
            enc = "utf-8"
        except UnicodeDecodeError:
            out = out_b.decode("gbk", errors="replace")
            err = err_b.decode("gbk", errors="replace")
            enc = "gbk"
        log("RUN done rc=%s enc=%s out_len=%d err_len=%d elapsed=%.2fs" % (
            rc, enc, len(out), len(err), time.time() - t0))
        return {"exit_code": rc, "stdout": out, "stderr": err}
    except Exception as e:
        log("RUN EXCEPTION: %s" % traceback.format_exc())
        return {"exit_code": -1, "stdout": "", "stderr": repr(e) + "\n" + traceback.format_exc()}


def selftest():
    lines = []
    def add(s):
        lines.append(s)
        log("SELFTEST " + s, also_console=False)
    add("time=" + time.strftime("%Y-%m-%d %H:%M:%S"))
    add("python=" + sys.version.replace("\n", " "))
    add("os=" + platform.platform())
    add("computer=" + os.environ.get("COMPUTERNAME", "?"))
    add("user=" + os.environ.get("USERNAME", "?"))
    add("admin=" + str(is_admin()))
    add("base=" + BASE)
    add("token=" + TOKEN[:8] + "...")
    add("arch=" + ARCH + ":" + str(PORT))
    # 本地 PowerShell
    r = run_cmd("Write-Output ('PS_OK ' + $PSVersionTable.PSVersion.ToString())", 15)
    add("powershell_rc=" + str(r["exit_code"]) + " out=" + repr(r["stdout"][:200]) + " err=" + repr(r["stderr"][:200]))
    # 网络连通
    try:
        st, raw = http_req("GET", "/health", timeout=10)
        add("arch_health=%s %s" % (st, raw[:300]))
    except Exception as e:
        add("arch_health_ERR=" + repr(e))
    try:
        st, raw = http_req("GET", "/poll", timeout=10)
        add("arch_poll=%s %s" % (st, raw[:200]))
    except Exception as e:
        add("arch_poll_ERR=" + repr(e))
    add("logfile=" + LOGFILE)
    txt = "\n".join(lines) + "\n"
    try:
        with open(SELFTEST, "w", encoding="utf-8", errors="replace") as f:
            f.write(txt)
    except Exception:
        pass
    print(txt.encode("ascii", "replace").decode(), flush=True)
    return txt


def main():
    log("=== AGENT START ===")
    log("python=%s os=%s computer=%s user=%s admin=%s" % (
        sys.version.split()[0], platform.platform(),
        os.environ.get("COMPUTERNAME", "?"), os.environ.get("USERNAME", "?"), is_admin()))
    log("argv=%s base=%s arch=%s:%s token=%s..." % (
        sys.argv, BASE, ARCH, PORT, TOKEN[:8]))
    write_heartbeat("STARTED", "python=" + sys.version.split()[0] + " admin=" + str(is_admin()))
    if "--selftest" in sys.argv:
        selftest()
        return
    fail_streak = 0
    while True:
        try:
            st, raw = http_req("GET", "/poll", extra_headers=poll_headers())
            write_heartbeat("POLLING", "last_status=%s" % st)
            if st == 204:
                fail_streak = 0
                time.sleep(1)
                continue
            if st != 200:
                fail_streak += 1
                log("POLL unexpected status=%s body=%s streak=%d" % (st, raw[:200], fail_streak))
                time.sleep(min(3 + fail_streak, 15))
                continue
            fail_streak = 0
            job = json.loads(raw)
            job_id = job["id"]
            cmd = job["command"]
            timeout = int(job.get("timeout", 120))
            globals()["_CUR_JOB"] = job_id
            globals()["_BUSY"] = True
            write_heartbeat("EXECUTING", "job=%s cmd=%s" % (job_id, repr(cmd[:120])))
            log("JOB RECEIVED id=%s timeout=%s cmd=%s" % (job_id, timeout, repr(cmd[:300])))
            result = run_cmd(cmd, timeout)
            write_runlog(job_id, cmd, result)
            log("JOB RESULT id=%s rc=%s out=%s err=%s" % (
                job_id, result.get("exit_code"),
                repr(result.get("stdout", "")[:200]), repr(result.get("stderr", "")[:200])))
            try:
                st2, raw2 = http_req("POST", "/result", {"id": job_id, "result": result}, timeout=30)
                log("POST /result status=%s body=%s" % (st2, raw2[:150]))
            except Exception as e:
                log("POST /result ERR=%s" % repr(e))
            globals()["_BUSY"] = False
            write_heartbeat("POLLING", "last_job=%s rc=%s" % (job_id, result.get("exit_code")))
        except Exception as e:
            fail_streak += 1
            log("MAIN LOOP EXCEPTION streak=%d: %s" % (fail_streak, traceback.format_exc()))
            write_heartbeat("ERROR", "streak=%d err=%s" % (fail_streak, repr(e)[:200]))
            time.sleep(min(3 + fail_streak, 15))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log("FATAL: " + traceback.format_exc())
        write_heartbeat("FATAL", traceback.format_exc()[-300:])
        raise
