#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tela_server.py — tela-rocm 独立引擎的 HTTP 适配层（9700 上常驻，端口 8192）。

与 xuan_file_server.py(8191) 并列，协议对齐 4600 的 lib/core/tela.js：
  POST /upload                 收参考图 multipart，存到 INPUT_DIR，返回 {name}
  POST /v1/tela/submit         提交渲染任务（JSON），入单并发队列，返回 {job_id}
  GET  /v1/tela/jobs/<job_id>  查询任务状态：queued/waiting/running/done/error/cancelled
  GET  /v1/tela/status         健康检查 + 队列长度
  POST /v1/tela/interrupt      取消当前任务 + 清空排队
  GET  /view?file=<abs>        返回文件（成片 mp4），供 4600 下载
  GET  /health                 健康检查

渲染命令与 2026-12-24 实测通过的 EP27-07 参数一致：
  tela render --checkpoint <int8剪枝> --text-encoder <int8_convrot>
    --prompt @file --ref r1..rN --lora <name>:<strength>:fold
    --sampler euler --steps 8 --cfg 1.0 --shift 12/3
    --width W --height H --frames N --seed S
    --spark on --audio none --quant vae-video-dec=int8 -o out.mp4

运行环境：LD_LIBRARY_PATH 需含 /home/si/ffpack 与 ROCm 10.2 库；
GPU 忙门控：启动前若 ComfyUI(8188) 队列非空或 XUAN(8799) 在跑，任务停在 waiting，
等空闲再跑，避免 32G 卡被两套引擎同时抢占。

启动：setsid python3 -u /home/si/tela_server.py >> /home/si/tela_server.log 2>&1 < /dev/null &
"""
import os, json, time, uuid, queue, signal, threading, subprocess, email, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

PORT = int(os.environ.get("TELA_SERVER_PORT", "8192"))
TELA_DIR = "/home/si/tela-rocm-v0.5.23-rocm-linux-x86_64"
TELA_BIN = os.path.join(TELA_DIR, "bin", "tela")
INPUT_DIR = "/home/si/xuan_bridge/input"
OUTPUT_DIR = "/home/si/tela_output"
ALLOW_DIRS = [INPUT_DIR, OUTPUT_DIR]
COMFY_QUEUE = "http://127.0.0.1:8188/queue"
XUAN_STATUS = "http://127.0.0.1:8799/v1/h3/status"

os.makedirs(INPUT_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)


def log(*a):
    print(time.strftime("[%H:%M:%S]"), "[tela-srv]", *a, flush=True)


def tela_env():
    env = os.environ.copy()
    ld = "/home/si/ffpack:/home/si/rocm-10.2/opt/rocm/core-10.2/lib"
    env["LD_LIBRARY_PATH"] = ld + ((":" + env["LD_LIBRARY_PATH"]) if env.get("LD_LIBRARY_PATH") else "")
    env["COMFYUI_MODELS"] = "/home/si/comfy-wow/models"
    env["TELA_FFMPEG"] = "/home/si/ffpack/ffmpeg"
    env["TELA_FFPROBE"] = "/home/si/ffpack/ffprobe"
    env["TELA_OUTPUT_DIR"] = OUTPUT_DIR
    env["TELA_PREVIEW"] = "off"
    return env


def gpu_busy():
    """返回占用显卡的服务名；空闲返回 None。"""
    try:
        with urllib.request.urlopen(COMFY_QUEUE, timeout=3) as r:
            d = json.loads(r.read())
        if d.get("queue_running") or d.get("queue_pending"):
            return "ComfyUI(8188)"
    except Exception:
        pass
    try:
        with urllib.request.urlopen(XUAN_STATUS, timeout=3) as r:
            d = json.loads(r.read())
        if (d.get("queue_length") or 0) > 0 or d.get("running_job_id"):
            return "XUAN(8799)"
    except Exception:
        pass
    return None


JOBS = {}
JOBS_LOCK = threading.Lock()
JOB_QUEUE = queue.Queue()
CURRENT = {"job_id": None, "proc": None}


def job_view(j):
    v = {
        "job_id": j["job_id"],
        "status": j["status"],
        "error": j.get("error"),
        "output_path": j.get("output_path"),
        "detail": j.get("detail"),
        "elapsed": round(time.time() - j["created"], 1),
    }
    if j.get("started") and j["status"] in ("done", "error", "cancelled"):
        v["render_seconds"] = round(j.get("ended", time.time()) - j["started"], 1)
    return v


def tail_file(path, n=1500):
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - n))
            return f.read().decode("utf-8", "replace")
    except Exception:
        return ""


def run_job(job):
    p = job["payload"]
    jid = job["job_id"]
    out_name = os.path.basename(str(p.get("out_name") or (jid + ".mp4")))
    if not out_name.lower().endswith(".mp4"):
        out_name += ".mp4"
    out_path = os.path.join(OUTPUT_DIR, out_name)
    prompt_file = os.path.join(OUTPUT_DIR, jid + ".prompt.txt")
    logf = os.path.join(OUTPUT_DIR, jid + ".log")
    with open(prompt_file, "w", encoding="utf-8") as f:
        f.write(str(p.get("prompt") or ""))

    cmd = [TELA_BIN, "render",
           "--checkpoint", str(p["checkpoint"]),
           "--text-encoder", str(p["text_encoder"]),
           "--prompt", "@" + prompt_file]
    for r in (p.get("ref_images") or []):
        cmd += ["--ref", str(r)]
    lora = p.get("lora")
    if lora:
        cmd += ["--lora", str(lora)]
    cmd += ["--sampler", str(p.get("sampler") or "euler"),
            "--steps", str(int(p.get("steps") or 8)),
            "--cfg", str(p.get("cfg", 1.0)),
            "--shift", str(p.get("shift") or "12/3"),
            "--width", str(int(p["width"])),
            "--height", str(int(p["height"])),
            "--frames", str(int(p["frames"])),
            "--seed", str(int(p["seed"])),
            "--spark", "on",
            "--audio", "none",
            "--quant", "vae-video-dec=int8",
            "-o", out_path]

    try:
        if os.path.exists(out_path):
            os.remove(out_path)
    except Exception:
        pass
    log("run", jid, " ".join(cmd))
    with open(logf, "wb") as lf:
        try:
            proc = subprocess.Popen(cmd, cwd=TELA_DIR, env=tela_env(),
                                    stdout=lf, stderr=subprocess.STDOUT, start_new_session=True)
        except Exception as e:
            with JOBS_LOCK:
                job["status"] = "error"
                job["error"] = "启动 tela 失败: " + str(e)
                job["ended"] = time.time()
            log("spawn error", jid, e)
            return
        with JOBS_LOCK:
            job["status"] = "running"
            job["started"] = time.time()
            job["pid"] = proc.pid
            CURRENT["job_id"] = jid
            CURRENT["proc"] = proc
        rc = proc.wait()

    with JOBS_LOCK:
        job["ended"] = time.time()
        CURRENT["job_id"] = None
        CURRENT["proc"] = None
        if job.get("cancel"):
            job["status"] = "cancelled"
            job["error"] = job.get("error") or "任务已取消"
        elif rc == 0 and os.path.isfile(out_path) and os.path.getsize(out_path) > 1024:
            job["status"] = "done"
            job["output_path"] = out_path
            job["error"] = None
        else:
            job["status"] = "error"
            job["error"] = "tela 退出码 %s：%s" % (rc, tail_file(logf, 1200).strip()[-900:])
    log("finish", jid, job["status"], job.get("error") or "", "%.1fs" % (job["ended"] - job["created"]))


def worker():
    while True:
        jid = JOB_QUEUE.get()
        with JOBS_LOCK:
            job = JOBS.get(jid)
        if not job:
            continue
        if job.get("cancel"):
            with JOBS_LOCK:
                job["status"] = "cancelled"
                job["error"] = job.get("error") or "任务已取消"
            continue
        # 等显卡空闲（同一张 32G 卡上 ComfyUI / XUAN 在跑时先让路）
        while True:
            if job.get("cancel"):
                break
            busy = gpu_busy()
            if not busy:
                break
            with JOBS_LOCK:
                job["status"] = "waiting"
                job["detail"] = "等待显卡空闲（" + busy + " 正在渲染）"
            time.sleep(3)
        if job.get("cancel"):
            with JOBS_LOCK:
                job["status"] = "cancelled"
                job["error"] = job.get("error") or "任务已取消"
            continue
        run_job(job)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        try:
            self.wfile.write(body)
        except Exception:
            pass

    def do_GET(self):
        u = urlparse(self.path)
        p = u.path
        q = parse_qs(u.query)
        if p == "/health":
            return self._send(200, {"ok": True, "service": "tela-server"})
        if p == "/v1/tela/status":
            with JOBS_LOCK:
                qlen = JOB_QUEUE.qsize()
                cur = CURRENT["job_id"]
                busy = gpu_busy()
            return self._send(200, {"status": "ok", "queue_length": qlen, "running_job_id": cur,
                                    "gpu_busy_by": busy})
        if p.startswith("/v1/tela/jobs/"):
            jid = p[len("/v1/tela/jobs/"):].strip("/")
            with JOBS_LOCK:
                job = JOBS.get(jid)
                v = job_view(job) if job else None
            if not v:
                return self._send(404, {"error": "job not found"})
            return self._send(200, v)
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
        u = urlparse(self.path)
        p = u.path
        n = int(self.headers.get("Content-Length", 0) or 0)
        body = self.rfile.read(n) if n else b""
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
        if p == "/v1/tela/submit":
            try:
                payload = json.loads(body.decode("utf-8"))
            except Exception as e:
                return self._send(400, {"error": "bad json: " + str(e)})
            for k in ("checkpoint", "text_encoder", "width", "height", "frames", "seed"):
                if payload.get(k) in (None, ""):
                    return self._send(400, {"error": "missing " + k})
            refs = payload.get("ref_images") or []
            for r in refs:
                if not os.path.isfile(str(r)):
                    return self._send(400, {"error": "ref not found: " + str(r)})
            jid = uuid.uuid4().hex
            job = {"job_id": jid, "status": "queued", "payload": payload,
                   "created": time.time(), "cancel": False}
            with JOBS_LOCK:
                # 只保留最近 200 条
                if len(JOBS) > 200:
                    for k in list(JOBS.keys())[:50]:
                        JOBS.pop(k, None)
                JOBS[jid] = job
            JOB_QUEUE.put(jid)
            log("submit", jid, "w=%s h=%s frames=%s steps=%s seed=%s refs=%d lora=%s" % (
                payload.get("width"), payload.get("height"), payload.get("frames"),
                payload.get("steps"), payload.get("seed"), len(refs), payload.get("lora")))
            return self._send(200, {"job_id": jid})
        if p == "/v1/tela/interrupt":
            with JOBS_LOCK:
                for j in JOBS.values():
                    if j["status"] in ("queued", "waiting"):
                        j["cancel"] = True
                jid = CURRENT["job_id"]
                proc = CURRENT["proc"]
                if jid and jid in JOBS:
                    JOBS[jid]["cancel"] = True
            if proc is not None and proc.poll() is None:
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
                except Exception:
                    try:
                        proc.terminate()
                    except Exception:
                        pass
                log("interrupt", jid)
            return self._send(200, {"ok": True})
        return self._send(404, {"error": "not found"})


if __name__ == "__main__":
    threading.Thread(target=worker, daemon=True).start()
    log("listening on", PORT, "input", INPUT_DIR, "output", OUTPUT_DIR)
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    srv.serve_forever()
