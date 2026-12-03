# R9700 · Strata 125B 配置方案（最终版 2026-12-04）

> 目标机：chy-9700 / Radeon AI PRO R9700 32G（gfx1201，RDNA4）+ 64G 内存 + Linux  
> 用途：Codex 日常写代码（英文 + 代码为主），128K 上下文  
> 本文所有数字来自 9700 上的**实际日志统计**和运行中配置，不引用跑分峰值当日常速度。  
> GitHub 存档：`kfc8689-cmd/kkk`



---

## 一、结论先看（最重要）

| 项目       | 现状                                                                     |
| -------- | ---------------------------------------------------------------------- |
| 引擎版本     | Strata CLI **0.2.24**，control **0.1.72**，engine **0.1.72**（hip-rx9070） |
| 模型       | Qwen3.8-Flash-Next **IQ3_S**（125B MoE），专家全在内存，**没有放硬盘**                |
| 上下文      | **131072（128K）**，`max_model_len=131072`，与 Codex 128K 对齐                |
| 服务       | `127.0.0.1:8091`，`health HTTP 200`，开机自启已固化                             |
| **日常速度** | **中位约 56 tok/s**（真实长对话场景，1117 次样本）                                     |
| 峰值速度     | 能到 90+，但那是**测试脚本造的规整内容**，不是日常（见第六节）                                    |
| 首字等待     | 约 3 秒，缓存命中 93%+，不再有 8~14 秒的上下文重读                                       |
| 稳定性      | **0 次卡死、0 次 verify 超时、0 次引擎重启**（修复前是 7 次自杀 + 439 次 GPU 暂停）             |
| 一句话      | **机器是健康的，56 是日常，90 是状态好时的上限，不是承诺。**                                    |

---

## 二、服务端配置（当前生效）

### 2.1 版本与实例

```
strata 0.2.24 (build 0.1.72)
engine active : 0.1.72-linux-x86_64-hip-rx9070
运行中 profile: launch-l9700-official-64k
API           : http://127.0.0.1:8091/v1
API key       : sk-strata-***（已脱敏，实际值在 9700 preset 里）
```

### 2.2 preset（`~/.config/strata/launch-presets/l9700-official-64k.json`）

```json
{
  "name": "9700-official-64k",
  "family": "qwen",
  "model": "IQ3_S",
  "context": 131072,
  "draft_vocab": "en",
  "extra": {
    "--spec-min-p": "0.70",
    "HSA_USERPTR_FOR_PAGED_MEM": "0"
  },
  "vision": "gpu",
  "parallel": 1,
  "port": 8091,
  "access": "lan",
  "tune": "skip",
  "resident_experts": false
}
```

⚠️ **preset 名字里的 "64k" 是历史遗留，实际是 128K。** 改名要同步改 `switch-comfy.sh` 和 `launch9700.sh`。

### 2.3 引擎实际启动参数（`args`）

```
--pack .../packs/iq3_s
--native .../IQ3_S/Qwen3.8-Flash-Next-GSQ-RCO-IQ3_S-00001-of-00002.gguf
--ple-gguf .../IQ3_S/Qwen3.8-Flash-Next-GSQ-RCO-IQ3_S-00002-of-00002.gguf
--expert-profile .../control/0.1.66/data/expert-profile.bin
--expert-cache auto          # 专家缓存自动分配，全在内存
--prefill auto
--spec 4                     # 投机解码，一次猜 4 个 token
--mtp .../Strata-data/mtp/rt
--max-context 131072
--kv int8
--kv-resident 32768
--vision
--vram-reserve-mib 700
--pool-workers 9
--prompt-cache-spread        # 检查点从对话末尾往回疏密分布，适配 Codex 回退重写
--spec-min-p 0.70
env: HSA_USERPTR_FOR_PAGED_MEM=0
```

### 2.4 启动后日志确认的关键数字

```
expert cache 12602 slots, 23.92 GiB of VRAM
draft head over 40525 tokens (81.2 MiB)        ← 英文/代码草稿词表，不是 CJK
KV streaming: 32768 of 131072 cells per QSA layer in VRAM, the K/V in 1.55 GiB of pinned RAM
conversation cache sized from the free RAM: 1024 MiB for up to 4 parked conversations
```

草稿词表哈希（与官方 `draft_vocab_en.bin` 一致）：  
`f674c9341b56f3f8c495f67daac6fd7c`

---

## 三、三个关键修复（12-02 定位，缺一不可）

### 3.1 `draft_vocab = en` —— 解决「速度只有 56」

**根因：** Strata 的 `auto_vocab()` 按**本机系统语言**选草稿词表。这台机器 locale 是中文 → 一直用 CJK 词表。但 Codex 负载全是英文和代码，草稿模型根本猜不中 → 接受率掉到 ~30% → 解码直接腰斩。

**修法：** 显式指定 `en`（英文/代码子集，40525 token），并把 `draft_vocab_en.bin` 复制到 `Strata-data/mtp/rt/draft_vocab.bin`。

**效果：** 接受率 30% → 60~~78%，解码低档从 55 抬到 78~~96。  
**依据：** 官方 `docs/bench-results/2026-10-04-community-rtx-5070ti-windows/README.md`（同模型、64G 内存的社区基准）。

### 3.2 `HSA_USERPTR_FOR_PAGED_MEM=0` —— 解决「随机卡死」

**根因：** 内核回收被 GPU 用 KFD userptr 锁定的宿主内存时，会挂起 GPU 队列。这台机器 46.84 GiB 专家内存全锁进 GPU、64G 只剩 4GB 余量，正好踩中。表现为 `verify: timed out at layer N` / `no progress for 101 s`，引擎自杀重启。

**修法：** 环境变量 `HSA_USERPTR_FOR_PAGED_MEM=0`（官方针对 R9700 的修复，见 `docs/AMD_HIP.md`）。

**效果：** 驱动暂停 GPU **439 次 → 3 次**（149~562ms 良性停顿），引擎自杀 **7 次 → 0 次**。

### 3.3 `--spec-min-p 0.70` —— 保持最优档

与官方 5070Ti 基准同档。校准实测 0.7 比 0.5 快约 5%，**不要改回 0.5**（见第五节）。

---

## 四、Codex 侧配置（Windows 本机）

`C:\Users\simon\.codex\config.toml`：

```toml
model_context_window = 131072
model_auto_compact_token_limit = 88000
model_post_turn_compact_threshold_percent = 80
model_auto_compact_token_limit_scope = "total"

[mcp_servers.agent_hud]
enabled_tools = ["get_hud", "hud_snapshot", "hud_refresh", "get_hud_screenshot"]

[mcp_servers.rea]
enabled = false
```

`C:\Users\simon\.codex\models.json`（Strata 条目）：

```json
{
  "slug": "qwen3.8-flash-next-iq3_s",
  "context_window": 131072,
  "max_context_window": 131072,
  "effective_context_window_percent": 95,
  "auto_compact_token_limit": 100000,
  "truncation_policy": { "mode": "tokens", "limit": 100000 }
}
```

**为什么压缩阈值是 88000：** 桌面端有 61 个 MCP 工具，工具定义本身就占 2 万字符。阈值设太低会在 4 万字就爆窗，88000 是实测 7 轮连续灌入零 400 的值。`models.json` 里的 100000 被 `config.toml` 的 88000 覆盖，**以 config.toml 为准**。

⚠️ 改完配置要**重启桌面端 Codex** 才生效，旧线程建议开新线程。

---

## 五、跑过的坑与结论（别重复折腾）

| 尝试                                              | 结果                                                                                            |
| ----------------------------------------------- | --------------------------------------------------------------------------------------------- |
| 官方 `strata engine calibrate` 自动调校（16 分钟，20+ 组合） | 推荐 3 个专家调度参数 +3.2 tok/s，**但 `after_args` 偷偷把 spec-min-p 从 0.70 改回 0.5（净亏 5%）**。没应用。           |
| CPU 线程数从 9 再调                                   | 最多再快 0.5，不值得                                                                                  |
| PCIe 份额、共享专家流                                   | 当前已是最优档                                                                                       |
| 升级 0.1.67 → 0.1.72                              | 已升，没退化也没明显变快；0.1.72 的 Qwen 没有 `--fast-kernels`（那是 Inkling 引擎的），只有 `--deterministic`（慢 2%，不推荐） |
| 增大 `--conversation-cache-mib`                   | 70K token 快照放不下（日志 `skip parking`），但实测复用率 93~94%、TTFT 2.1s，**不是瓶颈**，不值得牺牲压缩空间                 |
| 把专家放硬盘                                          | 用户明确否掉，保留全内存方案                                                                                |

---

## 六、速度真相（必读，别再被跑分骗）

统计全部 4246 条原始日志，按场景拆开：

| 场景                             | 速度                                          |
| ------------------------------ | ------------------------------------------- |
| **你日常用的**：长对话 2 万+ token、正常写回答 | **中位 56.8 tok/s**，1117 次里只有 20 次（1.8%）摸到 90 |
| 测试脚本造的规整内容                     | 90~103 tok/s（草稿模型猜规整内容特别准）                  |
| 191 次「90+」的构成                  | 158 次是短生成 <200 token 的健康检查；剩下是模板喂出来的        |

**决定速度的开关是草稿接受率：**

| 接受率  | 解码速度        |
| ---- | ----------- |
| ≥80% | 90~95 tok/s |
| ~56% | 67 tok/s    |
| ~28% | 57 tok/s    |

接受率高低取决于模型在写什么（写规整代码时草稿猜得准，写发散内容时猜不中），**不是机器故障**。

### 官方同平台案例（只是参考，别直接比）

- **Strata 官方 R9700 Windows/Linux**：跑分 4K 99.8 / 128K 89.9，但每次只写 256 token、关思考、合成代码输入、每次清空重来。
- **Avalon README 收录的 R9700 + 64G 同机对比**：Avalon 86.6 tok/s vs Strata 31.0（UD-IQ4_XS）/ 33.8（IQ3）——但那是 **v0.2.9 旧 Strata**，且标注「用户投稿、官方未验证」，没写测试语言。你现在这套 56 已经是那个 Strata 的近两倍。
- **Avalon**：还在硬盘上（`~/Avalon/` + 90G 模型），服务已禁用。当初弃用是因为中文草稿命中率 0.10~0.19，官方新更新没修这个问题。

---

## 七、日常操作

### 启动 / 停止 / 重启

```bash
# 启动（开机自启脚本，带 flock 防重复）
bash /home/si/bin/launch9700.sh

# 停止（用 preset，注意 profile 名字要对）
~/.local/bin/strata launch --preset "9700-official-64k" --stop --no-tui

# 重启：先 stop，等引擎进程退出，再 launch
~/.local/bin/strata launch --preset "9700-official-64k" --yes --no-tui
```

### 和 ComfyUI 切换（三处 profile 必须一致）

`/home/si/switch-comfy.sh` 里停 Strata 用的是 `--preset "9700-official-64k"`，  
开机自启 `launch9700.sh` 也用同一个 preset，运行实例是 `launch-l9700-official-64k`。  
**这三处对不齐会导致切 ComfyUI 时停不掉 Strata。**

### 重启纪律（同 ComfyUI 铁律）

改配置/重启前先看活跃请求：

```bash
curl -s http://127.0.0.1:8091/metrics | grep -E "num_requests_running|num_requests_waiting"
```

**非 0 就停下来问用户，不能自己重启。**

### 回滚

完整备份在 9700 上：

```
/home/si/backup-strata-20261204-0141/   # 引擎 0.1.67 + control 0.1.66 + preset + 词表 + 脚本（2.5G）
/home/si/backup-vocab-20261202-0252/    # 原 CJK 词表 + 原 preset + 原自启脚本
```

---

## 八、我犯过的错（记录以免重演）

1. **拿测试脚本跑出的峰值 90 当成你的日常速度报给你**——被你当场戳穿。查了 4246 条原始日志才认：你的真实日常是 56。
2. **把官方 Inkling 的 +55%（`--fast-kernels`）当成 Qwen 的收益画饼**——核实后确认 Qwen 引擎里根本没这个开关，已纠正。
3. **一度让运行实例跑在另一个 profile 上**，导致 `switch-comfy.sh` 停不掉 Strata——已统一为 preset 路线。
4. **校准报告没看全就准备 apply**——`after_args` 会偷偷改掉 spec-min-p，直接应用是净亏，已拦下。

---

*文档生成：2026-12-04 · 数据源：9700 运行中配置 + 4246 条引擎原始日志 + 官方 README/基准文档*
