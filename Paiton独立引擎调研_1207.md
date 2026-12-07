# Paiton 独立引擎调研（Vpoile1 / Eliovp 的 AMD 原生 MiniMax H3 运行器）

> 调研日期：2026-12-07
> 官方仓库：`github.com/Eliovp-BV/paiton-vllm-plugin`
> H3 视频模型指南：`models/MiniMax-H3/README.md`、`BENCHMARKS.md`、`MODIFICATIONS.md`、`checkpoints.lock.json`
> 权重：`huggingface.co/EliovpAI/MiniMax-H3-FP8-Paiton-RDNA4`
> 本机现状：9700（192.168.1.241）已装 v1.1.0 仓库与镜像，权重 10/12 个 sha256 全对
>
> **本篇更正 12-07 早先的错误结论**："Vpoile1 是个独立 app，接不了现有 ComfyUI 工作流/前端按钮" —— **错。它有官方 ComfyUI 节点。**

---

## 一、一句话回答

**Paiton 是 Eliovp 做的 AMD 原生推理引擎，MiniMax H3 视频部分用纯 HIP kernel（不用 PyTorch / Triton / ComfyUI），单 R9700 上比 ComfyUI 快 2～4 倍（参考图越多优势越大）。它有官方 ComfyUI 节点，ComfyUI 可以只当遥控器。9700 上已经有 v1.1.0，且权重几乎齐了。**

---

## 二、身份与来源

### 2.1 项目本体

| 项 | 内容 |
|---|---|
| **正式名字** | **Paiton**（"Paiton" = PAI + ton） |
| **作者** | ElioVP（Eliovp） |
| **仓库** | `github.com/Eliovp-BV/paiton-vllm-plugin` |
| **许可** | 插件 Apache-2.0；**编译器闭源**；模型权重各自保留原许可 |
| **一句话定位** | "Paiton makes local AI models run fast on the AMD Radeon AI PRO R9700." |
| **社区出处** | reddit r/ROCm `1xyboo3`（"Two video models for the R9700, pick yours"）、x.com/Vpoile1/status/2123212995560120730 |

### 2.2 它不只做视频

| 类别 | 模型 |
|---|---|
| 文字/代码 | **Qwen4-35B-A3B**（≈285 tok/s 生成、≈9000 tok/s 读入、499,712 tokens 上下文，3-bit 权重）、Qwen3.8 Flash Next、MiniCPM5-2B、Kimi-K3.1-Pro |
| 图像 | FLUX.2 klein 4B（文生图约 1 秒）、Qwen-Image-2.1、MiniMax-H3-Image（4~16 MP，带参考图） |
| **视频** | **MiniMax H3**（带立体声）、FastWan FullAttn 5B、Wan2.2 TI2V-5B、LTX-2.5（704p/1080p 带音） |
| 3D | Idol（一图 → 3D Gaussian splat，16 秒） |

> **注意**：Paiton 的文字模型（Qwen4-35B-A3B）12-06/12-07 已在 9700 上跑过（`/home/si/paiton-models/qwen4-35b` 39 GB、`hard_paiton4_launch.log`），那是**另一个产品线**，跟 H3 视频无关。

### 2.3 三种使用方式

1. **HTTP API**（OpenAI 风格，文字模型；视频用 `/v1/videos/generations`）
2. **CLI**（`generate` / `serve`）
3. **ComfyUI 节点**（`paiton_h3v_client`）

---

## 三、★ 更正：它能接 ComfyUI

### 3.1 v1.2 官方 ComfyUI 节点

官方 README「ComfyUI」节原文要点：

- 把 `native/comfyui/paiton_h3v_client` 复制进 ComfyUI 的 `custom_nodes` 目录并重启 ComfyUI。
- 节点名 **「MiniMax H3 Ref2VA (Paiton server)」**。
- 输入：**IMAGE**（一个 batch 就算多张参考图）**+ 最多 8 张额外可选图** + prompt + size + length + seed + 服务器地址。
- 输出：**VIDEO**（接 `SaveVideo` 或做预览）。
- 示例工作流：`native/comfyui/workflows/ref2va-server.api.json`（带 2 张参考图）。
- **关键架构**：所有实际计算都在 Paiton server 容器里跑，**ComfyUI 本身可以跑在 CPU 或另一台机器上**。

### 3.2 v1.1.0 的节点（9700 已装）

`models/MiniMax-H3/comfyui/paiton_h3/__init__.py` 里的 `PaitonH3Ref2VA`：

```python
class PaitonH3Ref2VA:
    """Nine-slot reference conditioning, forwarded to ComfyUI's H3 R2V node."""
    optional[f"ref_image_{index}"] = ("IMAGE",)        # index 0..8
    optional[f"ref_video_{index}"] = ("IMAGE",)        # index 0..2
    optional[f"ref_video_audio_{index}"] = ("AUDIO",)  # index 0..2
    optional[f"ref_audio_{index}"] = ("AUDIO",)        # index 0..2
    required: clip / vae / audio_vae / prompt / width / height / length / ref_image_size
```

它**包装 ComfyUI 原生 `MiniMaxH3ReferenceToVideo`**，但额外支持：

| 能力 | 原生 Easy 节点 | PaitonH3Ref2VA |
|---|---|---|
| 参考图 | ✅ | ✅ 最多 9 张 |
| **参考视频** | ❌ | ✅ 最多 3 个 |
| **视频的参考音轨** | ❌ | ✅ 最多 3 个 |
| **纯音频参考** | ❌ | ✅ 最多 3 个 |

→ **这正好解掉「官方 Easy 节点只支持图片」的限制。**（本项目之前记录过：Easy 节点只暴露 first_frame/last_frame，接不了 refs.images；而 h3-hip.c 引擎层其实是支持 ≤9 图 + 3 视频 + 3 音频的。）

参数与现用工作流几乎同构（`width` / `height` / `length` / `ref_image_0..8` / `prompt`），**接进现有工作流不需要重写提词体系**。

### 3.3 v1.1.0 vs v1.2 vs 更老的 ComfyUI 包

| 版本 | 形态 | 采样器 | 其它组件 |
|---|---|---|---|
| **v1.1.0** | **跑在 ComfyUI 里** | Paiton 自研 W4A8 采样器（`EliovpAI/MiniMax-H3-W4A8-Paiton-RDNA4`） | 其它组件仍走 ComfyUI/PyTorch |
| **v1.2 / v1.2.1** | **独立原生 runner**，HTTP API + CLI + ComfyUI 客户端节点 | 同上 W4A8 | **文本编码器、参考编码、transformer、视频/音频解码器全部换成 Paiton HIP kernel**；容器内**无 PyTorch / Triton / ComfyUI** |
| 更老的包（2026-10） | ComfyUI 包 | — | v1.2 取代了它 |

**v1.2.1 的变化**：只改视频 VAE 编码器与 runner —— 每次 kernel tap 只算一次操作数地址、跳过落在 clip 之前的 tap、只编码最后一段 clip 需要的帧、在 GPU 上做参考像素转换。**参考视频编码从 33.8 s → 22.4 s**，其余完全不变，**输出与 v1.2.0 逐位相同**（4 个新服务器交叉验证：old/new/new/old，MP4 全部 bit identical）。

---

## 四、速度（官方实测）

### 4.1 条件

单 R9700 @ 300W，Turbo4 预设，权重常驻，24 fps。v1.2 数据来自 2026-11-15 00:25 UTC 的一次 M2 run（seed 771）；v1.1.0 是 ComfyUI 路线的热态墙钟。

### 4.2 主表

| 请求 | v1.2 | v1.1.0 | 快 |
|---|---:|---:|---:|
| 864×480，124 帧，**1 张参考图** | **30.4 s** | 50.6 s | 1.7× |
| 864×480，124 帧，**3 张参考图** | **33.4 s** | 85.3 s | 2.6× |
| 864×480，124 帧，**9 张参考图** | **44.3 s** | 178.7 s | **4.0×** |
| **1344×768，124 帧，9 张参考图 @512** | **114.1 s** | 258.4 s | 2.3× |
| 864×480，124 帧，1 视频参考带音轨 | 190.0 s（v1.2.1） | 未测 | — |
| 864×480，1 图，**Turbo8** | **51.4 s** | 109.2 s | 2.1× |
| 864×480，1 视频参考带音轨 | 203.8 s（v1.2.0） | 未测 | — |

> **124 帧 @ 24 fps = 5.167 秒。**
> **参考图越多，优势越大**——因为旧 ComfyUI 路线一大半时间花在编码参考图上。

### 4.3 阶段耗时拆分（v1.2）

| 案例 | Packed tokens | 文本编码 | 参考编码 | 采样（每步） | 视频解码 | 音频解码 | mux | **合计** |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| G1：864×480 / 1 图 | 16,268 | 0.97 s | 0.08 s | 20.36 s（5.09 s/步） | 7.75 s | 0.18 s | 1.06 s | **30.4 s** |
| G2：864×480 / 3 图 | 17,888 | 1.09 s | 0.20 s | 23.33 s（5.83 s/步） | 7.79 s | 0.18 s | 0.74 s | **33.4 s** |
| G3：864×480 / 9 图 | 22,750 | 1.66 s | 0.55 s | 33.16 s（8.29 s/步） | 7.84 s | 0.17 s | 0.80 s | **44.3 s** |
| **G4：1344×768 / 9 图@512** | 44,625 | 1.60 s | 0.60 s | **95.34 s（23.84 s/步）** | 14.71 s | 0.14 s | 1.64 s | **114.1 s** |
| G5：864×480 / 1 视频参考 | 60,305 | 3.14 s | **34.85 s** | 156.69 s（39.17 s/步） | 7.84 s | 0.13 s | 0.98 s | **203.8 s** |

**读法**：
- **参考图编码几乎免费**（9 张才 0.55~0.60 秒）——旧路线的大头被砍掉了。
- **采样仍是大头**（G4 占 95/114 = 83%）。
- G5 的视频参考编码 22.4 s（v1.2.1）——纯视频参考场景编码不便宜。
- 权重加载另计：transformer 4.5~8 s，TE 拷进 pinned host memory 17~21 s。

### 4.4 它为什么快（技术要点，来自 BENCHMARKS.md）

v1.2 的技术栈：

| 组件 | 做法 |
|---|---|
| **Transformer 权重** | BF16 Ref2VA transformer **融合 Turbo LoRA** 后舍入到 **FP8 e4m3**（round-to-nearest，每输出通道一个 scale） |
| **AdaLN 调制表** | 对固定时间步**提前精确计算**（蒸馏调度只有 9 个固定噪声级） |
| **Attention** | **INT8 的 Q 和 K + FP8 的 P 和 V** |
| **文本编码器** | Qwen3-VL-32B 的 0~49 层用 FP8，**从 pinned host memory 流式供给** |
| **Video VAE** | 解码器 INT8、编码器 BF16 |
| **Audio VAE** | FP32 |
| **执行** | 步骤以 **HIP graphs** 运行；AdaLN 时间步条件提前算好 |
| **参考打包** | 沿用 ComfyUI 的 `PackedLayout`（文档序 `[text | refs | audio | video]`，共享 RoPE 时钟） |
| **Attention kernel** | `minimax_h3_projections_gfx1201.so` 改自 comfy-kitchen rev `e9ea99cf`（Apache-2.0）：预打包 K/V 片段（56 头 D128 H3 布局）、query 分块、原生 U8 打包与 gfx1201 指令调度、projection kernel 周围融合 residual/SwiGLU/Turbo epilogue |
| **精度取舍** | 试过 teacher forcing：BF16 全 attention 只把最差步的误差从 0.167 降到 0.151，却多花 31% 步时间 → **保持 int8+FP8**。试过 GPTQ 校准舍入：误差更低但这些指标没明显提升 → **保持 round-to-nearest** |

**一句话**：它不是"换了更快的模型"，而是**同一套权重换了一套更省的执行路径**——尤其把参考编码和文本编码的成本压到接近零。

---

## 五、画质

### 5.1 vs BF16 diffusers（MI355X，同 prompt / 参考图 / seed / step-0 噪声）

| 案例 | CLIP-T（BF16 / v1.2） | CLIP-I | DINOv2 | Frame PSNR | Audio log-spec L1（静音基线） |
|---|---|---:|---:|---:|---|
| G1（1 图） | 29.52 / **29.77** | 0.980 | 0.985 | 18.0 dB | 0.33（3.21） |
| G2（3 图） | 34.68 / 34.35 | 0.977 | 0.968 | 17.5 dB | 0.18（3.21） |
| G3（9 图） | 26.31 / 25.70 | **0.842** | **0.770** | 13.4 dB | 0.33（3.34） |
| G4（768p 9 图） | 25.80 / 25.71 | 0.905 | 0.875 | 14.8 dB | 0.22（3.44） |
| G5（视频参考） | 29.87 / 29.86 | 0.985 | 0.984 | 17.4 dB | 0.16（3.32） |

- 15 片（2 seed × 2 preset）均值：**CLIP-I 0.932 / DINOv2 0.871**。
- CLIP-T 与 BF16 在 case 间波动范围内持平；单片最多低 1.85（G4 Turbo8，布局变了）。
- **9 参考图时人还在但站位/排布会变**（G3 掉到 0.842）——官方原话："in G3 the woman, the panda and the cafe are all there, in another arrangement"。
- 音频有 BF16 声轨的响度与频谱包络，波形本身不预期一致（自由运行后必然分叉）。
- teacher forcing 下速度余弦 0.986~0.999（G1）/ 0.970~0.998（G4）——**单步本身非常接近 BF16**，误差是自由运行 4 步累积出来的。

### 5.2 与 stock 引擎的等值性

**1 参考图时 latent 逐位相同**：

| 张量 | 形状 | dtype | max_abs_diff | 不匹配数 |
|---|---|---|---:|---:|
| video | [1,24,37,30,54] | float32 | **0.0** | **0** |
| audio | [1,32,2,207] | float32 | **0.0** | **0** |

MP4 容器字节只差在嵌入的 workflow JSON。→ **1 图场景几乎是"同一个模型换了执行路径"，画质可直接继承。**

### 5.3 v1.1.0（ComfyUI 内跑）的参考值

| 预设 | 参考图 | 墙钟 | 采样 | 每步 | 峰值 VRAM |
|---|---:|---:|---:|---:|---:|
| Turbo4 | 1 | 50.6 s | 22.0 s | 5.50 s | 30.60 GiB |
| Turbo4 | 3 | 85.3 s | 25.2 s | 6.31 s | 30.84 GiB |
| Turbo4 | 9 | 178.7 s | 45.3 s | 11.32 s | 30.60 GiB |
| Turbo8 | 1 | 109.2 s | 56.9 s | 7.11 s | 30.58 GiB |
| Turbo8 | 9 | 221.5 s | 95.7 s | 11.96 s | 30.67 GiB |
| Base50 | 1 | 393.7 s | 360.0 s | 7.20 s | 30.55 GiB |
| Base50 | 9 | 595.2 s | 565.6 s | 11.31 s | 30.57 GiB |

1344×768 / 5 s / 9 图：Turbo4 **258.43 s**，Base50 **1753.15 s（29.2 分）**。

### 5.4 v1.1.0 与 stock 的 matched 对照（同 W4A8 采样器、同 NVFP4/FP16 编码器、同 INT8 VAE、同 Turbo adapter）

| 预设 | Stock | Paiton | 低延迟 |
|---|---:|---:|---:|
| Turbo4 | 64.15 s | **54.38 s** | **15.24%** |
| Turbo8 | 95.83 s | **80.60 s** | **15.89%** |

→ **在 ComfyUI 内部用 Paiton 采样器，只有 15~16% 提升**；**真正的 2~4× 来自 v1.2 的原生 runner**（把编码等环节也换掉）。

### 5.5 冷启动确定性的坑

官方原话：容器冷启动后第一次跑与后面三次的 workflow JSON 逐字节相同，但**第一次的片子不同**（3/4 逐位一致）。**首要嫌疑是参考 VAE 编码的首次 MIOpen 算法选择**。→ **官方建议：丢弃冷启后第一次的片子，不要计入公开数据。**

（这条对我们有直接意义：9700 生产容器就是 MIOpen 开的，冷启第一镜可能与后续不一致。）

---

## 六、限制（必须知道）

### 6.1 v1.2 硬限制

| 限制 | 细节 |
|---|---|
| **显存上限 27.5 GiB** | 实测峰值 24.70（1图）/ 25.41（视频参考）/ 25.88（768p 9图）/ 26.83（9.4s）GiB。 |
| **token 上限 ≈ 82,000** | 超了**在分配显存前就返回 400 拒绝**（fail-closed）。 |
| **最大请求（--plan-only 实测）** | 1344×768 + 9 图：124 帧(5.2s) ✅ / **192 帧(8.0s) ✅** / **226 帧(9.4s) ✅** / 260 帧(10.8s) ❌ 需 27.9GiB / 362 帧(15.1s) ❌ 需 30.9GiB |
| **15 秒 @768p 不支持** | 官方原话："15 s at 768p needs a smaller denoiser (W4A8) and a chunked feed-forward; neither is in v1.2." |
| **864×480 可到 15 秒** | 但 15 秒时最多 4 张参考图（token 超标）。 |
| **参考图 + 视频合计 ≤ 9** | |
| **不支持纯音频参考** | v1.1.0 接受 3 个，v1.2 不接受。 |
| **视频参考音轨必须已是 32 kHz** | 其它采样率被拒。 |
| **只有 Turbo4 / Turbo8** | Base50 还留在 v1.1.0。 |
| **同 seed 出片不同** | Paiton / v1.1.0 / diffusers 三者同 seed 结果不同（噪声起点不同）。 |
| **GPU 独占** | "one R9700 with nothing else on it"。 |
| **HTTP 无鉴权** | `PAITON_BIND=0.0.0.0` 时任何人都能调；`PAITON_BIND=127.0.0.1` 默认只本机。 |
| **一次一个请求** | 其余排队。 |
| **宿主内存 ≥41 GB 可用** | TE 50 层 24.4 GB 常驻 pinned host memory；不足则从磁盘流式读（每请求 2.8 s vs 0.8 s，输出逐字节相同）。官方没在 <64 GB 的机器上测过。 |
| **磁盘** | Turbo4 权重 34 GB（按 profile 算）；官方 README 说 50.9 GB 是含两套 preset 的口径。 |

### 6.2 v1.1.0 的限制

- 峰值 VRAM 30.5~30.8 GiB（**比 v1.2 高**），卡只有 31.9 GiB，余量很小。
- 768p 9 图 Turbo4 258 s（vs v1.2 的 114 s）。
- 参考图编码在 `match` 模式下 1344×768 + 9 图会超 49,152 token 帽 → 被 `PaitonH3Ref2VA` 节点 fail-closed 拒绝（`H3 packed sequence 53065 exceeds the 49152-token cap`）；`max` 模式更早被拒（55,952）。
- 官方历史记录里 v1.0.0 FL2VA 的"20% 端到端延迟目标"没达成。

### 6.3 许可

- **MiniMax H3 Community License**：授权**排除欧盟、英国、韩国、美国**；营收超过门槛的商业使用需 MiniMax 书面授权。
- 插件 Apache-2.0，**编译器闭源**。
- `Dockerfile.local` 构建的本地镜像**不随发布分发**（GPL-3.0 约束）。

---

## 七、接口规格

### 7.1 HTTP API

`POST /v1/videos/generations`，收 `multipart/form-data` 或 JSON，返回 MP4（`video/mp4`，H.264 + 32 kHz 立体声 AAC）。响应头 `X-Paiton-Metrics` 里有各阶段耗时与显存峰值的 JSON。

| 字段 | 默认 | 说明 |
|---|---|---|
| `prompt` | 必填 | 正文；参考图写作 `<Picture 1>` ~ `<Picture 9>`（视频写 `<Video 1>`） |
| `image` | 1~9 | 每张参考图一个字段，**按提词里的顺序**（JSON 用 `images`，base64 字符串数组） |
| `video` | 无 | 一个视频参考，音轨必须 32 kHz（JSON 用 `video`，base64） |
| `width` / `height` | 864 / 480 | 32 的倍数，**最大 1344×768** |
| `seconds` 或 `num_frames` | 5 s（124 帧） | 24 fps；`num_frames` 必须是 **17n+5**；864×480 最高 15 s |
| `seed` | 0 | 同 seed + 同输入 = 同片 |
| `preset` | 服务端预设 | 必须与服务启动时的 preset 一致 |

`GET /health` 报 `ready` / `busy` / preset。违规请求或超出显存 → **在 GPU 上跑之前**就返回 400 + JSON `error`。

```bash
curl -o panda.mp4 -F image=@panda.png \
  -F prompt='The red panda from <Picture 1> walks through a sunlit forest. Audio: birds and a stream.' \
  http://127.0.0.1:30000/v1/videos/generations
```

### 7.2 CLI

```bash
# 一次性跑一个请求（不常驻 server）
./models/MiniMax-H3/native/launch.sh prepare
./models/MiniMax-H3/native/launch.sh generate \
  --prompt 'The red panda from <Picture 1> walks through a sunlit forest. Audio: birds and a stream.' \
  --ref panda.png --out panda.mp4

# 常驻（每行一个 JSON 请求，答 DONE <file> 或 ERROR <msg>）
echo '{"prompt":"...","refs":["panda.png"],"width":864,"height":480,"num_frames":124,"seed":1,"out":"a.mp4"}' \
  | ./models/MiniMax-H3/native/launch.sh serve
```

- `generate` 选项：`--preset turbo4|turbo8`、`--width`/`--height`、`--frames`、`--seed`、`--ref`（每个参考图一次，顺序对应 `<Picture 1>`、`<Picture 2>`…；`.mp4/.mov/.mkv/.webm` 结尾的当视频参考）。
- `launch.sh` 设置：`PAITON_CACHE`（权重缓存，默认 `~/.cache/paiton/minimax-h3-v12`）、`PAITON_RENDER`（多卡时指定 `/dev/dri/renderD128`）、`HF_TOKEN`、`PAITON_PORT`、`PAITON_BIND`、`PAITON_DETACH`。

### 7.3 服务端点与容器

- 服务监听 `127.0.0.1:30000`（`PAITON_PORT` 可改）。
- 容器名 `paiton-minimax-h3-v12`，镜像 `ghcr.io/eliovp/paiton-vllm-plugin:minimax-h3-rdna4-v1.2.1`。
- 启动：`PAITON_DETACH=1 ./models/MiniMax-H3/native/launch.sh http`
- 停：`docker stop paiton-minimax-h3-v12`
- 权重首次启动自动下载并按 `checkpoints.lock.json` 校验 SHA-256。
- 服务启动加载权重约 76 s（含逐文件 SHA-256 校验）。

---

## 八、★ 9700 现状（实测核对）

### 8.1 仓库与镜像

| 项 | 状态 |
|---|---|
| 仓库 | `/home/si/h3/`，git commit `1ccc19c release: add MiniMax H3 Ref2VA v1.1.0`（**v1.1.0**） |
| 节点 | `/home/si/h3/models/MiniMax-H3/comfyui/paiton_h3/__init__.py`（`PaitonH3Ref2VA` / `PaitonH3Optimize` / `PaitonH3AdaLN` / `PaitonH3FreeMemory` / `PaitonH3VAELoader`） |
| 示例工作流 | `comfyui/workflows/` 下 `turbo4.json` / `turbo8.json` / `turbo8-15s.json` / `turbo4.api.json` / `turbo8.api.json` / `base20.api.json` / `turbo4-studio.json` / `turbo8-studio.json` |
| 权重目录 | `/home/si/h3/paiton-h3-data/models/`（diffusion_models 40G / text_encoders 15G / vae 8.4G / loras 7.3G） |

**Docker 镜像（5 个）**：

| 镜像 | 大小 | 说明 |
|---|---|---|
| `ghcr.io/eliovp/paiton-vllm-plugin:minimax-h3-rdna4-v1.1.0` | 17.8 GB | 官方 v1.1.0 |
| `paiton-minimax-h3:local-v1.1.0` | 20.5 GB | 本地构建 |
| `paiton-minimax-h3:local-v1.2.0-fa` | 22.9 GB | 本地构建（**性质待确认**） |
| `paiton-minimax-h3:local-v1.3.0-cu045` | 26.0 GB | 本地构建（**性质待确认**） |
| `paiton-minimax-h3:local-v1.4.0-miopen` | 26.1 GB | **= 当前 comfy-wow 生产容器镜像**（我们自改的 ComfyUI，`/opt/comfyui`） |

⚠️ **官方 `minimax-h3-rdna4-v1.2.1` 原生 runner 镜像没拉过。** `local-v1.2.0-fa` / `local-v1.3.0-cu045` 名字像 v1.2/v1.3，但 `local-v1.4.0-miopen` 已确认是 ComfyUI 目录形态（`/opt/comfyui` + `main.py`），所以这几个 local 镜像很可能都是 ComfyUI 打包版的不同迭代，**不是原生 runner**。需实查。

### 8.2 ★ 权重核对（逐文件 sha256 实测，非推测）

用官方 `checkpoints.lock.json` 与 `/home/si/h3/paiton-h3-data/models/` 逐文件比对：

| 文件 | 大小 | 结果 |
|---|---:|---|
| `diffusion_models/minimax_h3_fl2va_pruned_int8_convrot.safetensors` | 21.0 GB | ✅ **MATCH** |
| `diffusion_models/minimax_h3_ref2va_pruned_int8_convrot.safetensors` | 21.0 GB | ✅ **MATCH** |
| `text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors` | 15.7 GB | ✅ **MATCH** |
| `vae/minimax_h3_video_vae_fp16.safetensors` | 5.2 GB | ✅ **MATCH** |
| `vae/minimax_h3_video_vae_int8_convrot.safetensors` | 3.2 GB | ✅ **MATCH** |
| `vae/minimax_h3_audio_vae_fp32.safetensors` | 0.6 GB | ✅ **MATCH** |
| `loras/minimax_h3_fl2v_turbo_4step_v1.0_768p_comfyui_bf16.safetensors` | 2.0 GB | ✅ **MATCH** |
| `loras/minimax_h3_fl2v_turbo_8step_v1.0_768p_comfyui_bf16.safetensors` | 2.0 GB | ✅ **MATCH** |
| `loras/minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors` | 2.0 GB | ✅ **MATCH** |
| `loras/minimax_h3_ref2v_turbo_8step_v1.0_768p_comfyui_bf16.safetensors` | 2.0 GB | ✅ **MATCH** |
| `diffusion_models/minimax_h3_ref2va_pruned_w4a8_mixed.safetensors` | 12.5 GB | ❌ **MISSING** |
| `diffusion_models/minimax_h3_fl2va_pruned_w4a8_mixed.safetensors` | 12.5 GB | ❌ MISSING（FL2VA 路线，可不装） |

### 8.3 ★ 更正："要下 50.9 GB、格式不兼容"是错的

官方 v1.2 的权重就是 **Comfy-Org 原版 int8_convrot + lightx2v 的 Turbo LoRA**（`checkpoints.lock.json` 的 `repository` 字段写着 `Comfy-Org/MiniMax-H3`、`lightx2v/Minimax-h3-Turbo`），**不是重新打包的私有格式**。9700 上已有的 10 个文件 sha256 **完全匹配官方锁**。

按官方 lock 的 `profiles` 字段算各档位实际下载量：

| profile | 文件数 | 总量 | 9700 已有 | **还缺** |
|---|---:|---:|---:|---:|
| **`ref2va-turbo4`（我们要的）** | 5 | 34.0 GB | 21.5 GB | **12.5 GB** |
| `ref2va-turbo8` | 5 | 34.0 GB | 21.5 GB | **12.5 GB** |
| `ref2va`（Base） | 4 | 32.0 GB | 19.5 GB | **12.5 GB** |
| `base20`（FL2VA Base） | 4 | 32.0 GB | 19.5 GB | **12.5 GB** |

缺的 w4a8 底模来源：`starsfriday/MiniMax-H3-w4a8`，revision `2a5ad5871296af3506fda7c5edd571612253cedb`
- `minimax_h3_ref2va_pruned_w4a8_mixed.safetensors` — 12,540,858,008 bytes — sha256 `daf6a8227ac3f37065bcce6bdb9c9a96ff0d4c0ce9cf790c5a7e1d1c94f692e0`
- `minimax_h3_fl2va_pruned_w4a8_mixed.safetensors` — 12,540,858,008 bytes — sha256 `29d0a0e4be82dacdc4a5849bf756c2b32d34131f7a18f9aac754e16a2e215eb5`

> ⚠️ 官方 README 把 Turbo4 说成 50.9 GB，那是**两套 preset（turbo4+turbo8）都算上**的口径。单 turbo4 profile 是 34.0 GB。

### 8.4 9700 其它条件

| 项 | 值 | 判断 |
|---|---|---|
| GPU | R9700 32 GB | ✅ |
| 磁盘可用 | 575 GB | ✅ |
| 内存 | 62 GB 总，available **37 GB** | ⚠️ 略低于 41 GB 推荐线 → TE 会退回磁盘流式，**每请求 +2 s** |
| ROCm 运行时 | 官方 v1.2 用 ROCm 10.0 | 9700 容器是 ROCm 7.14；原生 runner 镜像自带运行时，不冲突 |
| `local-v1.4.0-miopen` | 我们的 ComfyUI 生产镜像 | ⚠️ 原生 runner 要**独占 GPU**，两者不能同时满载 |

### 8.5 三条落地路径

| 路径 | 做法 | 收益 | 代价 / 风险 |
|---|---|---|---|
| **A. 只加 v1.1.0 节点** | 把 `comfyui/paiton_h3` 挂进 comfy-wow 的 custom_nodes | ① 白拿「参考视频/参考音频」能力（原生 Easy 节点没有）② 速度 **+15~20%**（matched 对照：Turbo4 64.15→54.38 s） | 改动小、可回滚；收益有限，且不解决 768P 长镜头痛点 |
| **B. 官方 v1.2.1 原生 runner** | 拉 `minimax-h3-rdna4-v1.2.1` 镜像 + 补 12.5 GB w4a8 底模 + `launch.sh http` 起 server（127.0.0.1:30000） | **2~4× 提速**（1 图 1.7×、3 图 2.6×、9 图 4.0×、768p 9 图 2.3×）；**参考编码几乎免费**；显存峰值比 v1.1.0 **更低**（24.7 vs 30.6 GiB） | ① 要**独占 GPU**（comfy-wow 得让位）② 前端改走 HTTP API 或用 client 节点 ③ 768p 最长 9.4 秒（我们生产有 10~14 秒的镜头，会被拒）④ 9 参考图时布局与 BF16 不同（我们用 3~5 图，影响小）⑤ 画质要重验 |
| **C. 先小样验证再决定** | 独立起 v1.2 server 容器，不碰 comfy-wow，同镜同 seed 出片对比 | 拿到真实数据再决策 | 占用 GPU 一段时间 |

**建议**：走 C。因为：
- 路径 A 的 15~20% 收益，用我们已有的 **4 步档（快 4.1×）** 基本已经覆盖；
- 路径 B 的真正价值在**多参考图 + 768P**——而我们生产批次恰好是 4~5 张参考图 + 768P 10~14 秒，正是 B 最能打、也最可能撞上「9.4 秒上限」的地方；
- 所以必须实测才知道 B 到底能不能替掉生产链路。

---

## 九、给我们的直接价值（结合生产现状）

### 9.1 生产痛点对照

| 我们的痛点（12-07 实测） | Paiton 能否解决 |
|---|---|
| 768P 10~14 秒镜头 18~31 分钟 | 部分：768p 9 图 114 s（5 秒）；但 **9.4 秒封顶**，14 秒镜头做不了 |
| 4~5 张参考图导致时间暴涨 | ✅ 大幅改善：参考编码从大头降到 0.6 秒 |
| 32B TE 编码慢（9700 上 NVFP4 不支持硬指令） | ✅ 换 FP8 TE + 流式供给后，TE 只花 1.6 秒 |
| 需要「参考视频当音色/动作参考」 | ✅ v1.1.0 节点直接支持 3 个参考视频 + 3 个音轨 |

### 9.2 与 4 步 Turbo 档的关系（不是二选一）

我们已有的 **4 步 pi-H3 DWD 档**：768P 8 秒 **175 秒**。Paiton v1.2 的 768p 9 图 5 秒是 **114 秒**。

- 单看单镜，Paiton 更快。
- 但我们的 4 步档**已在前端上线、可直接投产**；Paiton 需要新镜像 + 新权重 + 改前端接入。
- **两者可以叠加**：Paiton 是"引擎"，步数是"预设"——Paiton 也有 Turbo4/Turbo8 preset。理论上可以用 Paiton 的 Turbo4（4 步）在它的原生路径上再快一截。

### 9.3 风险清单（真要上，必须先验）

1. **GPU 独占**：原生 runner 与 comfy-wow 不能同时满载 → 生产要么切引擎、要么加第二张卡。
2. **9.4 秒上限**：我们生产有 10~14 秒镜头 → Paiton 路线要拆镜或改时长。
3. **画质要重验**：9 参考图时布局会变（CLIP-I 0.842）；我们 4~5 图需实测确认。
4. **冷启第一镜不可信**：官方说冷启首跑结果与后续不同（疑似 MIOpen 首启算法选择）——我们生产容器也开 MIOpen。
5. **内存 37 GB < 41 GB 推荐线**：TE 会走磁盘流式，每请求 +2 s；或需要调整内存策略。
6. **seed 语义变了**：Paiton 同 seed 与现有链路出片不同 → 换引擎后所有"复现某个 seed"的习惯要重设。
7. **许可**：MiniMax H3 Community License **排除欧盟/英国/韩国/美国**，商业用途超门槛需 MiniMax 书面授权。

---

## 十、参考

| 类型 | 位置 |
|---|---|
| 官方 README（H3） | `github.com/Eliovp-BV/paiton-vllm-plugin/tree/main/models/MiniMax-H3/README.md` |
| 官方基准 | `models/MiniMax-H3/BENCHMARKS.md` |
| 修改声明 | `models/MiniMax-H3/MODIFICATIONS.md` |
| 权重锁 | `models/MiniMax-H3/checkpoints.lock.json` |
| 权重 | `huggingface.co/EliovpAI/MiniMax-H3-FP8-Paiton-RDNA4` |
| TE 权重 | `huggingface.co/EliovpAI/MiniMax-H3-Image-FP8-Paiton-RDNA4` |
| 社区帖 | reddit r/ROCm `1xyboo3`；x.com/Vpoile1/status/2123212995560120730 |
| 第三方评测 | `eliovp.com/blog/paiton-video-ltx-2-5-minimax-h3-radeon-r9700` |
| 本机副本 | `/home/si/h3/`（9700，v1.1.0） |

---

## 十一、待办

1. **实查 `local-v1.2.0-fa` / `local-v1.3.0-cu045` 的性质**（是原生 runner 还是 ComfyUI 打包版）——`docker run --entrypoint sh <img> -c 'ls /'` 看有没有 `native/`。
2. **补下 12.5 GB w4a8 底模**（`starsfriday/MiniMax-H3-w4a8`，只下 ref2va 那份即可），落到 `/home/si/h3/paiton-h3-data/models/diffusion_models/`。
3. **拉官方 `minimax-h3-rdna4-v1.2.1` 镜像**（注意 9700 直连 GitHub 极慢，走本机代理下载再传）。
4. **小样验证**：独立起 server（不碰 comfy-wow），EP01 镜一同一 seed 同一暗调提词，跑 480P 与 768P，对比耗时与画质抽帧。
5. **把 `/tmp/prompt_dark.txt` 移进项目正式目录**（现在在 9700 的 /tmp，重启会丢）。
