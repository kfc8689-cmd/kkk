#!/usr/bin/env python3
import os, shutil

p = '/home/si/xuan_vmm_watchdog.py'
bak = p + '.bak_before_tela_20261224'
if not os.path.exists(bak):
    shutil.copy2(p, bak)
s = open(p, encoding='utf-8').read()
if 'TELA_STATUS' in s:
    print('already patched')
    raise SystemExit(0)

a = 'COMFY_URL   = "http://127.0.0.1:8188/queue"   # 8188 生产 ComfyUI 队列门控'
b = a + '\nTELA_STATUS = "http://127.0.0.1:8192/v1/tela/status"  # 8192 tela-rocm 队列门控'
assert a in s
s = s.replace(a, b)

a = 'def check_once(baseline, vram_hits=0):'
b = '''def tela_busy():
    """8192 tela-rocm 是否正在跑/排队；读不到时保守视为忙。"""
    try:
        with urllib.request.urlopen(TELA_STATUS, timeout=5) as r:
            d = json.loads(r.read())
        return bool(d.get("running_job_id") or (d.get("queue_length") or 0) > 0), "ok"
    except Exception as e:
        return True, "查询失败(%s)" % e


def check_once(baseline, vram_hits=0):'''
assert a in s
s = s.replace(a, b)

a = "    busy8188, comfy_state = comfy_busy()"
b = a + "\n    busy_tela, tela_state = tela_busy()"
assert a in s
s = s.replace(a, b)

a = """f"idle={idle} comfy8188={'BUSY' if busy8188 else 'idle'}({comfy_state})")"""
b = """f"idle={idle} comfy8188={'BUSY' if busy8188 else 'idle'}({comfy_state}) tela8192={'BUSY' if busy_tela else 'idle'}({tela_state})")"""
assert a in s, 'summary line not found'
s = s.replace(a, b)

a = "    if busy8188:\n        return False, None, baseline, summary"
b = "    if busy8188 or busy_tela:\n        return False, None, baseline, summary"
assert a in s
s = s.replace(a, b)

open(p, 'w', encoding='utf-8').write(s)
print('patched watchdog ok')
