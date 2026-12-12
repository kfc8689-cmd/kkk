# Lucebox 引擎调研 — 对本项目 Qwen4-35B-A3B 的意义

> 调研日期：2026-12-13　｜　对象：https://github.com/Luce-Org/lucebox
> 结论口径：全部来自官方 README / 文档 / blog / 仓库原文，关键数字附出处。

---

## 0. 一句话结论

**这是三个候选仓库里唯一一个「原生支持你正在用的 Qwen4-35B-A3B、且单卡 R9700 就能跑」的开源引擎**——有官方 model card 和专用 profile，256K 上下文，自带投机解码。工程质量和活跃度也是最高的（3061 star）。

但它要你把模型换成 **GGUF UD-Q4_K_XL 格式（约 34GB，两分片）**，现有的 `.rad`（42.79G）用不了；且它需要 ROCm 7.2 + 编译（或用 Docker）。**值得认真考虑，但要不要换，取决于你愿不愿意重下一套模型 + 折腾环境。**

⚠️ 附带修正：我之前说"它单卡跑不了"是只看了 Flash-Next 那款得出的，对**你的** 35B-A3B 不成立，这里更正。

---

## 1. Lucebox 是什么

| 项 | 值 |
|---|---|
| 定位 | 开源推理引擎，专为 R9700 + Ryzen AI MAX+（可双芯合一）打造 |
| 语言/许可 | C++/HIP + CUDA，Apache-2.0 |
| 热度 | 3061 star / 315 fork，无正式 release，但 main 分支活跃（最新提交 2026-12-12） |
| 支持模型 | Qwen4-35B-A3B、Qwen3.8-27B(+Vision)、Qwen3.8-Flash-Next、DeepSeek V4/V4.1 Flash、LuceLoop 26B、MOSS-Image |
| API | OpenAI Chat Completions + Responses、Anthropic Messages；原生适配 Codex / Claude Code / OpenCode / Open WebUI 等 |
| 核心优化 | 投机解码（DFlash2 / MTP / DSpark）、双芯拆分、paged attention + 连续批处理、prefix cache（最高 92.2% 命中）、PFlash 长提示压缩、KVFlash |

---

## 2. 最关键：它对你这个模型的原生支持（重点）

仓库里有专门的 model card：`share/model_cards/qwen4-35b-a3b.json`，原文要点：

```json
"name": "Qwen4-35B-A3B",
"source": "https://huggingface.co/Qwen/Qwen4-35B-A3B",
"chat_codec": "qwen4",
"default_profile": "qwen4-35b-r9700"
```

**单卡 profile `qwen4-35b-r9700` 原文摘要**（这是直接对你有用的）：

> Qwen4-35B-A3B UD-Q4_K_XL on a single R9700 (gfx1201): full 256K (262,144) Q8_0 KV cache, embedded MTP with HIP graph capture, and zero-syscall mmap engram

翻译成人话：
- **单张 R9700 就能跑**（显存门槛标 30GiB，你 32G 刚好）
- 完整 **256K 上下文**，Q8_0 KV cache
- **自带 embedded MTP**（模型内置 blk.40 drafter）——**不需要额外下载 DFlash2 drafter 文件**，这点比 TensorFold 干净
- 10.73GiB 的 PLE 词表表用内存映射（mmap）放主机 RAM，不占显存

**另一个 profile `qwen4-35b-r9700-strix-concurrency`**：R9700 + Strix Halo 双芯，最多 10 个并发 256K 槽位（你没这块 iGPU，用不上）。

### 官方启动命令（单卡）

```bash
# 下载两分片 GGUF
hf download Lucebox/LuceQwen4-35B-Fast-GGUF \
  --include "UD-Q4_K_XL/*" --local-dir models/luceqwen4-35b-fast

# 单 R9700
./server/build/luce_server \
  models/.../LuceQwen4-35B-Fast-UD-Q4_K_XL-00001-of-00002.gguf \
  --target-device hip:0 --cache-type-k q8_0 --cache-type-v q8_0 \
  --max-ctx auto --port 8080
```

### 你要下的模型文件（GGUF，两分片）

| 量化档 | Shard1(GPU) | Shard2(PLE/内存) | 定位 |
|---|---|---|---|
| **UD-Q4_K_XL** | 23.02 GiB | 10.73 GiB | 官方验证档，32G R9700 + 256K KV |
| IQ4_NL | 19.28 GiB | 10.73 GiB | 紧凑，24G 卡也能跑 |
| Q8_0 | 35.61 GiB | 20.27 GiB | 最高精度，64G+ 统一内存 |

即标准档总下载约 **34GB**，和你现在的 `.rad` 42.79G 不是一个格式，不能混用。

---

## 3. LuceQwen4-35B-Fast：官方的"加速版" your model

这是 Lucebox 在 **你同一个模型** Qwen4-35B-A3B 上做的权重微调版（Apache-2.0，2026-12-11 发布），思路是**砍掉一半啰嗦的思考链**，不是换模型。

官方数据（单 R9700，UD-Q4_K_XL，Q8_0 KV，并发4，默认 high effort，temp=0，130 道题）：

| 指标 | 原版 | Fast 版 | 提升 |
|---|---|---|---|
| 总耗时 | 951.9 s | 362.8 s | **2.62× 快** |
| 输出 token | 72,888 | 35,979 | -50.6% |
| 正确率 | 90.0% (117/130) | 89.2% (116/130) | 差 1 题，算持平 |
| MTP decode（并发4，每流） | 22.53 tok/s | 26.59 tok/s | +18.0% |
| HumanEval | 100% | 97.5% | -1 题 |
| MMLU-Pro | 90% | 92% | +1 |

工具调用 8/8、系统规则 12/12、思考档位 6/6 都保持；未见 prose 上 Top-1 一致率 92.8%。

**对你的意义有限**：你现在是 `REASONING=none`（关思考）直接用，等于已经把"啰嗦思考"这块砍掉了。Fast 版的卖点是"开思考时更快"，你用不上。真要考虑的是它那个**原生引擎本身**（下节）。

---

## 4. 速度口径辨析（别被数字骗了 — 重要）

blog 里 Qwen4-35B 的 decode 只有 **22~26 tok/s**，而你现在实测 **340~351 tok/s**（代码单流）。看着像你快十几倍，其实**完全不是一个口径，不能直接比**：

| | 你的现状 | Lucebox blog 数字 |
|---|---|---|
| 思考 | **关**（REASONING=none） | **开**（default high effort），思考链占大量 token |
| 并发 | 单流 | 并发 4，数字是"每流" |
| 统计 | 纯吐字速度 | 完成整道题的 wall time / 每流平均 |
| 模型 | `.rad` IQ4R + DFlash2 | GGUF UD-Q4_K_XL + embedded MTP |

所以：
- Lucebox 的快，体现在"想得少、总耗时短"——对你这种已经关思考的用法，优势被吃掉大半。
- 它没给"关思考、单流、纯代码"的对口数字，**无法证明它的裸吐字速度超过你现在的 340 tok/s**。
- 真要公平比，得同样关思考、单流、同一段代码测一次——这是以后若真要换时必须补的实测。

---

## 5. qwen4exp / HC_BOUNDARY 到底是什么（修正一个说法）

我先前说"它把你的补丁技术合进主线"——**不够准确，更正**：

- 仓库里 `qwen4exp` 架构指的是 **Qwen3.8-Flash-Next**（48 层 = 36 Gated DeltaNet + 12 full attention，QSA 稀疏注意力，512 专家/10 激活），**不是你的 Qwen4-35B-A3B**。
- 12-12 那个 `GGML_OP_HC_BOUNDARY on RDNA4` 提交改的是 Flash-Next 的 hyper-connection 融合算子，**跟你的模型无关**。
- 你的 Qwen4-35B-A3B 用的是 `chat_codec=qwen4`，走 embedded `blk.40` MTP，是另一条后端路径。

**但技术谱系是相通的**：你的 `.rad` 用 DFlash2 drafter、Flash-Next / Qwen4 用 MTP / DFlash2，都是投机解码；Lucebox 和 Spizzerp（你补丁作者）、davetha（无审查模型作者）在 README 里互相致谢、思路互相借鉴。所以说"同源思路"可以，说"专门给你补丁"就过头了。

---

## 6. 换过去的成本与坑

1. **重下模型**：GGUF UD-Q4_K_XL 两分片约 34GB（现有 .rad 42.79G 不通用）。
2. **环境**：要 Linux + ROCm 7.2+，cmake 编译（或直接用官方 Docker 镜像 `ghcr.io/luce-org/lucebox-hub:rocm`）。不像你现在 Docker 一条命令。
3. **PLE 表放内存**：10.73GiB 用 mmap 映射到主机 RAM（你 64G 内存够）。
4. **上下文 KV**：长上下文下官方建议 `--cache-type-k f16 --cache-type-v f16` 更快更准（但 KV 显存翻倍）。
5. **速度未知**：关思考单流对口数字官方没给，需自己实测。

---

## 7. 三个候选横向对比（更新版）

| | XTX 引擎 (Maggus407) | TensorFold (jayleaton) | **Lucebox** |
|---|---|---|---|
| 原生支持 R9700 | ❌ 只认 XTX RDNA3 | ✅ 专门配方 | ✅ 引擎原生 + model card |
| 支持你的 35B-A3B | ✅ 同模型但格式 UD-IQ4_XS | ✅ 但 EXL3 格式 | ✅ **UD-Q4_K_XL，官方 profile** |
| 现格式能用 | ❌ | ❌ 要下 64G | ❌ 要下 34G GGUF |
| 加速器授权 | MTP 自带 | ⚠️ DFlash2 无许可证 | ✅ embedded MTP 自带，无授权坑 |
| 活跃度 | 16 star | 小仓库 | ✅ 3061 star，日更 |
| 换装难度 | 卡不兼容，放弃 | 编译+64G | 编译/Docker + 34G |

**Lucebox 是三者里最靠谱、最干净的一个**——没有无许可证 drafter 的坑，模型下载量最小，还有官方 Docker 和 API 适配。

---

## 8. 建议

1. **现在就做（零风险）**：本文档存档 + 同步 GitHub（已完成）。
2. **想试（中等折腾）**：用官方 Docker 起一个 Lucebox，下 UD-Q4_K_XL 34G，**关思考、单流、同一段代码**和你现在 340 tok/s 公平对比。注意别停你正在用的 18999 服务——换个端口跑。
3. **要不要切换**：等有了公平实测数字再定。目前看它没有"碾压级"优势，但它是唯一一个长期值得跟的开源方案（活跃、原生、干净）。

---

## 9. 来源

- 仓库：https://github.com/Luce-Org/lucebox
- Model card（你的模型）：https://github.com/Luce-Org/lucebox/blob/main/share/model_cards/qwen4-35b-a3b.json
- 推荐配置：https://github.com/Luce-Org/lucebox/blob/main/server/docs/RECOMMENDED_SETUPS.md
- Fast 版 blog：https://www.lucebox.com/blog/luceqwen4-fast
- 引擎速度页：https://www.lucebox.com/engine
- 模型下载：https://huggingface.co/Lucebox/LuceQwen4-35B-Fast-GGUF
