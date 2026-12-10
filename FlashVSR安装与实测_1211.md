# FlashVSR+ 安装与实测说明（2026-12-11）

> 机器：9700（R9700 / gfx1201，ROCm，PyTorch 2.12，ComfyUI 0.47.0）
> 容器：`comfy-wow`（192.168.1.241:8188），持久化目录 `/data` = 宿主机 `/home/si/comfy-wow`
> 结论先行：**节点装好、模型下好、跑通实测、成品视频已出，此项工作全部完成（任务 #34 已标记完成）。base 模型未下载，按需再下。**

---

## 一、做了什么（已完成）

### 1. 节点安装
- 仓库：`DeeH0pe/deeh0pe-flashvsr-plus`，commit `afb38bf`（Apache-2.0，全新小仓库、暂无案例）。
- 安装位置：`/data/custom_nodes/deeh0pe-flashvsr-plus`（= 宿主机 `/home/si/comfy-wow/custom_nodes/`）。
  - **关键点**：必须放这里；`/opt/comfyui/custom_nodes/` 不是 ComfyUI 的实际加载路径，第一次放错位置导致节点不加载。
- 依赖极简：只要 `huggingface_hub`（容器已有 1.30.0），**不动** torch / triton / comfy-kitchen 等核心环境。
- 重启验证：`FlashVSRPlusLoader`、`FlashVSRPlusUpscale` 两个节点注册成功，无 import 报错；`ulimit 65536`、`COMFYUI_ENABLE_MIOPEN=1`、`LD_LIBRARY_PATH`（10.2 + 7.14 双路径）全部保留，生产环境零改动。

### 2. 模型下载（turbo 档）
位置 `/data/models/FlashVSR_Plus/`：

| 文件 | 大小 | 说明 |
|---|---:|---|
| `TCDecoder.ckpt` | 189 MB (181M) | 解码器，通用 |
| `turbo/lq_proj_in.safetensors` | 1.15 G | turbo 专用 |
| `turbo/dit.safetensors` | 5.68 G (5.3G) | turbo 主模型 |
| **合计** | **约 6.6 G** | 已核对与官方字节数一致 |

- HuggingFace 直连不通（容器与宿主机都返回 000）；`hf_hub_download` 在镜像上 HEAD 失败。
- 解决：走 `hf-mirror.com/resolve/main/` 直链，用 `curl -L -C -` 下载/断点续传。`dit.safetensors` 曾中断，续传补齐后核对大小无误。

### 3. 显存腾空（本次实测的前置条件）
- 之前显存被主机进程 `strata-vision-h` + `strata`（Qwen 视觉服务，占 33.4G / 34.2G）占满，非容器进程，一直没跑成。
- 本次经用户明确授权，用官方命令优雅退出：
  ```
  ssh chy-9700 "~/.local/bin/strata runtime stop --profile launch-l9700-official-64k --wait 60"
  ```
  - 注：`strata-app --quit` 只管图形界面，对后台 runtime 无效；`runtime stop` 必须带 `--profile`。
- 验证：strata 进程全清，显存占用 **33.4G → 146MB**（总量 34.2G），ComfyUI 容器照常运行。

### 4. 实测（成功，成品为证）
- 素材：EP01 掌掴片段 `SLAP_sol_00001_.mp4`，768×1376 / 24fps / 192帧 / 8秒 / 3.8M。
  - 先把文件从 `output/video/` 复制到 `input/`，LoadVideo 节点才能识别（API 里 file options 原本为空）。
- 工作流（API `/prompt` 直提，6 节点）：
  ```
  LoadVideo → GetVideoComponents → FlashVSRPlusLoader(mode=turbo, weights=bf16, implementation=auto)
            → FlashVSRPlusUpscale(scale=2, temporal_compression=4, color_correction=on,
                                  dit_tiled=off, vae_tiled=on 128/24)
            → CreateVideo → SaveVideo
  ```
- **结果**：
  - prompt_id `baef0dcc-2ff7-447f-8784-0d04ecda16b1`，status = **success**。
  - 输出 `FlashVSR_SLAP_turbo_00001_.mp4`：**1536×2752 / 24fps / 192帧 / 8秒 / 18M**（2× 超分）。
  - 耗时约 **7 分钟**（07:40 → 07:47）；日志确认走 Triton sparse attention（auto 自动选 own），DiT staged 3254MB，**无 OOM、无报错**。
  - 本地副本：`FlashVSR_SLAP_turbo_2x.mp4`（已拉取、可预览）。
- 注意：示例工作流默认 `mode=base`，但我们只下了 turbo 模型，**必须改成 turbo**，否则会因缺模型失败。

---

## 二、base 模式：未下载（按需再下）

### base 和 turbo 的区别

| 对比 | turbo（已装、已测） | base（未下载） |
|---|---|---|
| 处理方式 | 只让少数关键层看完整时间窗口，其余层只看附近几帧 | 每一层都看完整时间窗口 |
| 时间窗口 | 40 帧 | 90 帧（大动作画面更不容易糊） |
| 速度 | 快（8秒片 2× 约 7 分钟） | 明显更慢 |
| 显存 / 内存 | 较省 | 稍多 |
| 模型文件 | 已下载（约 6.6G） | 需另下一套 |

一句话：**追求速度用 turbo（当前可用）；画面动作大、要更稳更清晰，才值得下 base 再跑一次对比。**

### base 需要补的文件（目录结构）
```
/data/models/FlashVSR_Plus/
├── turbo/   dit.safetensors, lq_proj_in.safetensors   ← 已有
├── base/    dit.safetensors, lq_proj_in.safetensors   ← 未下载，约 6.8G
└── TCDecoder.ckpt                                     ← 已有（与 turbo 共用）
```

### 如果之后要下 base
- 下载源：`ruchangyao/FlashVSR_plus`（走 `hf-mirror.com/resolve/main/base/` 直链，`curl -L -C -`）。
- 节点里把 Loader 的 `mode` 从 `turbo` 改成 `base` 即可，节点/环境都不用动。
- 可选：跑一次 bf16 后可用 `convert_int8.py base` 转 int8 权重，再省约 1.4G 显存。

---

## 三、回退方式（如需卸载）
- 删节点：`/home/si/comfy-wow/custom_nodes/deeh0pe-flashvsr-plus`
- 删模型：`/home/si/comfy-wow/models/FlashVSR_Plus/`
- 核心环境（torch / triton / comfy-kitchen / ulimit / MIOpen / LD_LIBRARY_PATH）完全没碰，无需还原。

---

## 四、当前现场状态
- ComfyUI `comfy-wow` 正常运行，队列空（running=0 / pending=0）。
- strata 已退出（显存已腾空）；注意它是开机自启服务（systemd user `strata-autostart.service`），**重启 9700 后会自动再起**，若要长期让位给 ComfyUI 需禁用该服务（本次未做）。
- 所有相关任务（#31 HyperFlow、#33 实测对比、#34 FlashVSR 安装）均已标记完成。
