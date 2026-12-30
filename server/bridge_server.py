#!/usr/bin/env python3
"""通用控制桥 v3（Linux / Android Termux / Windows）：多机定向派发 + 日志 + 健康检查。

任务可指定 target（agent 的 client_id 或 IP）；不指定时派给最近活跃且
没有在执行任务的 agent。每个 agent 在 /poll 时上报 client_id、主机名、管理员状态。
"""
import http.server
import json
import os
import threading
import hmac
import time
import uuid

TOKEN = os.environ.get("HERMES_USB_BRIDGE_TOKEN", "CHANGE_ME_INTERNAL_TOKEN")
PORT = int(os.environ.get("HERMES_USB_BRIDGE_PORT", "18080"))
LOGFILE = os.environ.get("HERMES_BRIDGE_LOGFILE", os.path.join(os.path.dirname(os.path.abspath(__file__)), "events.log"))
LOCK = threading.Lock()
JOBS = {}      # id -> {"done": Event, "result": dict, ...}
CLIENTS = {}   # ip -> {"seen": ts, "client_id": str, "host": str, "admin": bool, "busy": bool}
CLIENTS_BY_ID = {}  # client_id -> ip


def log_event(msg):
    try:
        with open(LOGFILE, "a", encoding="utf-8") as f:
            f.write(time.strftime("%H:%M:%S ") + msg + "\n")
    except Exception:
        pass


class Handler(http.server.BaseHTTPRequestHandler):
    def _send(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _auth(self):
        return hmac.compare_digest(self.headers.get("X-Hermes-Token", ""), TOKEN)

    def do_GET(self):
        if not self._auth():
            return self._send(401, {"error": "bad token"})
        ip = self.client_address[0]
        if self.path == "/health":
            with LOCK:
                clients = {k: {"id": v["client_id"], "host": v["host"], "admin": v["admin"],
                               "busy": v["busy"], "age": round(time.time() - v["seen"], 1)}
                           for k, v in CLIENTS.items()}
            return self._send(200, {"ok": True, "host": os.uname().nodename,
                                    "pending": len(JOBS), "clients": clients})
        if self.path == "/debug":
            with LOCK:
                info = {k: {"id": v["client_id"], "host": v["host"], "busy": v["busy"],
                            "age": round(time.time() - v["seen"], 1)} for k, v in CLIENTS.items()}
                pend = [{"id": j["id"], "target": j["target"], "command": j["command"][:80]}
                        for j in JOBS.values()]
            lines = open(LOGFILE).read().splitlines()[-25:] if os.path.exists(LOGFILE) else []
            return self._send(200, {"clients": info, "pending": pend, "last_events": lines})
        if self.path == "/poll":
            cid = self.headers.get("X-Client-Id", ip)
            host = self.headers.get("X-Host", "?")
            admin = self.headers.get("X-Admin", "?") == "True"
            busy = self.headers.get("X-Busy", "0") == "1"
            with LOCK:
                CLIENTS[ip] = {"seen": time.time(), "client_id": cid, "host": host,
                               "admin": admin, "busy": busy}
                if cid:
                    CLIENTS_BY_ID[cid] = ip
                # 找匹配当前 agent 的任务：指定 target 必须匹配 cid 或 ip；未指定则给空闲 agent
                chosen = None
                for job_id, job in JOBS.items():
                    t = job["target"]
                    if t:
                        if t == cid or t == ip or t == host:
                            chosen = job_id
                            break
                    elif not busy:
                        chosen = job_id
                        break
                if chosen is None:
                    return self._send(204, {})
                job = JOBS[chosen]
                job["dispatched_to"] = ip
            log_event("poll %s(%s) -> job %s" % (cid, ip, chosen))
            return self._send(200, {"id": chosen, "command": job["command"],
                                    "timeout": job["timeout"]})
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        if not self._auth():
            return self._send(401, {"error": "bad token"})
        n = int(self.headers.get("Content-Length", "0"))
        if n > 2_000_000:
            return self._send(413, {"error": "too large"})
        try:
            payload = json.loads(self.rfile.read(n).decode("utf-8"))
        except Exception as e:
            return self._send(400, {"error": str(e)})

        if self.path == "/result":
            job_id = payload.get("id")
            with LOCK:
                job = JOBS.get(job_id)
            log_event("result %s from %s" % (job_id, self.client_address[0]))
            if not job:
                # 幂等：agent 可能重试提交同一 job，已完成的直接回 ok
                return self._send(200, {"ok": True, "duplicate": True})
            job["result"] = payload.get("result", {})
            job["done"].set()
            return self._send(200, {"ok": True})

        if self.path == "/exec":
            cmd = payload.get("command", "")
            if not cmd:
                return self._send(400, {"error": "empty command"})
            target = payload.get("target") or ""
            job_id = str(uuid.uuid4())[:8]
            ev = threading.Event()
            with LOCK:
                JOBS[job_id] = {"id": job_id, "command": cmd, "timeout": payload.get("timeout", 120),
                                "target": target, "done": ev, "result": None, "dispatched_to": None}
            log_event("exec %s queued target=%s: %s" % (job_id, target or "any", cmd[:80]))
            ev.wait(payload.get("timeout", 120) + 10)
            with LOCK:
                job = JOBS.pop(job_id, None)
            if not job or job["result"] is None:
                log_event("exec %s TIMEOUT" % job_id)
                return self._send(504, {"error": "no agent response (timeout)", "target": target})
            return self._send(200, job["result"])

        return self._send(404, {"error": "not found"})

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    srv = http.server.ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"usb-lan-bridge v3 listening on 0.0.0.0:{PORT} log={LOGFILE}", flush=True)
    srv.serve_forever()
