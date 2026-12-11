# 本项目定制清单（local/custom 分支）

> 上游 `SwotAtmk/infinite-creation` 每次更新，把更新合并进 `local/custom` 即可重放本层定制。
> 冲突只可能出现在下面列出的文件里——其它地方上游随便改都不用管。
> **最近一次更新：2026-12-11（Tela 按钮切到官网 NVFP4 模型），自检 20/20 通过。**

---

## 机制

| 项 | 值 |
|---|---|
| 定制分支 | `local/custom`（本地独有 14 个 commit，最新 `3165449`） |
| 上游地址 | `origin/main` = github.com/SwotAtmk/infinite-creation（直连需代理 `127.0.0.1:7890`） |
| 上游镜像 | `gitcode/main`（GitHub 直连不稳时的备用拉取源） |
| 同步方式 | `git fetch origin main` → `git merge origin/main`（2026-12-10 起改用 merge，旧版用 rebase） |
| 自动备份 | `scripts/backup-db.js` → `data/ic.db.before-sync-<时间戳>`（VACUUM INTO，服务在跑也能备份） |
| 定制自检 | `scripts/check-custom-features.js` → **20 项**关键词/文件检查 |
| 一键同步脚本 | `sync-upstream.bat`（rebase 版，历史保留；现推荐手动 merge，见下） |

**本地独有 commit（相对 origin/main，共 14 个）**，按功能分组：

| 分组 | commit | 内容 |
|---|---|---|
| 定制层骨架 | `9d03dde` `d0b56db` | H3直出 / 9700双机 / 分镜进度 / 9700分辨率UI |
| 同步工具链 | `e04b765` `b710d63` | 备份/自检/bat + 定制清单 |
| 启动脚本修复 | `ef24416` `9af63d3` | 中文注释解析 / build-preload 修 EPERM |
| 迁移补丁 | `751c0ac` `db00206` | 补回 ScrollEdges / 自检加 import 可解析扫描 |
| 提词质量约束 | `5e2f830` `f57e88f` | H3参考图正文内联+场景色调锁 / 堆 OOM 视觉投喂缩图 |
| UI 修复 | `fa0ab9e` | 统一分辨率切换按钮命名 |
| **Tela 加速** | `739bb43` | Tela机器 + 两个渲染按钮 + 本地工作流 |
| 同步 | `3165449` | 合并上游 3D导演台等 13 个提交（唯一冲突：启动脚本注释，保留本地英文） |

**推荐同步步骤**（2026-12-10 实战版，比一键脚本更稳）：

1. **备份**：`node scripts/backup-db.js` + 备份 `config.json`
2. **保住未提交改动**：`git add -A && git commit`（别让工作区脏着合并）
3. **拉上游**：`git -c http.proxy=http://127.0.0.1:7890 -c https.proxy=http://127.0.0.1:7890 fetch origin main`
4. **对比**：`git log --oneline --left-right HEAD...origin/main`（看清楚谁多谁少）
5. **合并**：`git merge origin/main --no-edit`，冲突时两边都要（保留本地定制）
6. **装依赖**：上游加了新包（如 3D导演台的 `three`）就 `pnpm install --frozen-lockfile`
7. **自检**：`node scripts/check-custom-features.js` → 全 `[OK]`
8. **重建重启**：停服 → 生产构建（见下）→ 用 WORK 日常入口起单实例

---

## 定制功能清单（20 项自检）

### 后端 · lib/

| # | 功能 | 文件 | 依赖什么 | 冲突风险 |
|---|---|---|---|---|
| 1 | **9700 PROD2 工作流档** | `lib/core/workflow-specs.js` | `DEFAULT_SPECS` 数组尾部；`MiniMax_H3_FAST_timeline_r2v_amd9700.json` | 低（纯新增对象） |
| 2 | **9700 无音色档** | `lib/core/workflow-specs.js` | 同上 + `MiniMax_H3_Easy_r2v_amd9700_novoice.json` | 低 |
| 3 | **9700 工作流模板引用** | `lib/core/workflow-specs.js` | 上面两个档引用的 JSON 文件名 | 低 |
| 4 | **模型名前缀兜底** | `lib/core/comfyui.js` | `uploadToInput` 附近；`MODEL_NAME_FIELDS` 常量 | 低 |
| 5 | **禁音效指引** | `lib/agent/agent-loop.js` | `ctx.cfg.generation.h3NoSoundCueInPrompt` 配置开关 | 低 |
| 6 | **场景色调锁参考图** | `lib/agent/agent-loop.js` + `lib/agent/tools.js` | 提词规范段 | 中（两处都要改） |
| 7 | **H3 原生直出声音** | `lib/agent/tools.js` | `<d>[Chinese] …</d>` 语言标签规范 | 中 |
| 8 | **双机分流参数** | `lib/agent/job-runner.js` + `app/api/projects/[id]/shots/[sid]/regenerate/route.js` | `machine` 参数贯穿链 | 低 |
| 9 | **图片尺寸探测** | `lib/agent/tools.js` | `probeImageSize` 函数 | 低 |
| 10 | **BEATS 段新格式解析** | `lib/agent/tools.js` | `toFirstFramePrompt` / `rewritePromptWithFeedback` | 中（上游改提词解析时易撞） |
| 11 | **堆 OOM 修复** | `lib/core/image-shrink.js` + `lib/core/utils.js` | 视觉投喂图 ffmpeg 缩图 base64 | 低 |
| 12 | **Node 诊断工具** | `server.js` | `/api/debug/mem`、`/api/debug/heap-snapshot`、`logs/memory-watch.jsonl` | 低 |

### 前端 · app/studio/

| # | 功能 | 文件 | 依赖什么 | 冲突风险 |
|---|---|---|---|---|
| 13 | **9700 独立分辨率 UI** | `app/studio/pages/ShotsPage.jsx` | `localStorage` 键 `res9700Key`；后端分辨率快照 | 中 |
| 14 | **分镜生成进度条** | `app/studio/pages/ChaptersPage.jsx` | `storyboardJobPercent` | 中 |
| 15 | **渲染机器徽章** | `app/studio/components/TaskDrawer.jsx` | `MACHINE_LABEL`，前缀识别 `String(machine).startsWith('amd9700')` | 低 |
| 16 | **硬件适配面板** | `app/studio/pages/SettingsPage.jsx` | `active === 'hardware'` Section | **高**（上游删过这整段，冲突选本地） |
| 17 | **本地组件 ScrollEdges** | `app/studio/components/ScrollEdges.jsx` | 分镜页上下箭头，上游迁移时漏带，已补回 | 低 |
| 18 | **import 可解析自检** | `scripts/check-custom-features.js` | 扫 `app/studio` 全部相对 import | 低 |

### 独有概念：多机管理（上游完全没有）

- `lib/core/config.js` 的 `machines: [...]`，当前 **7 台**：

| id | 名称 | 工作流 |
|---|---|---|
| `local` | 本机 5070Ti | 默认 |
| `local-tela` | **本机 5070Ti · Tela加速（1.9x）** | `custom_ic-tela加速-5070ti` |
| `amd9700` | 9700 R9700 | `minimax_h3_r2v_amd9700` |
| `amd9700-prod2` | 9700 PROD2 正式档 | `minimax_h3_r2v_novoice_amd9700` |
| `amd9700-pih3-2step` | R9700 小样2步 | `minimax_h3_pih3_2step_amd9700` |
| `amd9700-pih3-4step` | R9700 小样4步 | `minimax_h3_pih3_4step_amd9700` |
| `amd9700-sol` | R9700 正8步+Sol稀疏注意力 | `minimax_h3_r2v_sol_amd9700` |

- **上游把 hardware Section 整个删了**（改用 `WorkflowConfigPanel` 承载工作流配置）；同步冲突时**选本地侧**，不要丢。
- 配置文件 `config.json` 不进 git，改完另行备份（`config.json.bak_*`）。

### Tela 加速接入（2026-12-09/10 新增）

- 插件：`D:\Comfy-Desktop\ComfyUI-Installs\ComfyUI\ComfyUI\custom_nodes\ComfyUI-Mie-Tela-Easy`（本机 RTX 5070Ti，约 1.9 倍提速）
- 保留的本地补丁：`backend.py` / `latent_node.py` / `latent_worker.py`（修 release 清单兜底、worker exit 5 inline fallback）
- 自定义工作流必须带 `roles:` 包裹，否则 prompt/seed 注入失效
- 两个按钮（`ShotsPage.jsx`）：
  - 全镜审查页：`Tela 全镜渲染` → `renderAllShots('local-tela')`，分辨率跟随本机
  - 单镜：`TELA渲染` → `regen(s.id, true, true, 'local-tela', true)`，分辨率跟随「9700 768P」档（`follow9700`）
- 提词里 `CreateVideo` 必须接音频：`"audio": ["6", 1]`，否则成片无声
- 端到端验证产物：`VERIFY_Tela_00001_.mp4`（带音轨）

#### Tela 模型档位（2026-12-11 切换到 NVFP4）

- **当前 4600「Tela 加速」按钮用的模型**（`workflows/custom_ic-tela加速-5070ti.json` 节点 1）：
  - `ref2va_model` / `fl2va_model` = `minimax-h3-ref2va-nvfp4.safetensors`（官网 NVFP4 DiT，12.83G）
  - `text_encoder` = `qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors`（15G，原有）
  - `video_vae` = `minimax_h3_video_vae_int8_convrot.safetensors`（2.81G，12-11 新下）
  - `audio_vae` = `minimax_h3_audio_vae_fp32.safetensors`（原有）
- **关键坑**：NVFP4 DiT 必须配 **INT8 convrot video VAE**，配 fp16 VAE 会报 dtype 不匹配；text encoder 用 NVFP4-AWQ 版
- 官网模型下载源：`hf-mirror.com/sfumato-ai/MiniMax-H3-NVFP4`（DiT）、`hf-mirror.com/Comfy-Org/MiniMax-H3`（VAE），直连被墙走 hf-mirror
- **实测对比**（EP29 表白镜，同 4 图 / 同 seed / 同参数，跑两轮）：NVFP4 平均 86.2s vs 旧 INT8 94.1s，**只快约 8%**（官方 1.4–1.8 倍是 96G 满血卡数据，5070Ti 16G 受固定开销摊薄）
- NVFP4 真正价值：**显存友好**（DiT 44/50 块驻留 vs INT8 25/50），长镜头/高分辨率更稳不爆显存；短镜头提速不明显
- 切换是**热读**：工作流 JSON 每次提交从磁盘读（workflow-runner `loadSpecSource`），改完立即生效，无需重建/重启
- 备份：`workflows/custom_ic-tela加速-5070ti.json.bak_切NVFP4前_*`
- 切换前模型：`Minimax-h3_Singularity_ref2va_Pruned_v1.3_int8_0909.safetensors`（如需回退，把节点 1 两个模型名改回即可）

#### ★ 画质关键：必须挂匹配的 LoRA（2026-12-11 修复"手糊"）

- **根因**：官方示例的 `euler 6 步`是**配了加速 LoRA** 才画质的；我们之前 6 步**裸跑无 LoRA** → 手部/细节发糊。不是 Tela 的问题，也不是 NVFP4 的问题。
- **官方示例**：6 步 + 两个 LoRA（`turbo_v4_step600_ema_pruned_comfyui` + `MysticXXX_MMH3-V4`，branch 模式）——但那是给 hybrid int8 模型的，**跟 NVFP4 不兼容**（报 `adaln_proj names no linear of the model`）。
- **当前可用配置**（已验证出片，节点 40）：
  - `lora_name` = `Minimax_H3_Ref2v_Turbo_8step_v1.0_768p_comfyui_BF16.safetensors`
  - `strength` = 1.0，`mode` = `branch`
  - 主节点 2 的 `lora_stack` = `["40", 0]`
  - steps 保持 6（实测 6 步+LoRA 与 8 步+LoRA 画质接近，6 步更快，按官方默认）
- **验证**：同 seed 同镜头跑 6 步/8 步两版，抽帧对比均清晰；成片 480×864 带音轨。
- LoRA 名"`8step`"是训练预设名，实测配 6 步正常出片，不必强行改 8。
- 备份：`workflows/custom_ic-tela加速-5070ti.json.bak_加LoRA前_*`

---

## 上游架构变化（已处理）

| 时间 | 变化 | 影响 |
|---|---|---|
| 12-02 | Studio 从 Vite(4710) 迁到 Next.js；双端口 → 单端口 4600 | 旧 4610/4710 地址作废；`start-studio-prod.bat` 为入口 |
| 12-02 | 启动脚本依赖 `/api/health` HTTP 就绪探测 | 缺产物自动构建，缺 BUILD_ID 提前拦截 |
| 12-04 | Docker 适配单端口，移除 web 反代与 Vite 残留 | 不影响本机使用 |
| 12-04 | `set_storyboard` 顶层 chapter + 三级回退 | 分镜章节归属修复 |
| 11-02/03 | 生成记录改 Agent 聊天窗、音乐描述改写 | 新功能，随上游合入 |
| **12-10** | **3D导演台**（镜头段/运镜/时间轴/demo，入口 `/?mode=director`） | 新增依赖 `three@0.187.0`；不改定制层 |

---

## 环境 / 启动要点

- **生产构建**（改源码后必须重建，生产模式不热更新）：
  ```
  NODE_OPTIONS="--max-old-space-size=8192 --require E:/infinite-creation-author/scripts/build-preload/build-preload.cjs" HOME="E:/infinite-creation-author/.build-home" USERPROFILE="E:/infinite-creation-author/.build-home" pnpm build
  ```
- **日常启动**：`C:\Users\simon\Desktop\WORK\日常启动无限创作Studio.bat`（单实例！）
- **只开一个启动窗口**：多个 bat 同时跑会抢 4600 → `EADDRINUSE` 死循环刷屏。重启先关旧窗口再开。
- **局域网访问**：`config.json` 的 `server.host=0.0.0.0`，同网段 `http://<本机IP>:4600` 免口令（备份 `config.json.bak_局域网前_20261207`）
- **禁问卷**：`data/launch.json` 的 `firstLaunchAt` 设为 `2099-01-01T00:00:00.000Z`，无需重建
- **8188 ComfyUI**：手动拉起约需 6 分钟加载节点；Tela 节点 `MieTelaEasy`/`MieTelaEasyLoader`

---

## 每次同步后必查

1. ✅ `node scripts/check-custom-features.js` → 20 项全 `[OK]`
2. ✅ 数据库自动备份 → `data/ic.db.before-sync-<时间戳>`
3. `curl http://127.0.0.1:4600/api/health` = 200，`/?mode=director` = 200
4. `curl http://127.0.0.1:8188/system_stats` = 200 且 Tela 节点在线
5. 页面确认：设置→硬件适配有 7 台机器；分镜页有 Tela 两个按钮；无问卷弹窗

---

## 出问题怎么办

| 症状 | 处理 |
|---|---|
| 合并冲突 | 两边都要（上游新逻辑 + 本地定制）；启动脚本注释冲突保留本地英文注释 |
| 拉取失败 | gitcode 镜像兜底，或走系统代理 `127.0.0.1:7890` |
| 定制功能缺失 | 自检标 `[X]`，对照上面清单补回 |
| 数据库坏了 | `data/` 下找最新 `ic.db.before-sync-*` 恢复 |
| 页面不更新 | 生产模式不热更新，必须重建 + 重启 |
| `EADDRINUSE` 刷屏 | 多个启动窗口抢端口，留一个，其余关掉 |
| 想完全放弃定制层 | `git checkout origin/main`（切到纯上游） |

---

## 相关记忆

- 工作区日志：`D:/新建文件夹/spaces/2026_11_18_15-00-04/.workbuddy/memory/`
- 提词铁律：`~/.workbuddy/skills/SI-SK/references/h3-ic-guardrails.md`
- GitHub 公开说明：`kfc8689-cmd/kkk` 仓库
