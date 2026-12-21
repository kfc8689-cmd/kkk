#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
xuan_vmm_watchdog.py — XUAN 显存残留自动清理守护（9700 常驻）

背景：XUAN 每渲染一个镜头，Stage A 编码参考图后在 ROCm 侧留下 200-300MiB
"账面残留"不归还。单次无害，但连续渲染 24 小时会不断累积，最终撑爆 32GB。
本守护在【空闲且显存到临界】时优雅重启 h3_server，彻底清零显存。

触发条件（两个条件都必须满足"空闲"：queue_length==0 且无 running job）：
  1) 空闲显存 > VRAM_THRESHOLD_MIB（默认 3072MiB，正常基线约 1.4GiB）
  2) 或 自上次清理以来完成的任务数 >= TASK_THRESHOLD（默认 15），双保险

动作：SIGTERM 优雅停 → 等退出（最多 GRACE 秒，绝不强杀）→ setsid 重启 → 记日志。
并发：flock 防重复实例。
用法：
  python3 xuan_vmm_watchdog.py            # 常驻守护
  python3 xuan_vmm_watchdog.py --dry      # 只检测判断，不真的重启（验证用）
  python3 xuan_vmm_watchdog.py --once     # 检测一次即退出（验证用）
"""
import os, sys, json, time, fcntl, subprocess, urllib.request

STATUS_URL  = "http://127.0.0.1:8191/v1/h3/status"
COMFY_URL   = "http://127.0.0.1:8188/queue"   # 8188 生产 ComfyUI 队列门控
LOG         = "/home/si/xuan_vmm_watchdog.log"
STATE       = "/home/si/xuan_vmm_watchdog.state"          # 存上次清理时的 completed 基线
LOCK        = "/tmp/xuan_vmm_watchdog.lock"
RESTART_LOG = "/home/si/xuan_server_watchdog_restart.log"
START_SH    = "/home/si/start_xuan_server.sh"

VRAM_THRESHOLD_MIB = 3072   # 空闲显存阈值：3GiB（正常 1.4GiB，攒到 3G 说明残留约 1.6G）
TASK_THRESHOLD     = 15     # 或连续完成 15 个任务也清理一次（防残留缓慢爬升没到阈值）
CHECK_INTERVAL     = 30     # 检查周期（秒）
GRACE              = 40     # 等旧进程优雅退出（秒）
SERVER_MATCH       = "h3_server --host 127.0.0.1 --port 8799"

DRY   = "--dry"   in sys.argv
ONCE  = "--once"  in sys.argv


def log(msg):
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {'[DRY] ' if DRY else ''}{msg}"
    print(line, flush=True)
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def get_status():
    with urllib.request.urlopen(STATUS_URL, timeout=10) as r:
        return json.loads(r.read())


def server_pids():
    try:
        out = subprocess.check_output(["pgrep", "-f", SERVER_MATCH], text=True)
        return [int(x) for x in out.split() if x.strip()]
    except subprocess.CalledProcessError:
        return []


def read_baseline():
    try:
        return int(open(STATE).read().strip())
    except Exception:
        return 0


def write_baseline(v):
    try:
        with open(STATE, "w") as f:
            f.write(str(int(v)))
    except Exception as e:
        log(f"写状态文件失败：{e}")


def restart_server():
    pids = server_pids()
    if not pids:
        log("未找到 h3_server 进程，跳过重启")
        return
    for pid in pids:
        log(f"优雅停止 h3_server PID={pid} (SIGTERM)")
        subprocess.run(["kill", "-TERM", str(pid)])
    # 等所有旧进程退出（绝不 SIGKILL，遵守用户铁律）
    for i in range(GRACE):
        time.sleep(1)
        if not server_pids():
            log(f"旧进程已退出（{i+1}s）")
            break
    else:
        log(f"等待 {GRACE}s 后旧进程仍在，放弃重启（不强杀）")
        return
    log("启动新服务")
    with open(RESTART_LOG, "a") as lf:
        subprocess.Popen(
            ["setsid", "bash", START_SH],
            stdout=lf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
            start_new_session=True,
        )
    # 等服务就绪
    for i in range(90):
        time.sleep(2)
        try:
            s = get_status()
            if s.get("status") == "ok":
                log(f"新服务已就绪（{2*(i+1)}s）")
                return
        except Exception:
            pass
    log("警告：新服务未在等待期内就绪，请人工检查")


def comfy_busy():
    """8188 生产 ComfyUI 是否正在跑/排队；读不到时按保守策略视为忙，避免误重启。"""
    try:
        with urllib.request.urlopen(COMFY_URL, timeout=5) as r:
            d = json.loads(r.read())
        return bool(d.get("queue_running") or d.get("queue_pending")), "ok"
    except Exception as e:
        return True, f"查询失败({e})"


def check_once(baseline):
    """返回 (是否触发清理, 原因, 新的baseline, 状态摘要)"""
    s = get_status()
    vram = s.get("gpu", {}).get("vram_used_bytes", 0)
    q = s.get("queue_length", 0)
    running = s.get("running_job_id")
    completed = s.get("completed_jobs", 0)
    busy8188, comfy_state = comfy_busy()
    idle = (q == 0 and not running)
    vram_mib = vram // (1024 * 1024)
    summary = (f"vram={vram_mib}MiB queue={q} running={running} completed={completed} "
               f"idle={idle} comfy8188={'BUSY' if busy8188 else 'idle'}({comfy_state})")

    # 8188 正在渲染时整机显存会飙到 28G+，此时重启 XUAN 会干扰生产，必须跳过
    if busy8188:
        return False, None, baseline, summary
    if not idle:
        return False, None, baseline, summary
    if vram_mib > VRAM_THRESHOLD_MIB:
        return True, f"空闲显存 {vram_mib}MiB > {VRAM_THRESHOLD_MIB}MiB", baseline, summary
    if (completed - baseline) >= TASK_THRESHOLD:
        return True, f"自上次清理完成 {completed-baseline} 个任务 >= {TASK_THRESHOLD}", baseline, summary
    return False, None, baseline, summary


def main():
    with open(LOCK, "w") as lk:
        try:
            fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log("另一个 watchdog 实例在运行，退出")
            return
        baseline = read_baseline()
        log(f"启动：显存阈值={VRAM_THRESHOLD_MIB}MiB 任务阈值={TASK_THRESHOLD} 周期={CHECK_INTERVAL}s dry={DRY}")
        while True:
            try:
                fire, reason, baseline, summary = check_once(baseline)
                if fire:
                    log(f"触发清理：{reason} | {summary}")
                    if DRY:
                        log("DRY 模式，跳过实际重启")
                    else:
                        restart_server()
                        baseline = 0
                        write_baseline(0)
                else:
                    log(f"正常：{summary}")
            except Exception as e:
                log(f"检查异常：{e}")
            if ONCE:
                break
            time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    main()
