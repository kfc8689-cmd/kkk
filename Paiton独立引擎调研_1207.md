# Paiton 独立引擎调研（Vpoile1 / Eliovp 的 AMD 原生 MiniMax H3 运行器）

> 调研日期：2026-12-07
> **本文所有事实均来自官方 GitHub 仓库原文**（本地已下载 `paiton_official/` 全套），非二手转述：
>
> | 官方文件 | 本地副本 | 用途 |
> |---|---|---|
> | `models/MiniMax-H3/README.md` | `paiton_official/h3_README.md` | 主文档：速度表、HTTP API、CLI、要求、限制 |
> | `models/MiniMax-H3/BENCHMARKS.md` | `paiton_official/h3_BENCHMARKS.md` | 阶段耗时拆分、画质对比、v1.1.0 全部实测 |
> | `models/MiniMax-H3/MODIFICATIONS.md` | `paiton_official/h3_MODIFICATIONS.md` | 第三方组件修改声明 |
> | `models/MiniMax-H3/checkpoints.lock.json` | `paiton_official/h3_checkpoints.lock.json` | **v1.1.0** 权重锁（Comfy-Org 原版 .safetensors） |
> | `models/MiniMax-H3/native/checkpoints.lock.json` | `paiton_official/native_lock.json` | **v1.2** 权重锁（Paiton 自打包 .bin，71.4 GB） |
> | `models/MiniMax-H3/native/launch.sh` | — | 容器启动脚本（镜像 digest、端口、环境变量） |
> | `models/MiniMax-H3/native/Dockerfile` | `paiton_official/native_Dockerfile` | v1.2 镜像构成 |
> | `models/MiniMax-H3/native/paiton_h3v/weights.py` | `paiton_official/v12_weights.py` | 权重下载与 SHA-256 校验逻辑 |
> | `models/MiniMax-H3/native/paiton_h3v/__main__.py` | `paiton_official/v12_main.py` | runner 入口（preset 解析） |
> | `models/MiniMax-H3/native/comfyui/paiton_h3v_client/__init__.py` | `paiton_official/native_client_init.py` | **官方 ComfyUI 节点源码** |
> | `models/MiniMax-H3/release.lock.json` | `paiton_official/h3_release.lock.json` | v1.1.0 发布物锁（含 ref_limits 契约） |
> | `models/MiniMax-H3/artifacts/README.md` | — | 编译产物分发说明 |
>
> 仓库：`github.com/Eliovp-BV/paiton-vllm-plugin` ｜ 权重：`huggingface.co/EliovpAI/MiniMax-H3-FP8-Paiton-RDNA4`
> 本机现状：9700（192.168.1.241）已装 **v1.1.0**（ComfyUI 内跑版），**v1.2 原生 runner 未装、权重未下**
>
> **★ 本文更正此前基于二手信息的三条错误结论**（详见第九节「自我纠错」）：
> 1. ~~"v1.2 的权重就是 Comfy-Org 原版，9700 已有 10/12 个 sha256 全对，只缺 12.5 GB"~~ → **完全错误**。v1.2 用的是它自己打包的 `.bin`（Turbo4 首次下载 50.91 GB），与 Comfy-Org 的 `.safetensors` **是两套不同文件**，9700 上一个都用不上。
> 2. ~~"接不了现有 ComfyUI 工作流/前端按钮"~~ → **错误**。有官方 ComfyUI 节点。
> 3. ~~"官方 README 说 50.9 GB 是含两套 preset 的口径"~~ → **错误**。50.9 GB 就是单 turbo4。

---

## 一、一句话回答

**Paiton 是 Eliovp 做的 AMD 原生推理引擎，MiniMax H3 视频部分用纯 HIP kernel（不用 PyTorch / Triton / ComfyUI），单 R9700 上比 ComfyUI 快 2～4 倍（参考图越多优势越大）。它有官方 ComfyUI 节点，ComfyUI 可以只当遥控器。9700 上已装 v1.1.0（只差 12.5 GB），v1.2 原生 runner 需要镜像 + 50.91 GB 权重，尚未落地。**

---

## 二、身份与来源

### 2.1 项目本体

| 项 | 内容 |
|---|---|
| **正式名字** | **Paiton**（"Paiton" = PAI + ton） |
| **作者** | ElioVP（Eliovp） |
| **仓库** | `github.com/Eliovp-BV/paiton-vllm-plugin` |
| **许可** | 插件 Apache-2.0；**编译器闭源**；模型权重各自保留原许可 |
| **一句话定位**（官方 README 原文） | "Paiton makes local AI models run fast on the AMD Radeon AI PRO R9700." |
| **社区出处** | reddit r/ROCm `1xyboo3`、x.com/Vpoile1/status/2123212995560120730（作者本人发帖） |

### 2.2 它不只做视频

| 类别 | 模型 |
|---|---|
| 文字/代码 | **Qwen4-35B-A3B**（官方 README：≈285 tok/s 生成、≈9000 tok/s 读入、499,712 tokens 上下文，3-bit 权重）、Qwen3.8 Flash Next、MiniCPM5-2B、Kimi-K3.1-Pro |
| 图像 | FLUX.2 klein 4B（文生图约 1 秒）、Qwen-Image-2.1、MiniMax-H3-Image（4~16 MP，带参考图） |
| **视频** | **MiniMax H3**（带立体声）、FastWan FullAttn 5B、Wan2.2 TI2V-5B、LTX-2.5（704p/1080p 带音） |
| 3D | Idol（一图 → 3D Gaussian splat，16 秒） |

> **注意**：Paiton 的文字模型（Qwen4-35B-A3B）12-06/12-07 已在 9700 上跑过（`/home/si/paiton-models/qwen4-35b` 39 GB、`hard_paiton4_launch.log`），那是**另一个产品线**，跟 H3 视频无关。

### 2.3 三种使用方式（官方 README 原文）

1. **HTTP API** — `POST /v1/videos/generations`
2. **CLI** — `generate` / `serve` / `prepare`
3. **ComfyUI 节点** — `paiton_h3v_client`

---

## 三、★ 更正：它**能**接 ComfyUI

### 3.1 v1.2 官方 ComfyUI 节点（读源码确认）

**源码**：`models/MiniMax-H3/native/comfyui/paiton_h3v_client/__init__.py`

官方 README「ComfyUI」节原文：

> Copy `native/comfyui/paiton_h3v_client` into ComfyUI's `custom_nodes` folder and restart ComfyUI. The node **MiniMax H3 Ref2VA (Paiton server)** takes an IMAGE (a batch counts as several references), up to eight more optional images, the prompt, size, length, seed and the server address, and returns a VIDEO for `SaveVideo` or a preview. **All the work runs in the Paiton server, so ComfyUI can run on the CPU or on another machine.** `native/comfyui/workflows/ref2va-server.api.json` is an example with two references.

**节点源码实测的输入定义**（`INPUT_TYPES`）：

| 输入 | 类型 | 默认 | 范围 |
|---|---|---|---|
| `images` | IMAGE（required） | — | **一个 batch 算多张参考图** |
| `prompt` | STRING（multiline） | "" | — |
| `width` | INT | 864 | 256 ~ **1344**，step 32 |
| `height` | INT | 480 | 256 ~ **1344**，step 32 |
| `seconds` | FLOAT | 5.0 | 1.0 ~ **15.0**，step 0.5 |
| `seed` | INT | 0 | 0 ~ 2⁶³−1 |
| `server` | STRING | `http://127.0.0.1:30000` | — |
| `image_2` ~ `image_9` | IMAGE（optional） | — | 共 **最多 9 张** |

**输出**：`RETURN_TYPES = ("VIDEO", "STRING")`，即 `video` + `metrics`（`X-Paiton-Metrics` 头里的 JSON）。

**节点内部逻辑**（源码 `run()`）：
1. `to_png()` 把 ComfyUI 的 IMAGE（float `[B][H][W][C]` 0~1）转成每 batch 一张 PNG
2. 追加 `image_2..image_9` 的 PNG，**超过 9 张直接抛 `ValueError`**
3. 组 multipart：`prompt/width/height/seconds/seed` 字段 + 每个参考图一个 `image` part（文件名 `ref{i}.png`）
4. POST 到 `<server>/v1/videos/generations`，超时默认 **1800 秒**
5. 把返回的 MP4 写到 ComfyUI 临时目录 `paiton_h3v_<timestamp>.mp4`，用 `VideoFromFile` 返回

> **架构关键**：这是**纯客户端节点**——源码 docstring 明写 "No model code runs inside ComfyUI"。ComfyUI 只做图片转码 + HTTP 转发 + 存盘，可以跑在 CPU 甚至另一台机器上。
>
> **对我们的意义**：现有工作流的 `easy MiniMaxH3ReferenceToVideoBridge`（节点 6）可以被这个节点**整块替换**，其它节点（LoadImage / SaveVideo）完全不用动。

### 3.2 v1.1.0 的节点（9700 已装）

`models/MiniMax-H3/comfyui/paiton_h3/__init__.py` 的 `PaitonH3Ref2VA`（**这是 9700 上现有的版本**）：

```python
optional[f"ref_image_{index}"] = ("IMAGE",)        # index 0..8
optional[f"ref_video_{index}"] = ("IMAGE",)        # index 0..2
optional[f"ref_video_audio_{index}"] = ("AUDIO",)  # index 0..2
optional[f"ref_audio_{index}"] = ("AUDIO",)        # index 0..2
required: clip / vae / audio_vae / prompt / width / height / length / ref_image_size
```

它**包装 ComfyUI 原生 `MiniMaxH3ReferenceToVideo`**，但额外支持：

| 能力 | 原生 Easy 节点 | Paiton v1.1.0 | Paiton v1.2 客户端 |
|---|---|---|---|
| 参考图 | ✅ | ✅ 最多 9 张 | ✅ 最多 9 张 |
| **参考视频** | ❌ | ✅ 最多 3 个 | ✅ 1 个（HTTP `video` 字段） |
| **视频的参考音轨** | ❌ | ✅ 最多 3 个 | ✅（视频自带音轨） |
| **纯音频参考** | ❌ | ✅ 最多 3 个 | ❌（v1.2 明确不支持） |

→ **v1.1.0 解掉了「官方 Easy 节点只支持图片」的限制**，且参数与现用工作流几乎同构（`width`/`height`/`length`/`ref_image_0..8`/`prompt`）。

**官方 README 原文**（Start locally 节）：
> Reference inputs use `MiniMaxH3ReferenceToVideo` (the Paiton node `PaitonH3Ref2VA` forwards to it and preflights the token cap): **nine separate image inputs, three videos with optional soundtracks, and three standalone audio inputs.** `ref_image_size` is `match` (default) or `max`; **reference videos ignore it**. Order is images → videos → audio and advances the shared RoPE clock.

### 3.3 v1.1.0 vs v1.2 vs 更老的 ComfyUI 包

| 版本 | 形态 | 采样器 | 其它组件 | 镜像 |
|---|---|---|---|---|
| **v1.1.0** | **跑在 ComfyUI 里** | Paiton 自研 W4A8 采样器（`EliovpAI/MiniMax-H3-W4A8-Paiton-RDNA4`） | 其它组件仍走 ComfyUI/PyTorch | `ghcr.io/eliovp/paiton-vllm-plugin:minimax-h3-rdna4-v1.1.0` (17.8 GB) |
| **v1.2 / v1.2.1** | **独立原生 runner**，HTTP API + CLI + ComfyUI 客户端节点 | 同上 W4A8 | **文本编码器、参考编码、transformer、视频/音频解码器全部换成 Paiton HIP kernel**；容器内**无 PyTorch / Triton / ComfyUI** | `ghcr.io/eliovp/paiton-vllm-plugin:minimax-h3-rdna4-v1.2.1@sha256:27e4c745bcf826b8d5ecc01eb61f53d325440a3785e7157e231881980cab2c5d` |

**官方 README 原文**（v1.2.1 节）：
> v1.2 runs a whole Ref2VA request on the R9700 with Paiton's own HIP kernels: text encoder, reference encoding, the denoiser, the video and audio decoders. Python only prepares the inputs (NumPy, Pillow, tokenizers) and ffmpeg writes the MP4. **There is no PyTorch, Triton or ComfyUI in the container.** It serves an HTTP API, and a small ComfyUI node sends requests to it.

**v1.2.1 的变化**（官方 BENCHMARKS 原文）：
> v1.2.1 (compiler commit `39d1ed7b`) changes only the video VAE encoder and the runner. It computes the operand addresses once per kernel tap, skips the taps that fall before the clip, encodes only the frames the last clip needs, and converts the reference pixels on the GPU. The rest of the request is unchanged.

**实测**：2026-12-02 用四个新服务器（old, new, new, old 顺序）交叉验证，**MP4 全部 bit identical**。参考视频编码 **33.8 s → 22.4 s**。

---

## 四、速度（官方 README + BENCHMARKS 原文）

### 4.1 条件（官方 BENCHMARKS「v1.2 native runner」节）

> 15 November 2026. One Radeon AI PRO R9700 (gfx1201, 32 GB) at its 300 W limit, ROCm 10.0 runtime, compiler commit `2ce8e584`. Weights: the BF16 Ref2VA transformer with the Turbo LoRA merged in, rounded to FP8 e4m3 (round to nearest, one scale per output channel), AdaLN modulation tables computed exactly for the fixed timesteps. Attention uses int8 Q and K with FP8 P and V. Text encoder: Qwen3-VL-32B layers 0 to 49 in FP8, streamed from pinned host memory. Video VAE decoder INT8, video VAE encoder BF16, audio VAE FP32.

**Request 的定义**（官方原文）：
> "Request" is the time from the prepared inputs to the finished MP4: text encoder, reference encoding, the denoising steps, video decode, audio decode and the ffmpeg mux. It leaves out loading the weights (once per process: transformer 4.5 to 8 s, text encoder copy to pinned memory 17 to 21 s) and the input preparation on the CPU (under 2 s for image references).

### 4.2 主表（官方 README 原表）

Turbo4，单 R9700 @ 300W，权重已加载：

| Request | v1.2 | v1.1.0 |
|---|---:|---:|
| 864×480, 124 frames, 1 image reference | **30.4 s** | 50.6 s |
| 864×480, 124 frames, 3 image references | **33.4 s** | 85.3 s |
| 864×480, 124 frames, 9 image references | **44.3 s** | 178.7 s |
| 1344×768, 124 frames, 9 image references at 512 px | **114.1 s** | 258.4 s |
| 864×480, 124 frames, 1 video reference with its soundtrack | 190.0 s (v1.2.0: 201.3 s) | not measured |

> 官方 README 原话：**Turbo8 takes 51.4 s for the first row.**
>
> **124 帧 @ 24 fps = 5.167 秒。**

### 4.3 阶段耗时拆分（官方 BENCHMARKS 原表）

| Case | Packed tokens | Text encoder | Ref encode | Denoise（每步） | Video decode | Audio decode | Mux | **Request** | v1.1.0 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| G1：864×480 / 1 图 | 16,268 | 0.97 s | 0.08 s | 20.36 s（5.09 s） | 7.75 s | 0.18 s | 1.06 s | **30.4 s** | 50.6 s |
| G2：864×480 / 3 图 | 17,888 | 1.09 s | 0.20 s | 23.33 s（5.83 s） | 7.79 s | 0.18 s | 0.74 s | **33.4 s** | 85.3 s |
| G3：864×480 / 9 图 | 22,750 | 1.66 s | 0.55 s | 33.16 s（8.29 s） | 7.84 s | 0.17 s | 0.80 s | **44.3 s** | 178.7 s |
| **G4：1344×768 / 9 图@512** | 44,625 | 1.60 s | 0.60 s | **95.34 s（23.84 s）** | 14.71 s | 0.14 s | 1.64 s | **114.1 s** | 258.4 s |
| G5：864×480 / 1 视频参考 | 60,305 | 3.14 s | **34.85 s** | 156.69 s（39.17 s） | 7.84 s | 0.13 s | 0.98 s | **203.8 s** | not measured |

**读法**：
- **参考图编码几乎免费**（9 张才 0.55~0.60 秒）——旧 ComfyUI 路线一大半时间耗在编码上。
- **采样仍是大头**（G4 占 95/114 = 83%）。
- 打包路径实测（官方原文）：`prepare` 校验 50.9 GB Turbo4 文件用 33.4 s；`generate` 从命令到 MP4 共 46.6 s（其中请求本身 30.28 s）。
- 权重加载：transformer 4.5~8 s，TE 拷进 pinned host memory 17~21 s。

### 4.4 它为什么快（官方 BENCHMARKS 的技术栈）

| 组件 | 官方原文做法 |
|---|---|
| **Transformer 权重** | BF16 Ref2VA transformer **融合 Turbo LoRA** 后舍入到 **FP8 e4m3**（round to nearest，每输出通道一个 scale） |
| **AdaLN 调制表** | 对固定时间步**精确预计算**（`computed exactly for the fixed timesteps`） |
| **Attention** | **int8 Q 和 K + FP8 P 和 V** |
| **文本编码器** | Qwen3-VL-32B 的 0~49 层 FP8，**从 pinned host memory 流式供给** |
| **Video VAE** | 解码器 INT8、编码器 BF16 |
| **Audio VAE** | FP32 |
| **执行** | 步骤以 HIP graphs 运行；AdaLN 时间步条件提前算好 |
| **参考打包** | 沿用 ComfyUI 的 `PackedLayout`（文档序 `[text | refs | audio | video]`，共享 RoPE 时钟） |
| **Attention kernel** | `minimax_h3_projections_gfx1201.so` 改自 comfy-kitchen rev `e9ea99cf`（Apache-2.0） |

**MODIFICATIONS.md 原文列的 kernel 改动**：
> - prepacked K/V fragments for the 56-head, D128 H3 layout;
> - query tiling for the packed Ref2VA sequence;
> - native U8 packing and instruction scheduling for gfx1201;
> - fused residual/SwiGLU/Turbo epilogues around the projection kernels.
>
> Retained: the original attention quantization and online-softmax arithmetic.

**官方为什么不用更精确的 attention**（BENCHMARKS 原文）：
> Exact BF16 attention on all 50 blocks moved the error of the worst step only from 0.167 to 0.151 (relative L2, G1) for 31 % more step time, so v1.2 keeps int8 and FP8 attention. The FP8 weight rounding is the larger error source.

**权重舍入方式**：
> A calibrated rounding (GPTQ) lowered the per-step error but gave no clear gain on these scores, so v1.2 keeps round to nearest.

### 4.5 v1.1.0 全部实测（官方 README 原表）

**864×480, 124 actual frames at 24 fps: 5.1667 video seconds**，batch one, Euler/simple, shifts video/audio 6/3, BasicGuider, native 32 kHz stereo。四步和八步 = 精确 4 次 / 8 次 denoiser 求值。

| Preset | 1 ref | 3 refs | 9 refs |
|---|---|---|---|
| Turbo4 wall / sampling / per-step / peak | 50.6 / 22.0 / 5.50 s / 30.60 GiB | 85.3 / 25.2 / 6.31 s / 30.84 GiB | 178.7 / 45.3 / 11.32 s / 30.60 GiB |
| Turbo8 wall / sampling / per-step / peak | 109.2 / 56.9 / 7.11 s / 30.58 GiB | 119.2 / 58.1 / 7.26 s / 30.66 GiB | 221.5 / 95.7 / 11.96 s / 30.67 GiB |
| Base50 wall / sampling / per-step / peak | 393.7 / 360.0 / 7.20 s / 30.55 GiB | 417.2 / 388.7 / 7.77 s / 30.56 GiB | 595.2 / 565.6 / 11.31 s / 30.57 GiB |

**1344×768, 5 s, nine references at 512 short edge：**

| Preset | Wall | Sampling | Per-step | Peak |
|---|---|---|---|---|
| Turbo4 (warm) | 258.43 s | 118.0 s | 29.5 s | 30.46 GiB |
| Base50 | 1753.15 s (29.2 min) | 1602.6 s (26.7 min) | 32.05 s | 30.39 GiB |

**官方原文**：
> At 768p, **25 steps is 15.9 min** (150.55 s fixed + 801.3 s sampling; misses the 15-min bar by ~0.9 min) and **50 steps is 29.2 min** (meets). At 864×480, 25 steps is **~5.2 min** (meets).

### 4.6 v1.1.0 与 stock 引擎的 matched 对照

官方 README 原文：
> An 864×480 clip of 124 frames with audio takes **54.38 s with Paiton in Turbo4, against 64.15 s with the stock engine**; Turbo8 takes **80.60 s against 95.83 s**.

| Preset | Stock | Paiton | 低延迟 |
|---|---:|---:|---:|
| Turbo4 | 64.15 s | **54.38 s** | **15.24%** |
| Turbo8 | 95.83 s | **80.60 s** | **15.89%** |

**官方 BENCHMARKS 的定性**：
> The stock/Paiton sampling delta is about 20% at 864×480; **the four-vs-eight-step difference is a distillation tradeoff, not a compiler speedup.**

→ **在 ComfyUI 内部用 Paiton 采样器，只有 15~20% 提升**；**真正的 2~4× 来自 v1.2 的原生 runner**（把编码等环节也换掉）。

---

## 五、画质（官方 BENCHMARKS「Quality against the BF16 model」节）

参考片：diffusers 0.40 的 BF16 Ref2VA 流水线（MI355X），Turbo LoRA 已融合，**同 prompt / references / seed / step-0 噪声**。两边自由运行，所以累积数值差异是预期的。

| Case | CLIP-T（BF16 / v1.2） | CLIP-I | DINOv2 | Frame PSNR | Audio log-spec L1（静音基线） |
|---|---|---:|---:|---:|---|
| G1 | 29.52 / **29.77** | 0.980 | 0.985 | 18.0 dB | 0.33（3.21） |
| G2 | 34.68 / 34.35 | 0.977 | 0.968 | 17.5 dB | 0.18（3.21） |
| G3 | 26.31 / 25.70 | **0.842** | **0.770** | 13.4 dB | 0.33（3.34） |
| G4 | 25.80 / 25.71 | 0.905 | 0.875 | 14.8 dB | 0.22（3.44） |
| G5 | 29.87 / 29.86 | 0.985 | 0.984 | 17.4 dB | 0.16（3.32） |

**官方原文的结论**：
> The prompt match (CLIP-T) is the same as BF16 within the spread between cases. G1, G2 and G5 stay close to the BF16 clip. **G3 and G4, with nine references, keep the subjects and the scene but place them differently**: in G3 the woman, the panda and the cafe are all there, in another arrangement.

**15 片均值**（2 seed × 2 preset）：CLIP-I **0.932**，DINOv2 **0.871**。
**teacher forcing 下**（每步从 BF16 latent 起步）：速度余弦 G1 0.986~0.999、G4 0.970~0.998 → **单步本身非常接近 BF16**，误差是自由运行 4 步累积出来的。

**官方 README 的限制原文**：
> The denoiser uses FP8 weights. **With many references the clip can differ from the BF16 model's clip in layout (who stands where), while the prompt match stays the same.**

### 5.1 与 stock 引擎的等值性（官方 README）

> Paiton vs stock: **latent tensors are bitwise identical at 1 reference** (video `[1,24,37,30,54]`, audio `[1,32,2,207]`, max_abs 0.0, 0 mismatches); **decoded frames and PCM are bitwise identical at 1 and 9 references.** The graph is exact at tensor level.

→ **1 图场景几乎是"同一个模型换了执行路径"，画质可直接继承。**

### 5.2 ★ 冷启动确定性的坑（官方 BENCHMARKS 原文，必须知道）

> Cold-start determinism: the first run after a cold container start (08:16) differed from three later runs whose workflow JSON was byte-identical at seed 771; 3/4 runs agree bitwise. Prime suspect is **first-pass MIOpen algorithm selection in the reference VAE encode**. **Discard cold-first clips from public numbers.**

→ **对我们有直接意义**：9700 生产容器就是 MIOpen 开的，冷启第一镜可能与后续不一致。

---

## 六、限制（官方 README「Limits of v1.2」+ BENCHMARKS 原文）

### 6.1 v1.2 硬限制

**官方 README 原文**：
> - A request is limited to about **82,000 packed tokens**, the most that fits under the VRAM cap with the FP8 denoiser. **1344×768 with nine references fits up to about 9.4 s (226 frames). 15 s at 768p does not fit.** A request that does not fit is refused before it allocates memory.
> - **No audio-only references** (v1.1.0 accepts three). The soundtrack of a video reference must already be 32 kHz; other rates are refused.
> - **Turbo4 and Turbo8 only; Base50 stays on v1.1.0.**
> - The same seed gives a different clip than v1.1.0 or the diffusers pipeline, **because the noise comes from a different random generator**.
> - The denoiser uses FP8 weights. With many references the clip can differ from the BF16 model's clip in layout (who stands where), while the prompt match stays the same.

**官方 Requirements 原文**：
> - One Radeon AI PRO R9700 (gfx1201, 32 GB) with a ROCm kernel driver, Docker, and **nothing else on that card**. The runner keeps VRAM under a **27.5 GiB cap**; the measured peak was 26.8 GiB.
> - Host RAM: the text encoder's 50 layers (24.4 GB) are copied into pinned host memory only when 16 GiB of available memory is left after the copy, so **about 41 GB available or more**. With less, the runner streams the layers from the weight files on disk. Both modes give byte-identical output; on our test host the streamed text encoder took 2.8 s per request instead of 0.8 s, with the files in the page cache. **We have not run it on a host with less than 64 GB.**
> - Disk: **51 GB for the Turbo4 weights, 71 GB for both presets**, 2.9 GB for the image, plus room for the outputs.

**最大请求实测**（官方 BENCHMARKS，`--plan-only`）：

| 帧数（秒） | Packed tokens | Denoise buffers | 结果 |
|---:|---:|---:|---|
| 124 (5.2) | 44,625 | 4.9 GiB | runs, 25.8 GiB |
| 192 (8.0) | 65,011 | 6.54 GiB | fits, 25.82 GiB |
| 226 (9.4) | 75,205 | 7.55 GiB | fits, 26.83 GiB |
| 260 (10.8) | 85,397 | 8.57 GiB | **refused** (would need 27.9 GiB) |
| 362 (15.1) | 115,977 | 11.60 GiB | **refused** (would need 30.9 GiB) |

### 6.2 v1.1.0 的限制（官方 README 原文）

- **Token 上限 49,152**（比 v1.2 的 82,000 更严）。官方原文：
  > The cap is 49,152 packed tokens. … 1344×768 with nine references at 512 short edge is **44,625** (37,296 video + 414 audio + 3,360 reference rows + 3,555 text/vision), leaving **4,527** tokens. `match` is 53,065 and is **rejected fail-closed** by `PaitonH3Ref2VA` (node 5) with `H3 packed sequence 53065 exceeds the 49152-token cap`; `max` is 55,952 and also rejected. 15 s at 768p is unsupported; 864×480 supports 15 s without references, with at most four references at 512.
- **显存峰值 30.46~30.84 GiB**（卡只有 31.9 GiB，余量很小），官方门槛写 **31.0 GiB**。
- 官方明说：`Original full-precision quality parity is unproven; publisher calibration claims are not independent H3 quality proof.`
- `The pruned AdaLN fit is approximate, not an exact cache of original 33B modulation weights.`

### 6.3 多卡（官方 README）

> **Two R9700s = two independent workers.** One GPU is the product; two do not make one request faster. Two workers behind a queue measured **1.99×** throughput (138.35 requests/hour) with unchanged per-request latency (p50 51.70 s, p95 52.52 s). Each worker serves one request at a time. Host RAM: 32 GB → one worker; 48 GB → two at 864×480; 64 GB → two at 768p.

### 6.4 许可（官方 README「Licenses」节原文）

> The Paiton runtime bindings are Apache-2.0. The compiled artifact contains a modified comfy-kitchen attention kernel (Apache-2.0; see MODIFICATIONS.md). MiniMax H3 is licensed under the **MiniMax H3 Community License**, which **excludes the European Union, the United Kingdom, the Republic of Korea and the United States** from its territory grant and has commercial-scale conditions. Quantization, Turbo adapters and reference conditioning do not remove those terms. Weights are downloaded from their publishers and are not relicensed or mirrored here. ComfyUI and AIMDO are GPL-3.0 and are installed only in the user-built local image; the published artifact image does not contain them.

---

## 七、接口规格（官方原文）

### 7.1 HTTP API

`POST /v1/videos/generations`，收 `multipart/form-data` 或 JSON，返回 MP4（`video/mp4`，H.264 + 32 kHz 立体声 AAC）。响应头 **`X-Paiton-Metrics`** 里有各阶段耗时与显存峰值的 JSON。

| 字段 | 默认 | 官方说明 |
|---|---|---|
| `prompt` | 必填 | 参考图写作 `<Picture 1>` ~ `<Picture 9>`（视频写 `<Video 1>`） |
| `image` | 1~9 | 每张参考图一个文件字段，**按提词里的顺序**（JSON 用 `images`，base64 数组） |
| `video` | 无 | 一个视频参考，音轨必须 32 kHz（JSON 用 `video`，base64）。**图+视频合计最多 9** |
| `width`, `height` | 864, 480 | 32 的倍数，**最大 1344×768** |
| `seconds` 或 `num_frames` | 5 s（124 帧） | 24 fps；`num_frames` 必须 **17n+5**；864×480 最高 15 s |
| `seed` | 0 | 同 seed + 同输入 = 同片 |
| `preset` | 服务端预设 | 必须与服务启动时的 preset 一致 |

> 官方原文：违规请求或超显存 → **在 GPU 上跑之前**就返回 400 + JSON `error`。`GET /health` 报 `ready` / `busy` / preset。

```bash
curl -o panda.mp4 -F image=@panda.png \
  -F prompt='The red panda from <Picture 1> walks through a sunlit forest. Audio: birds and a stream.' \
  http://127.0.0.1:30000/v1/videos/generations
```

### 7.2 CLI（官方 README 原文）

```bash
# 一次性跑一个请求（不常驻 server）
./models/MiniMax-H3/native/launch.sh prepare
./models/MiniMax-H3/native/launch.sh generate \
  --prompt 'The red panda from <Picture 1> walks through a sunlit forest. Audio: birds and a stream.' \
  --ref panda.png --out panda.mp4

# 常驻（每行一个 JSON 请求，答 DONE <file> 或 ERROR <msg>）
echo '{"prompt": "...", "refs": ["panda.png"], "width": 864, "height": 480, "num_frames": 124, "seed": 1, "out": "a.mp4"}' \
  | ./models/MiniMax-H3/native/launch.sh serve
```

- `generate` 选项：`--preset turbo4|turbo8`（默认 turbo4）、`--width`/`--height`（默认 864×480，768p 用 1344×768）、`--frames`（默认 124）、`--seed`、`--ref`（每个参考图一次，顺序对应 `<Picture 1>`…；`.mp4/.mov/.mkv/.webm` 结尾的当视频参考）。
- ⚠️ 官方提醒：`launch.sh` **挂载当前目录**，所以参考图和输出必须在该目录内。

### 7.3 launch.sh 源码实测（`native/launch.sh`）

```bash
image="${PAITON_IMAGE:-ghcr.io/eliovp/paiton-vllm-plugin:minimax-h3-rdna4-v1.2.1@sha256:27e4c745bcf826b8d5ecc01eb61f53d325440a3785e7157e231881980cab2c5d}"
cache="${PAITON_CACHE:-$HOME/.cache/paiton/minimax-h3-v12}"
devices=(--device /dev/kfd)
[ -n "${PAITON_RENDER:-}" ] && devices+=(--device "$PAITON_RENDER") || devices+=(--device /dev/dri)
# http 模式：-p "${PAITON_BIND:-127.0.0.1}:${PAITON_PORT:-30000}:30000"，PAITON_DETACH=1 加 -d
docker run --rm "${mode[@]}" --name "${PAITON_CONTAINER:-paiton-minimax-h3-v12}" "${devices[@]}" \
  --group-add "$(stat -c '%g' /dev/kfd)" --group-add video --ipc=host \
  --user "$(id -u):$(id -g)" -e HOME=/tmp "${env[@]}" \
  -v "$cache:/cache" -v "$PWD:/work" "$image" "$@"
```

**关键环境变量**：

| 变量 | 默认 | 作用 |
|---|---|---|
| `PAITON_IMAGE` | 官方 v1.2.1 digest | 换镜像 |
| `PAITON_CACHE` | `$HOME/.cache/paiton/minimax-h3-v12` | 权重缓存目录（挂 `/cache`） |
| `PAITON_BIND` | `127.0.0.1` | http 模式监听地址；`0.0.0.0` 可跨机（**无鉴权**） |
| `PAITON_PORT` | `30000` | 端口 |
| `PAITON_DETACH` | 0 | `1` = 后台运行（仅 http 模式） |
| `PAITON_CONTAINER` | `paiton-minimax-h3-v12` | 容器名 |
| `PAITON_RENDER` | 空 | 多卡时指定 `/dev/dri/renderD128` |
| `HF_TOKEN` | 空 | 传 `HF_TOKEN` 环境变量进容器 |

**启动后**：`docker logs -f paiton-minimax-h3-v12`，等 `"READY http://..."`；**首次启动会自动下载权重**。
**停止**：`docker stop paiton-minimax-h3-v12`（`--rm` 所以停了自动删）。

### 7.4 v1.2 Dockerfile 源码实测（`native/Dockerfile`）

```dockerfile
FROM ubuntu:24.04@sha256:1e0a86e57d247923571b75e0aaf48a1449cf8c543d51fb3e07a4a7d7bfa79316
# 装 python3 / pip / ffmpeg，无 CUDA、无 PyTorch
RUN python3 -m pip install --no-cache-dir --no-deps --require-hashes --break-system-packages -r requirements.txt
COPY native/artifacts/lib/ ./lib/                 # 编译好的 Paiton 库（不公开）
COPY native/paiton_h3v/ ./paiton_h3v/              # runner 源码
RUN python3 verify_artifacts.py /app \
    && ! python3 -c 'import torch' 2>/dev/null && ! python3 -c 'import triton' 2>/dev/null
ENV PAITON_CACHE_DIR=/cache
ENTRYPOINT ["python3", "-m", "paiton_h3v"]
CMD ["serve"]
```

**Dockerfile 头注释原文**：
> The image holds the compiled Paiton libraries, the runner binary, the host-side Python front end and ffmpeg. **No PyTorch, no Triton, no ComfyUI, no compiler source.** Weights download from Hugging Face on the first run.
>
> ⚠️ **Maintainer build only: artifacts/ (from stage_artifacts.sh) is never committed, so a plain checkout cannot build this image.**

→ **我们只能用官方发布镜像，不能自己 build**（编译产物不公开）。

### 7.5 权重下载逻辑（`native/paiton_h3v/weights.py` 源码实测）

```python
def prepare(cache, preset):
    lock = json.loads(LOCK.read_text())            # native/checkpoints.lock.json
    presets = {row["preset"] for row in lock["files"] if "preset" in row}
    if preset not in presets:
        raise ValueError(f"unknown preset {preset!r}; choose one of {sorted(presets)}")
    rows = [row for row in lock["files"] if row.get("preset", preset) == preset]
    bundle = cache / lock["repository"].split("/")[-1]
    for row in rows:
        path = bundle / rel
        # 已下载且 .verified/sha256 标记一致且大小对 → 跳过
        # 否则从 HF 下载（支持 Range 断点续传）
        # 大小或 sha256 不符 → 删掉重来
```

**要点**：
- **preset 默认 turbo4**（`__main__.py`：`preset = args[args.index("--preset") + 1] if "--preset" in args[:-1] else "turbo4"`）；
- 共享文件 + 当前 preset 的 transformer 先下，另一个 preset 首次用时再下；
- 缓存目录名 = 仓库名最后一段 = `MiniMax-H3-FP8-Paiton-RDNA4`；
- 逐文件 SHA-256 校验，**校验过的文件记 `.verified/` 标记，后续启动不再重算**。

---

## 八、★ 权重真相（本次调研最关键的发现）

### 8.1 官方有**两套**独立的权重体系

| | v1.1.0（ComfyUI 内跑） | v1.2（原生 runner） |
|---|---|---|
| **lock 文件** | `models/MiniMax-H3/checkpoints.lock.json` | `models/MiniMax-H3/native/checkpoints.lock.json` |
| **仓库** | Comfy-Org/MiniMax-H3、lightx2v/Minimax-h3-Turbo、Kijai、starsfriday | **EliovpAI/MiniMax-H3-FP8-Paiton-RDNA4**（revision `9cb3b0c6f20ef405b3a88c24dcebf1046f13804e`） |
| **文件格式** | `.safetensors`（Comfy-Org 原版） | **`.bin`（Paiton 自己打包）** |
| **文件数** | 12 | **63** |
| **Turbo4 首次下载量** | 34.0 GB（按 `ref2va-turbo4` profile） | **50.91 GB**（60 文件） |
| **两个 preset 合计** | 35.92 GB（官方 README 原文） | **71.40 GB**（`lock.download_bytes`） |

### 8.2 v1.2 的 Turbo4 权重构成（官方 native lock 实测）

| 分类 | 文件数 | 大小 | 内容 |
|---|---:|---:|---|
| **共享部分** | 57 | **30.57 GB** | `te-w8/` 52 个文件 27.15 GB（Qwen3-VL-32B 0~49 层 FP8 + vision + embed）、`dec8.bin` 2.44 GB、`enc.bin` 0.37 GB、`audio.bin` 0.61 GB、`model/tokenizer/tokenizer.json` |
| **turbo4 专属** | 3 | **20.34 GB** | `weights/turbo4/dit.bin` 20.34 GB + `dit.idx` + `vae_latents.bin` |
| **turbo8 专属** | 3 | **20.50 GB** | `weights/turbo8/dit.bin` 20.50 GB + `dit.idx` + `vae_latents.bin` |

### 8.3 ★★ 9700 现状：v1.2 权重一个都没有

我按官方 `native/checkpoints.lock.json` 的 sha256 在 9700 上全盘找过：

```
find /home/si -maxdepth 6 \( -name 'dit.bin' -o -name 'dec8.bin' -o -name 'enc.bin' -o -name 'audio.bin' -o -name 'te-w8' \)
→ 无结果
ls ~/.cache/paiton/  → 不存在
```

**而且这些 `.bin` 与 9700 现有的 `.safetensors` 不是同一份文件**——连 audio VAE 的 sha256 都不同：

| | v1.2 的 `.bin` | 9700 现有的 `.safetensors` |
|---|---|---|
| audio VAE | `audio.bin` 607,830,276 B / sha256 `c924e927…` | `minimax_h3_audio_vae_fp32.safetensors` 605,254,808 B / sha256 `8e505d95…` |
| video VAE 解码 | `dec8.bin` 2.44 GB | `minimax_h3_video_vae_int8_convrot.safetensors` 3.17 GB |
| video VAE 编码 | `enc.bin` 0.37 GB | `minimax_h3_video_vae_fp16.safetensors` 5.21 GB |

**结论**：**v1.2 的 50.91 GB 全部要重新下载，9700 上现有的 10 个 Comfy-Org 权重一个都用不上。**

### 8.4 v1.1.0 的权重（9700 已具备 10/12）

我按官方 `models/MiniMax-H3/checkpoints.lock.json` 逐文件比对 sha256（9700 `/home/si/h3/paiton-h3-data/models/`）：

| 文件 | 大小 | 结果 |
|---|---:|---|
| `diffusion_models/minimax_h3_fl2va_pruned_int8_convrot.safetensors` | 21.0 GB | ✅ MATCH |
| `diffusion_models/minimax_h3_ref2va_pruned_int8_convrot.safetensors` | 21.0 GB | ✅ MATCH |
| `text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors` | 15.7 GB | ✅ MATCH |
| `vae/minimax_h3_video_vae_fp16.safetensors` | 5.2 GB | ✅ MATCH |
| `vae/minimax_h3_video_vae_int8_convrot.safetensors` | 3.2 GB | ✅ MATCH |
| `vae/minimax_h3_audio_vae_fp32.safetensors` | 0.6 GB | ✅ MATCH |
| `loras/minimax_h3_fl2v_turbo_4step_v1.0_768p_comfyui_bf16.safetensors` | 2.0 GB | ✅ MATCH |
| `loras/minimax_h3_fl2v_turbo_8step_v1.0_768p_comfyui_bf16.safetensors` | 2.0 GB | ✅ MATCH |
| `loras/minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors` | 2.0 GB | ✅ MATCH |
| `loras/minimax_h3_ref2v_turbo_8step_v1.0_768p_comfyui_bf16.safetensors` | 2.0 GB | ✅ MATCH |
| `diffusion_models/minimax_h3_ref2va_pruned_w4a8_mixed.safetensors` | 12.5 GB | ❌ MISSING |
| `diffusion_models/minimax_h3_fl2va_pruned_w4a8_mixed.safetensors` | 12.5 GB | ❌ MISSING |

→ **v1.1.0 缺 12.5 GB 的 `ref2va_pruned_w4a8_mixed`**（它真正用的采样器底模），其余 10 个已有且 sha256 全对。
→ **v1.2 缺全部 50.91 GB。**

### 8.5 9700 其它条件

| 项 | 值 | 判断 |
|---|---|---|
| GPU | R9700 32 GB | ✅ |
| 磁盘可用 | 575 GB | ✅（v1.2 需 51 GB） |
| 内存 | 62 GB 总，available **37 GB** | ⚠️ **低于官方 41 GB 推荐线** → TE 走磁盘流式，每请求 +2 s；官方说"未在 <64 GB 机器上测过" |
| Docker | 有（跑着 comfy-wow 等 4 个容器） | ✅ |
| 官方 v1.2.1 镜像 | **没拉过** | ❌ 需拉（约 17.8 GB） |
| `local-v1.4.0-miopen` | 我们的 ComfyUI 生产镜像 | ⚠️ v1.2 要**独占 GPU**，两者不能同时满载 |

---

## 九、★ 自我纠错（本次调研修正了自己的三条错误结论）

| # | 之前说的 | 官方原文实际是 | 错因 |
|---|---|---|---|
| 1 | 「Paiton 接不了现有 ComfyUI 工作流/前端按钮」 | **有官方 ComfyUI 节点** `MiniMax H3 Ref2VA (Paiton server)`，源码在 `native/comfyui/paiton_h3v_client/__init__.py` | 只看了第三方转述（reddit / 博客），没读官方仓库 |
| 2 | 「v1.2 权重就是 Comfy-Org 原版，9700 已有 10/12 个 sha256 全对，只缺 12.5 GB」 | **完全错误**。v1.2 用 `EliovpAI/MiniMax-H3-FP8-Paiton-RDNA4` 的**自打包 `.bin`**，63 个文件、Turbo4 首次下载 **50.91 GB**，与 Comfy-Org `.safetensors` 是两套文件（连 audio VAE 的 sha256 都不同） | 我读的是 `models/MiniMax-H3/checkpoints.lock.json`（**v1.1.0 的**），没发现还有 `native/checkpoints.lock.json`（v1.2 的） |
| 3 | 「官方 README 说要 50.9 GB 是含两套 preset 的口径」 | README 那句 `50.9 GB for Turbo4, 20.5 GB more for Turbo8` **确实是单 turbo4 就是 50.9 GB**（= native lock 实测 50.91 GB，60 文件），我说反了 | 拿 v1.1.0 的 34 GB 口径去套 v1.2 |

**方法论教训**：这次两个致命错误都源于**只读了一个同名文件 / 只看了二手转述**。查开源项目必须：
1. **列目录**（`native/` 和 `models/` 是两套并存的东西）
2. **读源码**（`weights.py` 的 `prepare()` 逻辑、`__init__.py` 的节点定义、`launch.sh` 的镜像与变量）
3. **实地核对**（9700 全盘 find + sha256 比对，而不是推算）

---

## 十、三条落地路径（代价递增）

| 路径 | 做法 | 收益 | 代价 / 风险 |
|---|---|---|---|
| **A. 只补 v1.1.0 缺的 12.5 GB** | 下 `minimax_h3_ref2va_pruned_w4a8_mixed.safetensors`（`starsfriday/MiniMax-H3-w4a8` rev `2a5ad5871296af3506fda7c5edd571612253cedb`，sha256 `daf6a8227ac3f37065bcce6bdb9c9a96ff0d4c0ce9cf790c5a7e1d1c94f692e0`），把 v1.1.0 的 `paiton_h3` 节点挂进 comfy-wow | ① 白拿「参考视频/参考音频」能力（原生 Easy 节点没有）② 速度 **+15~20%**（官方 matched：Turbo4 64.15→54.38 s）③ 只需下 12.5 GB | 改动小、可回滚；收益有限，且 v1.1.0 显存峰值 30.46~30.84 GiB **余量很小**；768p 9 图会超 49,152 token 被拒 |
| **B. 拉官方 v1.2.1 原生 runner** | 拉镜像 `minimax-h3-rdna4-v1.2.1@sha256:27e4c745…`（~17.8 GB）+ 下 **50.91 GB** 权重 + `launch.sh http` 起 server（127.0.0.1:30000） | **真 2~4× 提速**（1图 1.7×、3图 2.6×、9图 4.0×、768p 9图 2.3×）；参考编码几乎免费；显存峰值比 v1.1.0 **更低**（24.7 vs 30.6 GiB）；768p 最长 **9.4 秒** | ① 要**独占 GPU**（comfy-wow 得让位）② 50.91 GB 下载（9700 直连 HF 慢，可能要走本机代理再传）③ 前端要改：用官方 client 节点替换 `easy MiniMaxH3ReferenceToVideoBridge` ④ **768p 最长 9.4 秒**（我们生产有 10~14 秒镜头，会被拒）⑤ 9 参考图时布局会变（我们用 3~5 图，影响待验）⑥ 画质要重验 |
| **C. 先小样验证再决定** | 独立起 v1.2 server 容器，不碰 comfy-wow，同镜同 seed 出片对比 | 拿到真实数据再决策 | 占用 GPU 一段时间 + 50.91 GB 下载 |

**建议**：先做 **A 的 12.5 GB 补齐**（成本低、收益确定、白拿参考视频能力），再走 **C** 验证 B。

理由：
- A 的 15~20% 收益虽小，但**白拿的参考视频/音频能力是我们现在完全没有的**，且只下 12.5 GB；
- B 的真正价值在**多参考图 + 768P**——我们生产批次正好是 4~5 张参考图 + 768P 10~14 秒，正是 B 最能打、也最可能撞上「9.4 秒上限」的地方，**必须实测**；
- B 的落地成本（50.91 GB + 改前端 + 独占 GPU）远高于 A，不该在没有实测数据前就动生产。

---

## 十一、对我们的直接价值

### 11.1 生产痛点对照

| 我们的痛点（12-07 实测） | Paiton 能否解决 |
|---|---|
| 768P 10~14 秒镜头 18~31 分钟 | 部分：768p 9 图 114 s（5 秒）；但 **9.4 秒封顶**，14 秒镜头做不了 |
| 4~5 张参考图导致时间暴涨 | ✅ 大幅改善：参考编码从大头降到 0.6 秒 |
| 32B TE 编码慢（9700 上 NVFP4 不支持硬指令） | ✅ 换 FP8 TE + 流式供给后，TE 只花 1.6 秒 |
| 需要「参考视频当音色/动作参考」 | ✅ v1.1.0 节点直接支持 3 个参考视频 + 3 个音轨 |

### 11.2 与我们已有的 4 步 Turbo 档的关系（不是二选一）

我们已有的 **4 步 pi-H3 DWD 档**：768P 8 秒 **175 秒**。Paiton v1.2 的 768p 9 图 5 秒是 **114 秒**。

- 单看单镜，Paiton 更快。
- 但我们的 4 步档**已在前端上线、可直接投产**；Paiton 需要新镜像 + 50.91 GB 权重 + 改前端接入。
- **两者可叠加**：Paiton 是"引擎"，步数是"预设"——Paiton 也有 Turbo4/Turbo8 preset，理论上可用它的 Turbo4 在原生路径上再快一截。

### 11.3 风险清单（真要上，必须先验）

1. **GPU 独占**：原生 runner 与 comfy-wow 不能同时满载 → 生产要么切引擎、要么加第二张卡。
2. **9.4 秒上限**：我们生产有 10~14 秒镜头 → Paiton 路线要拆镜或改时长。
3. **画质要重验**：9 参考图时布局会变（CLIP-I 0.842）；我们 4~5 图需实测确认。
4. **冷启第一镜不可信**：官方说冷启首跑与后续不同（疑似 MIOpen 首启算法选择）——我们生产容器也开 MIOpen。
5. **内存 37 GB < 官方 41 GB 推荐线**：TE 走磁盘流式，每请求 +2 s；官方明确"未在 <64 GB 机器上测过"。
6. **seed 语义变了**：Paiton 同 seed 与现有链路出片不同（不同随机数生成器）→ 换引擎后"复现某个 seed"的习惯要重设。
7. **许可**：MiniMax H3 Community License **排除欧盟/英国/韩国/美国**，商业用途超门槛需 MiniMax 书面授权。
8. **v1.2 镜像不能自建**：`artifacts/` 不公开，只能用官方发布镜像。

---

## 十二、参考

| 类型 | 位置 |
|---|---|
| 官方 README（H3） | `github.com/Eliovp-BV/paiton-vllm-plugin/tree/main/models/MiniMax-H3/README.md` |
| 官方基准 | `models/MiniMax-H3/BENCHMARKS.md` |
| 修改声明 | `models/MiniMax-H3/MODIFICATIONS.md` |
| v1.1.0 权重锁 | `models/MiniMax-H3/checkpoints.lock.json` |
| **v1.2 权重锁** | `models/MiniMax-H3/native/checkpoints.lock.json` |
| v1.2 启动脚本 | `models/MiniMax-H3/native/launch.sh` |
| v1.2 Dockerfile | `models/MiniMax-H3/native/Dockerfile` |
| v1.2 权重下载逻辑 | `models/MiniMax-H3/native/paiton_h3v/weights.py` |
| **官方 ComfyUI 节点** | `models/MiniMax-H3/native/comfyui/paiton_h3v_client/__init__.py` |
| v1.2 镜像 | `ghcr.io/eliovp/paiton-vllm-plugin:minimax-h3-rdna4-v1.2.1@sha256:27e4c745bcf826b8d5ecc01eb61f53d325440a3785e7157e231881980cab2c5d` |
| v1.1.0 镜像 | `ghcr.io/eliovp/paiton-vllm-plugin:minimax-h3-rdna4-v1.1.0@sha256:bd8c49a2440139b8b65dce2041ff4877298fd39a5e34128f6d2b594ef450cbed` |
| v1.2 权重 | `huggingface.co/EliovpAI/MiniMax-H3-FP8-Paiton-RDNA4` @ `9cb3b0c6f20ef405b3a88c24dcebf1046f13804e` |
| v1.1.0 权重 | `huggingface.co/EliovpAI/MiniMax-H3-W4A8-Paiton-RDNA4` @ `paiton-rdna4-v1.1.0` |
| w4a8 底模 | `huggingface.co/starsfriday/MiniMax-H3-w4a8` @ `2a5ad5871296af3506fda7c5edd571612253cedb` |
| 本机副本 | `paiton_official/`（工作区）＋ `/home/si/h3/`（9700，v1.1.0 仓库） |

---

## 十三、待办

1. **补下 v1.1.0 缺的 12.5 GB**（`starsfriday/MiniMax-H3-w4a8` 的 `minimax_h3_ref2va_pruned_w4a8_mixed.safetensors`），落到 `/home/si/h3/paiton-h3-data/models/diffusion_models/`。→ 解锁路径 A。
2. **实查 `local-v1.2.0-fa` / `local-v1.3.0-cu045` 的性质**（原生 runner 还是 ComfyUI 打包版）——v1.2 镜像是 `/app` + `paiton_h3v`（见 Dockerfile），`docker run --entrypoint sh <img> -c 'ls /app'` 就能分辨。
3. **拉官方 v1.2.1 镜像** + 下 50.91 GB 权重（注意 9700 直连 HF/GitHub 极慢，走本机代理下载再传）。
4. **小样验证**：独立起 server（不碰 comfy-wow），EP01 镜一同一 seed 同一暗调提词，跑 480P 与 768P，对比耗时与画质抽帧。
5. **把 `/tmp/prompt_dark.txt` 移进项目正式目录**（现在在 9700 的 /tmp，重启会丢）。
6. **写前端接入方案**：用官方 `PaitonH3Ref2VA` 节点替换 `easy MiniMaxH3ReferenceToVideoBridge`，并把 `res9700` 分辨率映射到 Paiton 的 width/height（**注意节点上限 1344×768**）。
