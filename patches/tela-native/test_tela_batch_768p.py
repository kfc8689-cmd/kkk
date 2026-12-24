#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""批量压测：向 8192 连续提交 2 个 768x1376 任务，采样整机显存峰值与残留，检查 watchdog 日志。"""
import json, time, urllib.request, os, sys

API = "http://127.0.0.1:8192"
PROMPT = open("/home/si/spark_ab/ep27_07_tela_prompt.txt", encoding="utf-8").read()
REFS = ["/home/si/xuan_bridge/input/ep27_07_ref%d.png" % i for i in range(1, 6)]

payload = {
    "prompt": PROMPT,
    "width": 768, "height": 1376, "frames": 243, "steps": 8,
    "seed": 5949286678906459, "sampler": "euler",
    "ref_images": REFS,
    "lora": "pika_h3_flex_ref2va_v1_bf16.safetensors:1.0:fold",
    "checkpoint": "minimax_h3_hybrid_fl2va_ref2va_b25-49-int8.safetensors",
    "text_encoder": "qwen3vl_32b_minimax_h3_int8_convrot.safetensors",
    "cfg": 1.0, "shift": "12/3",
}

def jget(path):
    with urllib.request.urlopen(API + path, timeout=10) as r:
        return json.loads(r.read())

def jpost(path, obj):
    req = urllib.request.Request(API + path, data=json.dumps(obj).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())

def vram_mib():
    # 从 XUAN 状态读整机显存（同一张卡）
    with urllib.request.urlopen("http://127.0.0.1:8799/v1/h3/status", timeout=5) as r:
        d = json.loads(r.read())
    return d.get("gpu", {}).get("vram_used_bytes", 0) // (1024 * 1024)

st = jget("/v1/tela/status")
print("BEFORE", st, "vram_mib=", vram_mib(), flush=True)
if st.get("running_job_id") or st.get("queue_length"):
    print("BUSY, abort", flush=True)
    sys.exit(2)

ids = []
for i in (1, 2):
    p = dict(payload)
    p["out_name"] = "BATCH768P_shot%d.mp4" % i
    r = jpost("/v1/tela/submit", p)
    ids.append(r["job_id"])
    print("SUBMIT shot%d -> %s" % (i, r["job_id"]), flush=True)

peak = 0
t0 = time.time()
last = 0
while time.time() - t0 < 1500:
    time.sleep(3)
    try:
        v = vram_mib()
        peak = max(peak, v)
        if v != last:
            print("VRAM %d MiB (peak %d)" % (v, peak), flush=True)
            last = v
    except Exception as e:
        print("VRAM read err", e, flush=True)
    views = [jget("/v1/tela/jobs/" + j) for j in ids]
    summary = [(x["status"], x.get("error") or "", round(x.get("elapsed", 0), 1)) for x in views]
    if time.time() - t0 > 60 and int(time.time() - t0) % 30 < 3:
        print("STATUS", summary, flush=True)
    if all(x["status"] in ("done", "error", "cancelled") for x in views):
        print("FINAL", summary, flush=True)
        for x in views:
            lf = "/home/si/tela_output/%s.log" % x["job_id"]
            if os.path.isfile(lf):
                tail = open(lf, encoding="utf-8", errors="replace").read()[-800:]
                for line in tail.splitlines():
                    if "peak_vram" in line or "render ·" in line or "Error" in line or "error" in line:
                        print("LOG", line, flush=True)
        break
else:
    print("TIMEOUT", flush=True)

print("PEAK_VRAM_MIB", peak, "RESIDUAL_MIB", vram_mib(), "ELAPSED", round(time.time() - t0, 1), flush=True)
