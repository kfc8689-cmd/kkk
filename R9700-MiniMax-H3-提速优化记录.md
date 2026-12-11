# AMD R9700 · MiniMax H3 出图提速完整实战记录

> 时间：2026-12-02 ～ 2026-12-11
> 硬件：AMD Radeon AI PRO R9700（gfx1201 / RDNA4，32GB），宿主机 Ubuntu 26.04.1 + 内核 7.0
> 软件：ComfyUI 0.34 → 0.47.0，PyTorch 2.12 + ROCm 7.14，flash-attn 2.8.4（CK 后端）
> 目标：在不破坏生产（125B 大模型 + ComfyUI 单卡互斥）的前提下，压低 MiniMax H3 单镜渲染耗时
>
> **阶段 1～15 是 12-02 ～ 12-03；阶段 16～19 是 12-07 的后续（4 步档上线、提词暗调纠错、768P 基准更正、Paiton 调研）；阶段 20 是 12-11（CK Attention A/B 实测 + GPU Hang 事故）。**
> 12-05 ～ 12-06 的完整记录见 `R9700调试汇总_1205-1207.md` 与 GitHub 上的《R9700 · Qwen4 35B 升级与三方精度对比汇总》。

---

## 一、最终结果速览

**同一镜（EP01 镜一，480×864，8 秒 192 帧，同 seed、同 3 张参考图）的全程时间账：**

| 阶段 | 单镜耗时 | 相对起点 | 状态 |
| --- | --- | --- | --- |
| 起点：ComfyUI 0.34 + flash-attn | 272.91 s | 基准 | — |
| 升级 ComfyUI 0.45.6 | 261.6 s | −4% | ✅ 有效，保留 |
| + RDNA4-Accel（TE BF16 + VAE BF16） | 244.0 s | −10.6% | ✅ 有效，保留 |
| + MIOpen | 207.5 s | −24% | ✅ 有效，保留 |
| 今天（12-03）修复卡死后复测 | 206.11 s | −24.5% | ✅ 稳定 |

**另有 2 步 / 4 步小样路线（pi-H3 DWD，换模型换节点，不是同一条流水线）：**

| 档位 | 冷启动 | 热态 | 用途 |
| --- | --- | --- | --- |
| 8 步正式（原流程） | 206 s | ~186 s | 正式交付，动作完整 |
| **8 步 + CK Attention + Sol（12-11 测试容器实测，480P）** | **120 s（480P）** | — | ⚠️ 仅 480P 实测；生产基准 290 s 是 768P，**尺寸不同不可比**；尚未并入生产 |
| 4 步（pi-H3） | 70.7 s | **55 s**（正式稿） | **768P 175 s**；动作比 2 步完整，静态画质与 8 步无差 |
| 2 步（pi-H3） | 51.9 s | 24.6 s | 只看小样；快速动作糊 |

**768P 下的真实对照（12-07 实测，同提词同 seed 同参考图）：**

| | 4 步 | 8 步 |
| --- | --- | --- |
| 768×1376 / 8 秒 / 3 图 | **175 s** | **720 s**（快 4.1×） |
| 静态画质（脸部光影） | **与 8 步无差，甚至略强** | 与 4 步无差 |
| 动态动作 | ❌ 掌掴命中抓不到、扣腕拖到 4 s | ✅ 挥掌→命中→扣腕完整 |
| 定位 | 对话 / 情绪特写 / 慢速运镜 | 掌掴 / 打斗 / 奔跑 / 快速转身 |

> 净结论：**8 步正式档一镜省约 67 秒（273→206，−24.5%）**；按一集 20 镜算约省 22 分钟。
> 2 步快 4～8 倍但快速动作糊，只适合看样，不适合正式交付。
> **12-07 补充**：4 步档在 768P 下可用且已上线前端按钮（分镜审查页「R9700 全渲小样4步」），动作大的镜头仍需 8 步。

---

## 二、逐项尝试清单：什么有效、什么无效

### ✅ 有效的（已进生产）

| # | 做了什么 | 增加/改了什么 | 收益 | 验证方式 |
| --- | --- | --- | --- | --- |
| 1 | ComfyUI 0.34 → 0.45.6 | 换容器内 `/opt/comfyui` 目录 + comfy-kitchen 0.2.41 等包 | −11 s / 镜（−4%） | 同镜同 seed 冷启动对比，内部计时 |
| 2 | RDNA4-Accel 的 Text Encoder BF16 | 自写隔离节点 `H3BundleAccel`（节点 9001），改 bundle.clip 的 model_options | −11 s / 镜（−4%） | 基线 272.91 → 261.96 s |
| 3 | MIOpen 打开 | `COMFYUI_ENABLE_MIOPEN=1` 环境变量 + 固化镜像 `v1.4.0-miopen` | **−36.5 s / 镜（−14.8%，最大单项）** | ABAB 两轮重启容器，243.5 → 207.5 s |
| 4 | flash-attention（本来就有，但发现它是大头） | 无需增加；发现关掉它从 274 s 暴涨到 377 s | 约 100 s / 27% | 有 flash 273.9 s vs 无 flash 377 s |
| 5 | 修复 GPU 卡死 | 容器加 `--ulimit nofile=65536:65536` | 让 2 步从"必卡死"变可用（46 s） | 四组对照实验坐实根因 |
| 6 | pi-H3 2/4 步（另起一条小样线） | 下载 2 个 DWD 适配器 + 装 piFlow 节点包 + 新工作流 | 2 步热态 24.6 s（快 8.5×） | EP01 镜一同镜对比 + 抽帧验画质 |

### ❌ 无效的（试过，明确放弃）

| # | 做了什么 | 结果 | 为什么无效 |
| --- | --- | --- | --- |
| 1 | 升宿主机驱动到 amdgpu 31.70 | 速度 273.9 → 275 s（中性，差 0.4%） | 驱动不在瓶颈层 |
| 2 | 换 TheRock gfx120X 专用 torch 2.9.1 | 4096² fp16 129.8/130.7 vs 128.5/130.9 TFLOPS，**完全一样** | 瓶颈在 ROCm 对该模型算子的实现，不在 torch 版本 |
| 3 | 换 torch 2.15 + ROCm 10.2（含重编 flash-attn） | 207.4 s vs 207.5 s，**零收益（差 0.05%）** | 同上；ROCm 10.2 对 R9700 是维护+框架升级，非专属加速 |
| 4 | SageAttention v2.2.0（PR#381） | 308.29 s vs flash 275 s，**反而慢 12%** | PR 的 num_stages 硬编码给 RDNA3，套到 RDNA4 无效；ns=2 更慢 321.8 s |
| 5 | RDNA4-Accel 的 VAE BF16（在 0.34 上） | 直接报错 `Attention 无 rms_rope` | 新版 API，0.34 不支持；升级 0.45.6 后才拿到 |
| 6 | ROCm 10.2 的 hipBLASLt gfx1201 fp8/int8 优化 | 已在用（10.2 的 so 排在 LD_LIBRARY_PATH 前面） | 别人 7900XTX（gfx1100）拿的是 fp16/bf16 GEMM 优化，我们的 H3 是 bf16，吃到的是另一份 |
| 7 | 4 步替代 2 步救"快速动作糊" | 4 步 70.7 s，3.2 s 挥手帧同样糊成粉色拖影 | 糊是 480P 低分辨率的运动模糊，不是步数不够 |
| 8 | ref2va + pi-H3 做 R2V（第一版） | 角色没锁住 | 是我接线错了（用了 ImageToVideo 而非 ReferenceToVideo），不是适配器不兼容；改正后成功 |

---

## 三、每一步的详细过程

### 阶段 0：起点状态（12-02 上午）

- 用户指令"退出 125B，启动 ComfyUI"，按字面执行，未多动。
- 执行前：125B 在跑（4 进程，显存 31.34G），comfy-wow 容器 Exited(143)，8188 不通。
- 操作：`kill -TERM` 优雅退出 125B → 8 秒后显存回落到 0.05G → `docker start comfy-wow`。
- 验证：8188 就绪，队列 0/0，模型无补丁。
- **铁律记下**：125B 与 ComfyUI 单卡互斥，起 125B 前必须先停 ComfyUI 并确认显存≈0.05G，否则 125B 引擎会因显存不足退出。

### 阶段 1：ROCm 10.2 / PyTorch 2.15 升级可行性（❌ 方向错，但过程有收获）

- 用户看到"别人 7900XTX 升 ROCm 10.2 提升很大"，要求核实。
- 纠正旧错误结论：ROCm 10.2 的 torch 镜像真实存在，之前失败是 9700 连不上 Docker Hub（无代理），不是没有。
- 副本容器 `comfy-10test` 装 `torch 2.15.0+rocm10.2.0` 成功，但**任何 GPU 运算报 `hipErrorInvalidKernelFile`**。
- 装完的坑：镜像 `PYTHONPATH` 让 pip 把包装到 `/opt/h3-deps`，而 python 优先加载 `/opt/paiton/site-packages` 的旧 torch 2.12 —— 必须改 PYTHONPATH 才真正加载新版。
- 结论：单独换 torch 跑不起来，必须连宿主机驱动栈一起升。生产未动。

### 阶段 2：升宿主机驱动底座（➖ 中性）

- 用户拍板"我知道风险，直接升"。备份在 `/home/si/ROCM_UPGRADE_BACKUP.txt`。
- 核实：官方兼容表明确 **amdgpu 31.70 同时支持 ROCm 7.14 和 10.2**，升驱动不破坏现有 7.14 容器。
- 执行：加 repo.radeon.com GPG key + amdgpu.list，`apt install amdgpu-dkms`（1:7.2.3.31700000），DKMS 编译成功，`reboot`。
- 验证：新驱动 `/lib/modules/.../updates/dkms/amdgpu.ko.zst` 加载，GPU 正常，无 dmesg 错误。
- **但新 torch 仍跑不了** —— 定位到 wheel 的 gfx1201 kernel code object 问题，不是驱动、不是缺架构。
- 补测：驱动升级后生产环境（带 flash）速度 275 s vs 旧驱动 273.9 s → **中性，差 0.4%**。
- 回退方法（若需要）：`sudo apt autoremove amdgpu-dkms && sudo rm /etc/apt/sources.list.d/amdgpu.list && sudo reboot`。

### 阶段 3：TheRock gfx120X 专用 torch（❌ 微收益 3%）

- 找到关键：通用源的 torch 2.15 kernel code object 无效，**必须用 gfx120X 专用源** `https://rocm.nightlies.amd.com/v2/gfx120X-all/`，`pip install --no-deps torch==2.9.1+rocm7.14.0a20260611`。
- 装上后 `arch_list=['gfx1200','gfx1201']`，GPU 运算通过。
- 真实渲染 A/B（同镜同参）：
  - 新版 gfx120X torch2.9.1（无 flash）= 366 s
  - 生产版 torch2.12（无 flash）= 377 s
  - 生产版 torch2.12（**有** flash，历史基准）= 273.9 s
- **结论：torch 换版只值 3%；真正决定快慢的是 flash-attention，贡献约 100 s / 27%。**

### 阶段 4：SageAttention PR#381（❌ 反而慢 12%）

- 来源：`baramofme/comfyui-rocm-triton-flashattn` → SageAttention v2.2.0（thu-ml PR#381）。
- 作者 benchmark 宣称 MiniMax H3 8 步 303.6 → 192.2 s（−36.7%），环境与本机生产完全一致。
- 安装：`git clone` 在本机走代理 `127.0.0.1:7890`（9700 直连 GitHub 极慢会卡死），`git checkout d1a57a54 && git apply pull/381.diff && pip install --no-build-isolation .`。
- 注意：`--use-sage-attention` 与 `--use-flash-attention` 互斥。
- **本机实测：sage 308.29 s vs flash 275 s → 反而慢 12%，−36.7% 没复现。**
- 根因：PR#381 把 `num_stages` 硬编码为 1（作者是给 RDNA3/gfx11xx 调的），gfx1201 被硬套；改成 2 → 321.8 s 更慢，ns=1 反而最优，RDNA4 上无解。
- ⚠️ 踩坑：ComfyUI 缓存，同参数重复提交第二次直接返回旧结果（1.25 s），看起来"变快了"。**必须看日志 `Prompt executed in X seconds` 才是真值。**

### 阶段 5：RDNA4-Accel 的 Text Encoder BF16（✅ 有效，−11 s）

- 来源：`penguinhelmet/ComfyUI-RDNA4-Accel`，新增节点 Text Encoder BF16（视频文本编码 42–48 s → 11–12 s）、Load VAE BF16、两个 Triton 内核、Unpinned Offload、VAE Chunked Conv3D。
- 装到 0.34 的坑：节点 import 时 `minimax.PH3ImageQwen3VL` 不存在 → 用 `hasattr` 判存在即可。
- Easy 打包节点问题：本项目工作流用 `MiniMaxH3EasyLoader → MINIMAX_H3_BUNDLE`，clip 藏在 dataclass 里没有独立输出 → **自写隔离节点 `H3BundleAccel`**（`dataclasses.replace` + `clip.patcher.model_options["h3accel_te_bf16"]=True`）。
- 隔离做法：`/home/si/test_cn` 目录（生产 custom_nodes 软链 + 新节点），单独挂给测试容器，生产不挂，测完删除。
- **实测：基线 272.91 s → TE BF16 261.96 s（省 11 s / 4%）**。作者宣称的 33 s 没复现（我们 prompt/参考图更小）。
- Load VAE BF16 在 0.34 上直接报错 `comfy.ldm.minimax.vae.Attention 无 rms_rope`，只有升级 0.45.6 后才拿到。

### 阶段 6：ComfyUI 0.34 → 0.45.6（✅ 有效，−11 s）

- 用户拍板升级。前置备份 `docker commit comfy-wow comfy-wow-bak:034`（24.2 GB）。
- 关键结构事实：9700 上 ComfyUI **不是 git 仓库**，是烤进镜像的纯目录（719 MB），`/opt/comfyui` 也不是 bind mount → 升级 = 换容器内目录 + 换包。
- 步骤：`mv /opt/comfyui /opt/comfyui.bak034` → `docker cp` 新版（注意目录会嵌套，要手动 mv）→ 升级 comfy-kitchen 0.2.41 + frontend 1.58.5 等。
- 遮蔽坑：`PYTHONPATH=/opt/h3-deps...` 排在 venv 前，`pip install --target=/opt/h3-deps --upgrade` 且先 rm 旧包目录，否则残留旧 .py。
- 验证全通过：0.45.6 零 IMPORT FAILED；**14 个关键节点输入签名与 0.34 完全一致** → app 的静态工作流 JSON 无需改；渲染 192 帧正常，像素级差异 7~22 属 GPU 浮点非确定性正常范围。
- 性能：0.34 冷启动 272.91 → 0.45.6 冷启动 261.6 s（−4%）；0.45.6 + Accel 248.2 s（−9%）；0.45.6 热渲染 196.09 s（−28%）。
- ⚠️ 事故：测试容器 comfy-045 忘停 → 与生产同时加载 H3 模型 → 生产 OOM。**铁律：测新版必须先停生产，测完立刻删测试容器。**

### 阶段 7：把 RDNA4-Accel 接进 app 工作流（✅ 有效，到 244 s）

- 用户指令"加"。改 `workflows/MiniMax_H3_Easy_r2v_amd9700.json`：新增节点 9001 `H3BundleAccel`，node2.h3_bundle 由 `["1",0]` 改为 `["9001",0]`。
- app 侧无需改代码：`pruneWorkflow` 从 spec.outputs 做可达性分析，新节点在链路上不会被剪掉（实测 18 节点含 9001）。
- **端到端实测（app 真实 buildWorkflow → 提交 8188）：244.0 s（内部 242.43 s）**，`applied={'te_bf16': True, 'vae_bf16': int8_convrot}` ✅。
- 累计：272.9 → 261.6 → 244.0 s = −10.6%。
- 注意：本机 5070Ti（N 卡）共用的 `MiniMax_H3_Easy_r2v.json` **保持原样**（本机没装 RDNA4 节点，改了会报 node not found）。

### 阶段 8：PROD2 工作流也接入（✅ 有效，但属另一条基线）

- 用户选"方案 1"：给 PROD2 单独做 9700 专用工作流，不再共用本机文件。
- 新建 `workflows/MiniMax_H3_Easy_r2v_amd9700_novoice.json`：删 node18 SageAttention（AMD 上必报错）、node37 重指向 node2、加 node9001。
- 改 `workflow-specs.js` 加 spec、`config.json` machines[1] 指向新 workflow。
- 端到端实测 301.1 s（内部 299.35 s）—— 这是 PROD2 这条 fp8/20 步路径自身基线，不是加速后变慢。

### 阶段 9：MIOpen 开关实测（✅ 最大单项，−36.5 s）

- 线索：`comfy/model_management.py:481-490`，RDNA3 及更新架构（含 gfx1201）默认设 `torch.backends.cudnn.enabled=False`（历史 workaround），除非 `COMFYUI_ENABLE_MIOPEN=1`。
- 严格 A/B（同一 bench_run.py、同一含 9001 工作流、同 seed、冷启动，ABAB 两轮重启容器）：
  - MIOpen **关**：243.5 s
  - MIOpen **开**：**207.5 s → 快 14.8%（36 秒）**
  - 开 + 换 seed 热态：186.4 s
- 画质验证：192 帧、像素标准差 65-66、无花屏/NaN ✅。
- 已保留：镜像固化 `paiton-minimax-h3:local-v1.4.0-miopen`，退回快照 `comfy-wow-bak-miopentest:20261202`。
- ⚠️ 官方资料冲突：ComfyUI issue #15674 有 RX9070XT 用户开 MIOPEN 后 SD1.5 出图从 0.9 s 变 85 s（慢 100×）。**判定：那些惨案是 SD/FLUX 图像模型，我们是 MiniMax H3 视频、VAE 卷积密集，以实测为准。若以后这台机器跑 SD/FLUX 异常慢，第一时间怀疑 MIOPEN 开关。**

### 阶段 10：ROCm 10.2 官网深挖（❌ 结论：加速已吃到）

- 用户质疑"没细看 AMD 官网"，逐段读了 ROCm 10.2 release notes（6 万字）。
- hipBLASLt 1.5.0：gfx1100 的 fp16/bf16 NN GEMM 优化 = 7900XTX 提升的原因；gfx1201 的 fp8/int8 TN GEMM 优化 = 我们这张卡的份。
- **实测 `probe_lib.py`：hipBLASLt 1.5（10.2 版）已在用** ✅（`/opt/rocm/core-10.2/lib/hipblaslt/library/gfx1201/Kernels.so-000-gfx1201.hsaco` 被加载）。
- MIOpen 仍是 7.14 版；改 `ROCM_PATH` 无效，torch 2.12 编译期绑定决定，要吃 3.6.2 须整体换 torch（见阶段 11）。
- 21:16 补查官网原文：10.2 优化清单里**根本没有 gfx1201 的 bf16 加速项**；gfx1201 拿到的是 fp8/int8，而 H3 全程 bf16 → 别人提升大、我们零收益，两者不矛盾。
- 21:39 澄清：ROCm 10.2 的"新增支持"清单里**没有 R9700**（gfx1201 是之前版本已支持）；10.2 对 R9700 是"维护 + 框架升级"，非专属加速。

### 阶段 11：换 torch 2.15 + 重编 flash-attn（❌ 折腾到底，零收益）

这是最曲折的一段，中间多次"结论反转"，按时间线记：

1. **17:15 第一次尝试**：成功把 torch 2.12+rocm7.14 全套换成 2.15.0+rocm10.2。依赖链：torch 228MB + triton 466MB + rocm-sdk-core 480MB + device-gfx1201 349MB + libraries 275MB。9700 直连 AMD 源只有 4–11 KB/s → 改本机 pip download（3.4 MB/s，快 300 倍）再 scp。
   - 实测：torch2.12+MIOpen+flash = 207.5 s；torch2.15+MIOpen3.6.2+Triton attention = **487.1 s（慢 2.3 倍）**。
   - 根因：flash_attn_2_cuda.so 为 torch 2.12 编译，2.15 上报 `hipErrorInvalidKernelFile` → 退化成 Triton 慢路径。
2. **17:20 用户拍板"把零件按新版重新编译"**：编译 flash-attn 2.8.4 → 成功（COMPILE EXIT=0，159 MB），但加载后 GPU kernel 仍 `hipErrorInvalidKernelFile` → 当时判定"地基问题，无解"。
3. **19:30 反转 — AMD 官网找到真根因**：ROCm 10.2 起用 TheRock 构建，官方安装法 `pip install --index-url .../whl-next/ "torch[device-gfx1201]" "torchvision[device-gfx1201]" torchaudio`。**漏装了隐藏依赖 `amd-torch-device-gfx12-0`（AOTriton 预编译 flash kernel，172 MB）** → 补齐后 torch 2.15 在 gfx1201 上 GPU kernel 正常（`KERNEL_OK 32.0`）。
4. **20:55 重编译成功**：flash-attn 2.8.4 针对 torch2.15 编译成功（约 80 分钟，1830+ gfx1201 内核变体），`FLASH_KERNEL_OK ... finite: True`。"零件按新版重编译"任务本身完全成功。
5. **21:15 最终结案 — 零收益**：用 commit 镜像建 `comfy-render102`，真实渲染 A/B：新版 torch2.15+MIOpen3.6.2+新编 flash = **207.4 s** vs 生产 207.5 s，**差 0.05%，零收益**。
   - 人话结论：官网答案找到并验证了——"跑不起来"是漏装一个隐藏 kernel 包，补上后新版完全能跑，flash 也重编成功了。但速度和原来一模一样。**换底层毫无帮助，维持现状。**

### 阶段 12：pi-H3 DWD 2/4 步路线（✅ 另一条小样线，快 4～8 倍）

- 背景：之前只盯"给现有 8 步加加速开关"，漏了 RDNA4-Accel 仓库 example_workflows 里的 pi-H3 DWD 路线 —— 这是**换一套出图方式**，非加开关。
- 原理：pi-Flow v2 蒸馏 2/4 步 + DWD（Decoding Without a Decoder）最后一步直接吐像素、跳过 VAE 解码器。
- 作者实测（R9700，1344×768，5 秒，2 步）：47 s warm / 102 s cold，约 4.8 倍。
- 下载两个适配器（各 2.04 GiB，sha256 已校验）：`pi_h3_2step_dwd_adapter_int8_convrot.safetensors`、`pi_h3_4step_dwd_adapter_int8_convrot.safetensors`。
- 测试环境：独立容器 `comfy-pih3-test`（8189），生产全程队列 0、未动。
- 踩坑：① extra_model_paths 路径不能再加 `models/` 前缀；② BlockSparseAttention 必填 `selection.tau`；③ pi-Flow Scheduler 只输出 SIGMAS 不输出 MODEL，BasicGuider.model 要直连 BLOCK 输出；④ **测试容器 ulimit 1024 会 `Too many open files`，加 `--ulimit nofile=65536:65536`**（这个坑 12-03 第一天又踩了一次，见阶段 14）。
- 实测（1344×768，5.17 s）：2 步冷 64.57 / 热 47.01 s；4 步冷 78.56 s。与作者宣称 47 s 吻合。
- 一次误判：初测 ref2va + pi-H3 "角色没锁住" → 复查发现是**我接线错了**（conditioning 用了 ImageToVideo，没有参考图入口），不是适配器不兼容。改用 `easy MiniMaxH3ReferenceToVideoBridge` 节点后重测：**2 步热 47.04 s，角色锁住，画质清晰**。
- EP01 镜一同镜对比（480×864，8 秒，同 seed，3 参考图）：8 步 205.6 s / 4 步 70.7 s / 2 步冷 51.9 s / 热 24.6 s。
- 画质结论：2 步/4 步在 3.2 s 快速挥手帧都糊成粉色拖影，4 步救不了；**动作镜保留 8 步，文戏/慢镜头用 2 步**。

### 阶段 13：分镜审查页接入两个按钮（12-03 01:04）

- 新增「R9700 全渲正8步」「R9700 全渲小样2步」，跟随 9700 480P/768P 联动，旧「9700 全镜渲染」不动。
- 改动：生产容器装 piFlow 节点包（24M，docker cp）；新建 `workflows/MiniMax_H3_piH3_2step_r2v_amd9700.json`（21 节点）；`workflow-specs.js` 加 spec；`config.json` 加机器 `amd9700-pih3-2step`；`ShotsPage.jsx` 加按钮 + 分辨率联动。
- 端到端验证（生产 8188 真实提交）：2 步 480×864 → **43.93 s** 出片成功。
- 注意：系统分镜渲染的分辨率换算是 480P=544×960、768P=736×1312，与手动测试的 480×864 不同。

### 阶段 14：GPU 卡死排障 → 真凶是 ulimit（12-03 15:00–16:10）

- 事故：用户提交 9700 + 5070 渲染后全停。查 9700：容器 `comfy-wow` Exited(139)，内核日志 `amdgpu sq_intr: error` → `MES failed to respond` → `device wedged, but recovered through reset` → 显卡计算队列超时被驱动强制重置。
- 第一次误判：怀疑测试镜像 + 双 ROCm 库混搭；换回正式镜像后 2 步仍卡死。
- 第二次误判：做对照实验，临时容器关 MIOpen 后 2 步正常（63.62 s），**坐实"MIOpen 与 2 步冲突"**。用户质疑"你确定？"→ 承认该实验把 MIOpen 和 ulimit 两个变量绑一起改了，归因不成立。
- **四组交叉实验（一次只改一个变量）**：

  | 2 步实验 | MIOpen | ulimit | 结果 |
  | --- | --- | --- | --- |
  | 生产默认 | 开 | 1024 | ❌ 卡死（GPU Hang） |
  | 临时 A | 关 | 65536 | ✅ 63.62 s |
  | 临时 B | 开 | 65536 | ✅ 45.67 s |
  | 8 步生产 | 开 | 1024 | ✅ 204.24 s |

- **最终结论：MIOpen 无辜；真凶 = 文件句柄上限 `ulimit -n=1024` 太低**。2 步 pi-H3 加载阶段打开文件过多 → GPU 计算队列超时 Hang；8 步负载模式不同，未触发。
- 教训：对照实验必须一次只改一个变量。

### 阶段 15：修复落地 + 双验证（12-03 16:12–16:17）

- 脚本 `restart_comfy_official_ulimit_20261203.sh`：基于已验证脚本，**唯一改动 = 加 `--ulimit nofile=65536:65536`**，其余镜像/env/挂载/参数全不动，MIOpen 仍开。
- 执行前队列 0/0，备份原配置 `comfy-wow-inspect-before-ulimit-20261203.json`，`docker stop → rm → run`，HTTP 200。
- 确认：`HostConfig.Ulimits=[{"Name":"nofile","Hard":65536,"Soft":65536}]`。
- **验证结果：2 步 46.03 s ✅（此前生产上必卡死）；8 步 206.11 s ✅（与基准 204.24/205.61 一致，无退化）**。本次验证期间 kern.log 无新增 GPU 报错。
- 产物：`verify_final_ulimit_2step.mp4` / `verify_final_ulimit_8step.mp4`。
- 收尾：删除旧脚本（工作区 + 9700），写中文备忘录 `9700重建备忘录.md`，项目长期记忆固化"重建必用 ulimit 版脚本"。

### 阶段 16：4 步 Turbo 档真正落地并上线前端（12-07）

12-03 的 4 步只在 480×864 下试过，且当时判定"4 步也糊"。12-07 在 **768P** 下重测，结论要更正。

**四次实测（同镜 EP01 镜一 / 3 参考图 / 8 秒 192 帧）**：

| # | 提词 | 分辨率 | 步数 | 耗时 |
|---|---|---|---|---|
| 1 | 老台词（"你敢动我"） | 480×864 | 4 | 70.0 s（冷态） |
| 2 | **正式稿** | 480×864 | 4 | **55.0 s**（热态） |
| 3 | 正式稿 + 暗调修正 | **768×1376** | 4 | **175.0 s** |
| 4 | 正式稿 + 暗调修正 | 768×1376 | 8 | **720.1 s** |

**4 步比 8 步快 4.1×**，比 2 步档慢约 2~3 倍。

**★ 更正「4 步也糊」这个结论**：12-03 记的是"3.2 s 快速挥手帧糊成粉色拖影，4 步救不了"。本次 768P 复测，**糊没有复现**。768P 下 4 步的问题变成另一种：

| | 8 步（720 s） | 4 步（175 s） |
|---|---|---|
| 1 s | 手已挥到脸侧 | **手才刚抬到脸侧** |
| 3 s | 扣腕完成、反打对视 | **仍在说话** |
| 4 s | 暗部沉、眼神光在 | 扣腕勉强到位 |

- **静态画质两者基本无差**，4 步脸部光影层次甚至略强（暖金主光更集中）。
- **动态动作 4 步会"来不及做"**：掌掴命中始终没抓到，扣腕拖到 4 秒。
- 方法论：**"糊"（单帧锐度/拖影）和"没做完"（动作是否在时间窗内完成）是两个不同问题**，必须分开判断。12-03 那次是 480P 低分辨率运动模糊，这次是 768P 下的采样步数不足。

**分工结论**：4 步＝对话/情绪特写/慢速运镜；8 步＝掌掴/打斗/奔跑/快速转身。

**前端上线**（12-07 21:05，用户指令"分镜审查 9700全渲小样2步 右边 增加 9700全渲小4步，要受那个 9700 768P 影响分辨率"）：改了 4 个文件（新建 4 步工作流 JSON / `workflow-specs.js` 加 spec / `config.json` 加机器 / `ShotsPage.jsx` 加按钮），分辨率经 `videoSizeFor()` 注入，**768P→1344×768、480P→928×512**，与 2 步档同路径。详见 `R9700调试汇总_1205-1207.md` 第五节。

### 阶段 17：正式提词的暗调口径纠错（12-07，重要）

用户一句「这个提词不是之前的，角色没有那么黑」暴露了一个持续存在久的错误。

- **根因**：正式提词稿 §0 明写「暗调、高对比、暖金怀旧」「**藏比亮高级**，以压暗取胜」「轻微欠曝 −0.3~−0.7EV」「人物常置于半明半暗处」「黑柔滤镜」，但我翻译成英文时**全丢了**，还写上与之矛盾的 `cool fair skin` + `Soft diffused glamour lighting, no visible skin pores` → 角色被画白、脸上没光影层次。
- **修正**：按 §0 原文逐条重写（`/tmp/prompt_dark.txt`，2802 字符）：Blossoms Shanghai style 暗调高对比、整体欠曝 0.5 档、暗部微青不死黑、人物大面积陷阴影、一侧脸颊 Rembrandt 三角亮区另一侧深阴影、弱化正面辅光、黑柔滤镜胶片颗粒。台词仍用正式稿。
- **效果**：抽帧确认脸明显变暗、半明半暗、暖金轮廓光，与 12-04 用户认可那版一致。768P 下 4 步画质保持。
- **教训**：正式提词稿 §0 是唯一影像基准，英文翻译必须逐条写足，不能用美容提词覆盖。三个提词文件里 `official_slap_prompt*.txt`（偏白）与 `ep01_prompt.txt`（老台词，12-04 已被用户否定）都**废弃**。

### 阶段 18：768P 速度基准归因更正（12-07）

早上曾误判"提速 24.5% 没生效"。**复查后是错的**：

- 生产批次实测（8 步、fps24、ref_image_size=1k 全同）：14s/5图=1856s、13s/4图=1633s、12s/3图=1432s、10s/4图=1084s、8s/4图=744s、5s/3图=335s。耗时几乎完全由 **秒数 × 参考图张数** 决定。
- 206 秒那个基准是 **5 秒 + 3 图 + 480P**，跟这批 **10~14 秒 + 4~5 图 + 768P** 根本不是同一个任务，**没有可比性**。
- 三变量叠加：分辨率 2.6 倍像素 × 时长 2~3 倍帧 × 参考图 3→4~5 张 ≈ 5 倍 → 206 s 变 1084/1856 s 完全吻合。
- **铁律**：判断渲染速度必须先 `ffprobe` 核真实输出像素，不能读工作流 JSON 里的 width/height（会被 resolution 标签覆盖；实测真 768P 是 1376×768，不是 JSON 里写的值）。
- 与本机 5070Ti 同条件对比：**9700 慢约 2.0~2.4 倍**（不是老记录的 5-7 倍，那是 480P 时代数据）。本机 5070Ti 跑 768P 的 13~14 秒镜头也要 12~13 分钟——"长镜头慢"是 768P 共性。

### 阶段 19：Paiton 原生引擎调研（12-07，方向性发现）

**Vpoile1 的独立程序有正式名字：Paiton**（`Eliovp-BV/paiton-vllm-plugin`）。
**本文全部结论已按官方 GitHub 仓库原文重新核对**（本地副本在 `paiton_official/`），并据此更正三条早期误判。

- **更正 1**："接不了现有 ComfyUI 工作流/前端按钮" —— **错**。v1.2 有官方 ComfyUI 节点 `MiniMax H3 Ref2VA (Paiton server)`（源码 `native/comfyui/paiton_h3v_client/__init__.py`），ComfyUI 可以只当遥控器（实际计算在独立 server 容器里，源码 docstring 明写 "No model code runs inside ComfyUI"）。
- **更正 2**："v1.2 权重就是 Comfy-Org 原版，9700 已有 10/12 个 sha256 全对" —— **完全错**。官方有**两套独立权重体系**：
  - **v1.1.0**（ComfyUI 内跑）：`models/MiniMax-H3/checkpoints.lock.json`，Comfy-Org 原版 `.safetensors`，9700 已有 10/12 个 sha256 全对，**只缺 12.5 GB 的 w4a8 底模**；
  - **v1.2**（原生 runner）：`models/MiniMax-H3/native/checkpoints.lock.json`，`EliovpAI/MiniMax-H3-FP8-Paiton-RDNA4` 的**自打包 `.bin`**，63 个文件、Turbo4 首次下载 **50.91 GB**，**9700 上一个都没有**（连 audio VAE 的 sha256 都与现有 `.safetensors` 不同）。
  - 错因：当时只读了 `models/` 下那个 lock，没发现还有 `native/` 下另一个。
- **更正 3**："官方 README 说 50.9 GB 是含两套 preset 的口径" —— **说反了**。原文 `50.9 GB for Turbo4, 20.5 GB more for Turbo8`，50.9 GB 就是单 turbo4。
- v1.2 速度（官方实测，单 R9700）：864×480 1图 30.4 s、3图 33.4 s、9图 44.3 s、**1344×768 9图 114.1 s**；**参考图编码只要 0.6 s**（旧路线大头被砍掉，采样才是大头）。
- 1 参考图时 latent **逐位相同**（max_abs_diff 0.0）；9 参考图时布局会变（CLIP-I 0.842）。
- 限制：768p 最长 9.4 秒（token 上限 ~82,000）、不支持纯音频参考、GPU 独占、宿主内存需 ≥41 GB（9700 available 37 GB，会退磁盘流式 +2 s）、**镜像不能自建**（`artifacts/` 不公开）。

完整调研见 `Paiton独立引擎调研_1207.md`（含官方文件对照表、源码实测、三条自我纠错）。

---

## 四、最终生产配置（别乱动）

- 容器：`comfy-wow`，镜像 `paiton-minimax-h3:local-v1.4.0-miopen`
- `COMFYUI_ENABLE_MIOPEN=1`（别关）
- `--ulimit nofile=65536:65536`（必须，否则 2 步卡死）
- `LD_LIBRARY_PATH` 含 `/opt/rocm/core-10.2/...` **和** `/opt/rocm/core-7.14/...`（删 10.2 会启动卡死）
- `PAITON_GPU_ARCH=gfx1201`、`--use-flash-attention`
- ComfyUI 0.47.0（12-03 记录 0.45.6，12-07 已再升级）+ torch 2.12+rocm7.14 + flash-attn 2.8.4（生产那个 .so 是容器内源码编译产物，166 MB）
- 8 步工作流：`MiniMax_H3_Easy_r2v_amd9700_novoice.json`（含节点 9001 H3BundleAccel，无 SageAttention）
- 2 步工作流：`MiniMax_H3_piH3_2step_r2v_amd9700.json`（21 节点，piFlow + DWD）
- **4 步工作流（12-07 新增）**：`MiniMax_H3_piH3_4step_r2v_amd9700.json`（21 节点，适配器 `pi_h3_4step_dwd_adapter_int8_convrot`，steps=4 / max_raw_t=0.96）
- Studio 服务：端口 4600，`start-studio-prod.bat`（默认不重建，要 `--builder`）；**用 Bash 起 node 并清代理**（见踩坑表）

**重建容器必须用** `restart_comfy_official_ulimit_20261203.sh`，且先确认 `/queue` 的 running/pending 都为 0。

---

## 五、踩坑速查

| 坑 | 现象 | 解法 |
| --- | --- | --- |
| ComfyUI 缓存假象 | 同参重复提交返回 1.25 s | 看日志 `Prompt executed in X seconds` 才是真值 |
| 125B / ComfyUI 单卡互斥 | 125B 引擎 alloc 失败退出 | 起 125B 前先停 ComfyUI，确认显存≈0.05G |
| 测新版忘停生产 | 生产 OOM unloading models | 测新版先停生产，测完立刻删测试容器 |
| `PYTHONPATH` 遮蔽 | 装了新包但 import 仍是旧的 | 把新包路径放最前，或改名旧目录 |
| `docker cp` 目录嵌套 | 变成 `comfy-0.45/` | 手动 mv 调整 |
| 9700 直连 GitHub/AMD 源极慢 | clone/pip 卡死 | 本机走代理 `127.0.0.1:7890` 下载再 scp |
| curl 直连 codeload 截断 | 坏包 | `gzip -t` 必查 |
| 测试容器 ulimit 1024 | `Too many open files` / GPU Hang | 加 `--ulimit nofile=65536:65536` |
| **★★ 测试容器与生产容器同时占显存推理** | 生产容器 OOM → GPU Hang → Exited 139 崩溃 | A/B 全程用独立测试容器；务必先 `docker stop` 测试容器、确认显存释放，才可向生产提交任务。绝不同时跑 |
| 脚本 CRLF | bash 报 `-e: 未找到命令` | 转 LF |
| ref2va 参考图没锁住 | 角色乱变 | 用 `easy MiniMaxH3ReferenceToVideoBridge`，不是 ImageToVideo |
| 2 步小样糊手 | 快速挥手粉色拖影 | 4 步也救不了，是 480P 运动模糊；动作镜用 8 步 |
| MIOPEN 对 SD/FLUX 可能有害 | 出图从 0.9 s 变 85 s | 若这台机器跑 SD/FLUX 异常慢，第一时间关 MIOPEN |
| **★ 正式提词暗调丢失** | 角色被画白、脸上没光影层次 | 正式提词稿 §0 是唯一影像基准；英文翻译必须逐条写足「暗调/欠曝/半明半暗/黑柔」，**不要用 `soft diffused glamour / no pores` 这类美容提词覆盖** |
| **★ 用工作流 JSON 的 width/height 判断分辨率** | 真 768P 是 1376×768，但 JSON 里写的是另一个值 | 必须 `ffprobe` 核真实输出像素（resolution 标签会覆盖 JSON 字段） |
| **★ 拿不同条件的任务比速度** | "提速 24.5% 没生效"（误判） | 206 s 基准是 5 秒+3图+480P；生产批次是 10~14 秒+4~5图+768P，**不可比** |
| **★ "糊"与"没做完"混为一谈** | 误判 4 步画质 | 糊看单帧锐度/拖影，没做完看动作是否在时间窗内完成（768P 4 步是后者） |
| **`next build` 覆盖 `.next` 导致白屏** | 旧 chunk 400、新 chunk 404 | 构建后立刻把旧 chunk 从备份回填到 `.next/static/chunks/`，再重启服务 |
| **PowerShell 代理变量冲突** | `Start-Process` / `Get-ChildItem Env:` 报「已添加项 HTTPS_PROXY / https_proxy」 | 用 Bash 起 node 并 `unset HTTP_PROXY HTTPS_PROXY http_proxy https_proxy ALL_PROXY all_proxy` |
| **`npx next build` 失败** | "Could not determine Node.js install directory" | 改 `node node_modules/next/dist/bin/next build`；**别改 HOME/USERPROFILE**（沙箱里会破坏 node 定位） |
| **`next build` 退出码非零** | 退出码报错但产物其实完整 | 看 `.next/BUILD_ID`、`required-server-files.json`、`routes-manifest.json` 是否齐全，别只看退出码 |

---

## 六、一句话总结

> 这两天真正把 8 步正式档从 273 秒压到 206 秒（−24.5%）的，只有三件事：**升级 ComfyUI 0.45.6（−11 s）、RDNA4-Accel 的 TE BF16（−11 s）、打开 MIOpen（−36.5 s）**；flash-attention 本来就开着，它一个人就值 100 秒。
> ROCm 10.2、换 torch、重编 flash-attn、换 SageAttention、升驱动——全都试过，全是零收益或负收益，已明确放弃。
> 今天还根治了 2 步卡死（真凶是文件句柄上限 1024，不是 MIOpen），2 步小样现在能稳定 46 秒出片。

---

## 七、12-07 补充总结

> **4 步档在 768P 下是真能用的**：768×1376 / 8 秒 / 3 参考图，**175 秒出片**，比 8 步的 720 秒**快 4.1×**，而且**静态画质（脸部光影）与 8 步基本无差甚至略强**。它的短板只在动态——掌掴这种"一瞬"动作会抓不到。
> **所以分工确定了：动作大的用 8 步，对话/情绪/慢镜用 4 步**。前端已加「R9700 全渲小样4步」按钮，分辨率跟随「9700 768P」。
>
> **另一个更值钱的发现**：正式提词稿 §0 的「暗调 / 欠曝 / 半明半暗 / 黑柔」在之前的英文翻译里全丢了，还写上了矛盾的美容提词，导致角色被画白、脸上没光影层次。按 §0 原文重写后完全解决——**这比任何引擎优化都更能提升成片质感**。
>
> **未来的方向**：**Paiton**（Vpoile1 的独立程序，Eliovp 出品）——纯 HIP 原生 runner，768P 9 参考图 114 秒、参考图编码只要 0.6 秒、1 图时 latent 与 BF16 逐位相同，**有官方 ComfyUI 节点**不是"推倒重来"。9700 上已装 v1.1.0（只差 12.5 GB）；v1.2 原生 runner 需要另下 50.91 GB 权重 + 独占 GPU，且 768p 最长 9.4 秒，得实测才知道能不能替掉现有链路。


---

## 八、12-11 补充：CK Attention A/B 实测（AMD 12-09 官方加速验证）

### 缘起
AMD 12-09 官方博客（测试编号 RPW-567）：同一张 R9700、硬件不动，只把 ComfyUI 0.37 → 0.44.2 并启用新加速（AMD ComfyKitchen Attention），MiniMax H3 出片从 5:20 降到 2:54。核实为真实数据，但含两个变量：
1. **INT8 矩阵乘法优化**（0.44.2 起自带）——我们已是 0.47.0，早就有；
2. **`--use-ck-attention` 启动参数**——我们生产用的是 `--use-flash-attention`，从未试过 CK。这是唯一可能的新增益点。

### A/B 方法（独立测试容器，不动生产）
- 起测试容器 `comfy-ck-test`（端口 8189），挂载照抄生产 + 加 `--use-ck-attention`；生产 `comfy-wow` 全程不重启、不改参数。
- 同一基准工作流 `/home/si/verify_solattn_prompt.json`（480×864、8 秒 192 帧、8 步、同 seed 同提词同参考图）。
- 两个变体：
  - **纯 CK 版**：删除 BlockSparseAttention 节点（Sol），model 回直连 → `wf_ck_pure.json`
  - **CK+Sol 版**：保留稀疏节点 → `wf_ck_plus_sol.json`
- 三个坑：① 测试容器必须挂 `-v /home/si/h3/paiton-h3-data/models:/opt/extra-models:ro`（漏挂 → 校验失败）；② 设备直通用 `--device /dev/kfd` + `--device /dev/dri`，不是 `--gpus all`；③ 测试容器 kitchen 0.2.41（生产 0.2.43），LoRA 有 shape 报错但不影响出片。

### 实测结果
| 配置 | 分辨率 | 耗时 | ComfyUI 自报 | 画质 |
| --- | --- | --- | --- | --- |
| 生产 flash-attn + Sol（历史基准） | **768×1376（768P）** | 290 s | — | 正常 |
| CK 纯版（无 Sol） | **480×864（480P）** | ~154 s | 147.92 s（14.35 s/it） | 正常，无崩坏 |
| **CK Attention + Sol（叠加）** | **480×864（480P）** | **~120 s** | **114.32 s（11.45 s/it）** | 正常，五官/纹理/光影完整 |

> **⚠️ 口径更正（12-11 21:40）**：上表生产基准 290 s 是 **768P**，而两次 CK 实测是 **480P**，**尺寸不同，跨行倍数不成立**。最初写的「CK+Sol 比生产快 2.4×」是错误对比，已作废。
> 真正同尺寸可比的是 CK 两行之间：**CK+Sol（120 s）比 CK 纯版（154 s）快约 22%**——这是 Sol 稀疏注意力叠加在 CK 后端上的真实收益。CK 方案在 768P 正式档上的速度尚未实测。

- 两次均真跑满 8 步采样，非"闪退式侥幸"。**同尺寸（480P）下 CK+Sol 比 CK 纯版快约 22%**，证明 Sol 稀疏注意力能叠加在 CK 后端上；跨尺寸（对比 768P 生产）的倍数不成立，已作废。
- 视频文件 CK 版比 Sol 版小 1/3，抽帧比对画质无损失，属编码效率差异。
- 成品：`CKATTN_test_480P.mp4`、`CKATTN_plus_Sol_480P.mp4`、`Sol_baseline_480P.mp4`（本地工作区）。

### ★★ 事故：生产容器 GPU Hang 崩溃（Exited 139）
- **根因**：为做"生产同条件对照"，在测试容器仍占显存时向生产容器提交任务 → 两容器同时抢显存 → OOM（`VRAM Allocation failed`）→ GPU Hang → Python Aborted/Segfault。生产日志 `HW Exception ... reason: GPU Hang`。
- **恢复**：确认测试容器队列空 → `docker stop comfy-ck-test`；生产容器已死、队列自然空 → 用照抄 `restart_comfy_official_ulimit_20261203.sh` 的 docker run 命令重建（跳过开头查 8188 队列那步，容器挂了查不到会卡住）。
  - 小坑：脚本 `set -e` + curl 探测失败会提前退出，但容器其实已创建成功，重跑健康轮询即可。
  - 恢复验证：8188 HTTP 200、ulimit 65536、nofile 65536:65536、custom_nodes 全加载、队列空、`--use-flash-attention` 保留。
- **铁律**：A/B 测试容器与生产容器绝不能同时持有显存/同时推理。测试容器占用期间禁止向生产提交任何任务。

### 结论落地
- **生产未改**：仍是 flash-attn + Sol（768P 正式档约 290 s）。CK+Sol 的 120 s 是 **480P 测试容器实测**，768P 正式档未验证。若要上线，需把生产启动参数改成 `--use-ck-attention` 并重启，再用 768P 同条件复测确认收益——待用户决定。
