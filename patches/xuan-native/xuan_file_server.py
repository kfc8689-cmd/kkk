#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
xuan_file_server.py — XUAN 原生后端的极简文件端点（9700 上常驻，端口 8191）。

只做三件事（不含任何 ComfyUI 协议伪装）：
  POST /upload           收参考图 multipart，存到 INPUT_DIR，返回 {name}
  GET  /view?file=<abs>  返回文件内容（成片 mp4 / 图片），供 4600 下载
  GET  /health           健康检查

给 4600 的 lib/core/xuan.js 用。XUAN 本身 (/v1/h3/*, 8799) 不收文件、不提供文件下载，
这个端点补上这两个缺口。比旧的 xuan_bridge.py（完整协议伪装）小得多。

启动：setsid python3 -u xuan_file_server.py > /home/si/xuan_file_server.log 2>&1 < /dev/null &
"""
import os, json, email, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

PORT = 8191
INPUT_DIR = "/home/si/xuan_bridge/input"
# XUAN 只监听 127.0.0.1:8799，外部机器（4600 在 Windows）连不上。
# 本网关把 /v1/* 透明转发到它，再补上收图/下载端点，4600 只需连这一个端口。
XUAN_INTERNAL = "http://127.0.0.1:8799"
# 允许下载的目录白名单（成片在 xuan build/renders，参考图在 input）
ALLOW_DIRS = [INPUT_DIR, "/home/si/xuan/build/renders"]

def proxy_xuan(path, method, body, ctype):
    """把 /v1/* 原样转发到 XUAN 8799，返回 (status, bytes, content_type)"""
    req = urllib.request.Request(
        XUAN_INTERNAL + path,
        data=body if body else None,
        method=method,
        headers={"Content-Type": ctype or "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return r.status, r.read(), r.headers.get("Content-Type", "application/json")
    except urllib.error.HTTPError as e:
        return e.code, e.read(), e.headers.get("Content-Type", "application/json")

os.makedirs(INPUT_DIR, exist_ok=True)

def log(*a):
    print("[file-srv]", *a, flush=True)

class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass

    def _send(self, code, body, ctype="application/json"):
        if isinstance(body, (dict, list)): body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        elif isinstance(body, str): body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        try: self.wfile.write(body)
        except Exception: pass

    def do_GET(self):
        u = urlparse(self.path); p = u.path; q = parse_qs(u.query)
        if p.startswith("/v1/"):
            code, data, ct = proxy_xuan(self.path, "GET", None, None)
            return self._send(code, data, ct or "application/json")
        if p == "/health":
            return self._send(200, {"ok": True, "service": "xuan-file-server"})
        if p == "/view":
            f = q.get("file", [""])[0]
            real = os.path.realpath(f)
            if not any(real.startswith(os.path.realpath(d) + os.sep) for d in ALLOW_DIRS):
                return self._send(403, "forbidden", "text/plain")
            if not os.path.isfile(real):
                return self._send(404, "not found", "text/plain")
            ctype = "video/mp4" if real.lower().endswith(".mp4") else "application/octet-stream"
            data = open(real, "rb").read()
            return self._send(200, data, ctype)
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        u = urlparse(self.path); p = u.path
        n = int(self.headers.get("Content-Length", 0) or 0)
        body = self.rfile.read(n) if n else b""
        if p.startswith("/v1/"):
            code, data, ct = proxy_xuan(self.path, "POST", body, self.headers.get("Content-Type", ""))
            return self._send(code, data, ct or "application/json")
        if p == "/upload":
            ctype = self.headers.get("Content-Type", "")
            msg = email.message_from_bytes(
                ("Content-Type: " + ctype + "\r\nMIME-Version: 1.0\r\n\r\n").encode() + body)
            name, data = None, b""
            for part in msg.walk():
                if part.get_filename():
                    name = os.path.basename(part.get_filename())
                    data = part.get_payload(decode=True) or b""
                    break
            if not name:
                return self._send(400, {"error": "no file"})
            outp = os.path.join(INPUT_DIR, name)
            open(outp, "wb").write(data)
            log("upload", name, len(data))
            return self._send(200, {"name": name, "subfolder": "", "type": "input"})
        return self._send(404, {"error": "not found"})

if __name__ == "__main__":
    log("listening on", PORT, "input", INPUT_DIR)
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    srv.serve_forever()
