# TensorFold 跑 Qwen4-35B-A3B on R9700 — 方案调研与评估

> 整理日期：2026-12-13。来源：`github.com/jayleaton/qwen4-35b-a3b-tensorfold` 的 r9700 目录 README、引擎 `ashhart/TensorFold` 仓库、HF API 实测文件大小。数字均为原文/实测，非推测。

## 一句话结论

**这是目前唯一一个真为 R9700 写、且实测速度超过现用 Radiance 方案的现成配方**，工程质量和测试严谨度高（3 次中位数、逐 token 校验、0 故障）。但换装成本高：重装环境 + 重下模型 + 最快那档依赖一个**无许可证**加速器。建议存档观察，不急于替换。

---

## 1. 三层关系（谁是谁）

| 层 | 项目 | 说明 |
|---|---|---|
| 引擎 | `ashhart/TensorFold` | **Zig 语言**写的推理引擎，Apple/NVIDIA/AMD 通吃，Apache-2.0，150+ 贡献者，2026-12-12 仍在更新。不需要 Python/MLX |
| 配方仓库（本调研对象） | `jayleaton/qwen4-35b-a3b-tensorfold` | 按硬件分目录：r9700 / mac / spark。每个目录锁死引擎 commit + 19 个补丁 + 模型 SHA + 测速凭据。MIT |
| 现用方案 | Radiance 2.5.0 + 6 补丁 | C++ 引擎。**它的思路被新方案借鉴**（见 credits），等于现用方案是这方案的技术前身 |

**借鉴关系原文**：单流"提示词复制 + DFlash2 混合"思路来自 Spizzerp 的 radiance 补丁（就是你用的 6 个）；自适应草稿深度规则来自 davetha 的 IQ4R-V4-DFlash2（就是无审查模型那个）。"Ideas only; no code was copied."

---

## 2. 速度对比（同卡 R9700、stock 300W/0mV/1259MHz、greedy、单流 3 次中位数）

| 场景 | 现用 Radiance+6补丁 | TensorFold rc3o（DFlash2 默认） | 备注 |
|---|---|---|---|
| 写代码 单流 | 340~351 tok/s | **434.0**（433.7-434.8） | +25% |
| 改文件 单流 | 无同口径 | **690.1**（688.3-692.9） | — |
| 聊天 / JSON / 长文 | 散文 159~162 | 219.3 / 273.4 / 272.3 | — |
| 不用加速器(MTP-3) | — | 235.0 code / 487.6 edit | **比你现在的慢** |
| 纯解码(无草稿) | — | 146.3 code | — |
| 4/8/16 并发不同问题 | 707（4并发纯代码） | 355 / 513 / 682 | 口径不同，别直接比 |
| 8K 预处理 prefill | 无同口径 | 13,680 tok/s | — |
| 400K 超长 | 1M 勉强跑 | prefill 7,036 / decode 285.6~289.2，首字 57s(热)/63s(冷) | KV 放 NVMe |

**关键前提**：434 靠的是那个**无许可证的 DFlash2 drafter**。换合法的模型自带 MTP 只剩 235，反而输给现用方案。

**可选超频档**（需换 EXL3-INT8 量化）：`4.36bpw-v3` 降压 -80mV/1340MHz → 459.5 code / 735.9 edit；`EXL3-INT8-4bpw` 同档 → 507.46 / 770.4。作者警告 MCLK 推到 1385MHz 会**静默 SHA-256 损坏**（GPU 无报错但结果已错）。

---

## 3. 19 个 HIP 补丁（不是加模型，全是内核优化）

按 `git am` 顺序打在 TensorFold `c05d9ff3b8`，最终 tree `3e915a0a09b2`（rc3o）。分四组：

- **0001~0004 跑通基础**：EXL3 权重上 HIP、trellis 线性层、WMMA prefill、prefill/decode 合并成一个二进制
- **0005~0010 投机解码**：融合 MoE/GDN/router、16 行验证窗口、DFlash2 分组注意力、**单流"提示词复制+Flash2 混合"（借鉴 radiance）**
- **0011~0013 并发与长上下文**：`kv=nvme` 分页、不同 prompt 批处理、WMMA prefill GEMM
- **0014~0017 精度修复**：batch-invariant head screen、定点 MoE combine、int32 原子加+溢出重放（避免为快算错）
- **0018~0019 rc3m/rc3o**：W4A8 prefill、统一 decode/prefill、`EXL3-INT8` i8a8 WMMA、device-side json-schema argmax

---

## 4. 工程质量（这块比多数仓库严谨）

- **质量对标 BF16**：teacher-forced 8×2048 行 full-vocab，KL 0.01907 / top-1 96.20%
- **逐 token 一致性**：开/不开加速器、1~32 并发输出完全相同（16/16 SHA-256 匹配，0 unequal）
- **0 GPU 故障**、0 寄存器溢出、0 scratch；400K 输出 128/128 与上一版一致；vision 3/3 PNG EOT exact
- 全部记录在 `receipts/r9700x1/bench-receipt.json` 可复核

---

## 5. 模型体积真相（HF API 实测，别被"64GB"误导）

| 文件 | 大小 | 性质 |
|---|---|---|
| model-00001/2/3.safetensors | 8.38 + 8.29 + 4.60 = **21.27 GB** | **核心权重**（EXL3 4.36bpw） |
| model-vision.safetensors | 0.89 GB | 读图 |
| **ngram_embedding.safetensors** | **40.96 GB** | 词表查找表，放内存/磁盘，不是模型脑子 |
| optional/ngram_embedding.q8 | 21.76 GB | 可选，不必下 |
| DFlash2 drafter | 0.79 GB | 加速器 |

实下约 63.9GB（与 README "~64GB" 吻合），**大头是 41GB n-gram 表**。

对比现用无审查 `.rad` = **42.79GB 单文件**（IQ4R-V4 4bit + DFlash2 + vision 全打包，无 n-gram 表）。

- 论"脑子"：同一个 Qwen4-35B-A3B，参数完全一样
- 论核心权重文件：**现用的 42.79G 反而比它的 21.27G 大一倍**（全打包成品 vs 拆分核心）
- 论总下载：它 ~64G > 42.79G，但多的 41G 是辅助表

---

## 6. 换装成本与坑

1. **授权**：434 tok/s 必须用无许可证 drafter（`RadixArk/Qwen4-35B-A3B-Dflash2` @ cb9d9b21，仓库无 license，作者明确警告）；`--no-drafter` 用 Apache-2.0 自带 MTP 则降到 235。
2. **重装环境**：Ubuntu 24.04/26.04 + ROCm/HIP 7.x（实测 7.17）+ Zig 0.17.0 + hipcc，从源码编译（不是 Docker）。要 `usermod -aG render,video`、`ldconfig` 注册 `/opt/rocm/lib`。
3. **重下 64GB**：EXL3 格式，现用 `.rad` 不通用。
4. **硬件细节**：41GB n-gram 表 mmap 到内存（测试机仅 32GB RAM，冷缓存时 prompt 变慢）；400K 的 `kv_dir` 必须 NVMe 不能 tmpfs（7.6GiB）；4 路并发以上 drafting 自动降级为 plain；`--tp>1` 拒绝 drafter；只在 R9700/gfx1201 测过。

---

## 7. 快速上手命令（仓库 README 原文）

```bash
git clone https://github.com/jayleaton/qwen4-35b-a3b-tensorfold.git && cd qwen4-35b-a3b-tensorfold/r9700
./run.sh start                 # 首次自动检查环境、下载 ~64G、编译引擎、后台启动
./run.sh stop                  # 停服务并释放显存
./run.sh start --no-drafter    # 不用无许可 drafter，改用自带 MTP-3（235 tok/s）
./run.sh status / logs -f / check
# OpenAI 兼容服务 http://127.0.0.1:8080/v1，模型名 qwen4-35b-a3b
```

profile：`default`(131K,DFlash2) / `mtp`(131K,MTP-3) / `long`(409600,KV放NVMe) / `x16`(8192ctx,16并发)。

---

## 8. 建议

- **零风险先做**：文档存档（本篇），持续观察仓库更新。
- **想验环境**：`--no-drafter` 装一遍看能否跑通，但这档 235 tok/s 比现用慢。
- **要拿 434**：必须接受无许可 drafter，由使用者自行判断。

维持现用 Radiance 2.5.0+6补丁不动；这套作为"已验证的更强备选"记录，等授权问题解决或有人打包成 Docker 再考虑切换。
