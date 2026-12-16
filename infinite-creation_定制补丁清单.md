# 本项目定制清单（local/custom 分支）

> 上游 `SwotAtmk/infinite-creation` 每次更新，把更新合并进 `local/custom` 即可重放本层定制。
> 冲突只可能出现在下面列出的文件里——其它地方上游随便改都不用管。
> **最近一次更新：2026-12-16（合并上游至 17f4f84，故意排除 ad79777 的菜单商业入口/问卷/前端配置改动；新增按描述重写按钮），自检 20/20 通过。**

---

## 机制

| 项 | 值 |
|---|---|
| 定制分支 | `local/custom`（相对最新上游 `gitcode/main` 有 17 个本地独有 commit，最新 `df30a1a`；另有约 10 个文件的工作区改动尚未 commit） |
| 上游地址 | `origin/main` = github.com/SwotAtmk/infinite-creation（**GitHub 直连/代理常年 502，实测走不通**） |
| 上游镜像 | `gitcode/main` = gitcode.com/SwotAtmk/infinite-creation（**当前唯一可靠的拉取源**，`git fetch gitcode --prune`） |
| 同步方式 | `git stash` 保未提交改动 → `git merge gitcode/main --no-commit` → 解决冲突 → commit → `git stash pop` |
| 自动备份 | `scripts/backup-db.js` → `data/ic.db.before-sync-<时间戳>`（VACUUM INTO，服务在跑也能备份） |
| 定制自检 | `scripts/check-custom-features.js` → **20 项**关键词/文件检查 |
| 一键同步脚本 | `sync-upstream.bat`（rebase 版，历史保留；现推荐手动 merge，见下） |

**本地独有 commit（相对 gitcode/main，共 17 个）**，按功能分组：

| 分组 | commit | 内容 |
|---|---|---|
| 定制层骨架 | `9d03dde` `d0b56db` | H3直出 / 9700双机 / 分镜进度 / 9700分辨率UI |
| 同步工具链 | `e04b765` `b710d63` | 备份/自检/bat + 定制清单 |
| 启动脚本修复 | `ef24416` `9af63d3` | 中文注释解析 / build-preload 修 EPERM |
| 迁移补丁 | `751c0ac` `db00206` | 补回 ScrollEdges / 自检加 import 可解析扫描 |
| 提词质量约束 | `5e2f830` `f57e88f` | H3参考图正文内联+场景色调锁 / 堆 OOM 视觉投喂缩图 |
| UI 修复 | `fa0ab9e` | 统一分辨率切换按钮命名 |
| **Tela 加速** | `739bb43` `03ed004` `3371b0e` | Tela机器+渲染按钮 / 切官网NVFP4模型 / 配匹配LoRA修"手糊" |
| 同步 | `3165449` | 合并上游 3D导演台等 |
| **同步（12-16）** | `df30a1a` | 合并上游至 17f4f84，排除 ad79777；冲突 comfyui.js 保留本地 |

**⚠️ 尚未 commit 的工作区改动（10 个文件）**：MOSS 生图、一键场景/一键道具、按描述重写按钮、纯文字分镜并行、显卡标识徽章、删除 R9700 小样全渲按钮、Tela badge 前缀匹配、按描述重写新接口。这些是本地正在用、但还没进 git 的改动——**同步前务必 `git stash` 保住，别被合并冲掉**。备份见工作区 `_sync_backup_20261216_1031/`。

**推荐同步步骤**（2026-12-16 实战版）：

1. **备份**：`node scripts/backup-db.js` + 备份 `config.json` + 备份所有已改文件
2. **保住未提交改动**：`git stash push -m "local-custom-before-sync"`（**关键**，本地有一批未 commit 的改动）
3. **拉上游**：`env -u HTTP_PROXY -u HTTPS_PROXY -u ALL_PROXY git fetch gitcode --prune`（清代理！代理会 502）
4. **对比**：`git log --oneline HEAD..gitcode/main`，看清上游多了哪些
5. **合并**：`git merge <目标commit> --no-commit --no-ff`——不想更新的那条就不合到它（`ad79777` 不要就合到父 `17f4f84`）
6. **解冲突**：只保留本地实战定制（如 `comfyui.js` 的兜底逻辑），`git add` → `git commit`
7. **恢复改动**：`git stash pop`
8. **自检**：`node scripts/check-custom-features.js` → 全 `[OK]`
9. **装依赖+重建重启**：上游加了新包就 `pnpm install --frozen-lockfile`；停服 → 生产构建 → 用 WORK 日常入口起单实例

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
| 15 | **渲染机器徽章** | `app/studio/components/TaskDrawer.jsx` | `MACHINE_LABEL`，前缀识别 `startsWith('amd9700')` **和 `startsWith('local')`**（后者覆盖 5070Ti/Tela/MOSS） | 低 |
| 16 | **硬件适配面板** | `app/studio/pages/SettingsPage.jsx` | `active === 'hardware'` Section | **高**（上游删过这整段，冲突选本地） |
| 17 | **本地组件 ScrollEdges** | `app/studio/components/ScrollEdges.jsx` | 分镜页上下箭头，上游迁移时漏带，已补回 | 低 |
| 18 | **import 可解析自检** | `scripts/check-custom-features.js` | 扫 `app/studio` 全部相对 import | 低 |

### 独有概念：多机管理（上游完全没有）

- `lib/core/config.js` 的 `machines: [...]`，当前 **8 台**（12-14 新增 `local-moss`）：

| id | 名称 | 工作流 |
|---|---|---|
| `local` | 本机 5070Ti | 默认 |
| `local-tela` | **本机 5070Ti · Tela加速（1.9x）** | `custom_ic-tela加速-5070ti` |
| `local-moss` | **本机 5070Ti · MOSS生图加速（提速40%）** | `custom_moss-image-t2i加速`（专用字段 `imageWorkflow`） |
| `amd9700` | 9700 R9700 | `minimax_h3_r2v_amd9700` |
| `amd9700-prod2` | 9700 PROD2 正式档 | `minimax_h3_r2v_novoice_amd9700` |
| `amd9700-pih3-2step` | R9700 小样2步 | `minimax_h3_pih3_2step_amd9700` |
| `amd9700-pih3-4step` | R9700 小样4步 | `minimax_h3_pih3_4step_amd9700` |
| `amd9700-sol` | R9700 正8步+Sol稀疏注意力 | `minimax_h3_r2v_sol_amd9700` |

- **上游把 hardware Section 整个删了**（改用 `WorkflowConfigPanel` 承载工作流配置）；同步冲突时**选本地侧**，不要丢。
- 配置文件 `config.json` 不进 git，改完另行备份（`config.json.bak_*`）。

### ★ 纯文字分镜与生图可并行（2026-12-13 新增，工作区未提交）

- **问题**：本机 LLM 是远程云端 API（config 里 `qwen3.8-flash`，本机显卡不占），但代码一刀切让"做分镜（拆镜/写提示词）"和"生图/渲染"共用同一个单槽显卡闸门 → 分镜跑着的时候生图必须排队、按钮置灰。
- **改动**（3 个文件，均已备份 `.bak_放行纯文字分镜_*`）：
  - `lib/agent/job-runner.js`：`runJobTask()` 新增 `opts.textOnly`——为 true 且 `generation.textJobsBypassGate !== false` 时直接执行、跳过显卡闸门；需要显卡的任务一律照旧排队。
  - 入口标记：`startCreateJob`（`renderDisabled=true` 的"重新生成本章分镜"）与 `startRegenerateJob`（`skill` 或 `render=false` 的纯改写提示词）传 `textOnly:true`；完整流水线不标记，仍串行。
  - `lib/agent/stages.js`：`startStageJob` 仅在只勾选 `llm` 阶段时传 `textOnly:true`；只要勾了 image/tts/video 任一阶段就照旧排队。
  - `config.json`：`generation.textJobsBypassGate: true`（总开关；改 `false` 即恢复旧的"全部串行"）。
- **效果**：跑纯文字分镜的同时可以生图/渲染；真正动显卡的多个任务仍按机器分池单槽串行，不会抢显存翻车。
- 注意：改的是服务端 `.js`，生产模式需 `npm run build` 重建 + 重启 4600 才生效。

### ★ 一键场景 / 一键道具 批量补图（2026-12-14 新增，工作区未提交）

- **位置**：`AssetsPage.jsx` 页头「新建资产」左侧两个 secondary 按钮（Sparkles 图标），受 `canGenerate && features.buttons?.generate !== false` 控制，有 busy 时禁用。
- **行为**：`oneClickGenerate(category, label)` 只筛 `assets` 中该分类、`image_path` 为空、未被功能开关隐藏、且无活跃 job 的条目 → 弹确认框 → 逐个 `POST /assets/:aid/generate {mode:'t2i', machine:'local-moss'}`（复用 MOSS 通道）→ 汇总成功/跳过数。
- **边界**：只补没图的，不覆盖已有图片；单个失败不中断整批；已在生成中的会被后端 409 去重拦下（计入跳过）。后端零改动。
- **改动文件**：仅 `AssetsPage.jsx`，备份 `.bak_addOneClick_20261214_105643`。

### ★ MOSS 生图加速接入（2026-12-14 新增，工作区未提交）

- **来源**：用户提供 `F:\MIH3\大唐\生图管线\工作流\TE-Speed-Moss 加速插件-提速40% SI.json`（ComfyUI **界面格式**，13 节点，含 `TESpeedMoss` 加速节点，提速约 40%）。本机 8188 已装该插件 + 模型（`_moss\moss_image_sft_int8_convrot.safetensors` 5.4G / `_moss\qwen3.5_9b_int8_convrot.safetensors` 9.75G / `flux2-vae.safetensors`）。
- **转换**（关键，界面格式 ≠ IC 的 API 格式）：写了转换脚本把 nodes+links 转成 `{id:{class_type,inputs}}`。三个坑：
  1. `KSampler.widgets_values` 第 2 位是 `control_after_generate`（"randomize"），占一个 widget 槽但不是采样参数 → **必须按显式索引映射**，否则 steps/cfg/sampler 全错位。
  2. 源文件 CLIP 模型名少写 `_moss\` 前缀 → 强制修正为 `_moss\qwen3.5_9b_int8_convrot.safetensors`、`type=moss_image`。
  3. `EmptyFlux2LatentImage` 的 width/height 原本连着 `ResolutionSelector`（9:16 固定）→ 断连改成纯数字，IC 才能注入项目分辨率宽高；ResolutionSelector 变不可达，被 `pruneWorkflow` 自动清掉（12→11 节点）。
- **产物**：`workflows/custom_moss-image-t2i加速.json`；spec id `custom_moss-image-t2i加速`，kind=t2i，roles：positive_prompt=节点50.value（连到 54.text）、width/height=58、seed=60、filename_prefix=62；outputs=SaveImage。
- **注册**：数据库 `workflows` 表插一行（`3ae27979-...`），与 Tela 同表，`getSpecForKind` 按 id 找得到。备份 `data/ic.db.before-addmoss-20261214_104402`（VACUUM INTO）。
- **机器通道**（与视频机隔离）：`config.machines` 加 `local-moss`，用**专用字段 `imageWorkflow`**（不是 `workflow`）。`lib/agent/tools.js` 的 `createToolRuntime` 识别 `m.imageWorkflow` 只覆盖 t2i 槽位——避免把视频 spec 塞进 t2i 导致生图报错。
- **按钮**：`AssetsPage.jsx` 图片类素材的「生成图/重新生成」右侧加「MOSS生图」（Sparkles 图标，secondary），点击 `regenImage(a,'t2i','local-moss')`；`generate` route 收 `body.machine` 传给 `startAssetImageJob`（新增 `machine` 参数）。
- **验证**：buildWorkflow 注入后提交 8188 真实出图成功（`moss_validate_00001_.png`，768×1344，prompt 生效、无 node_errors），代码自检通过。
- **改动文件**（均备份 `.bak_addmoss_20261214_104301`）：config.json、`lib/core/workflow-specs.js`（仅备份未改）、`lib/agent/tools.js`、`lib/agent/job-runner.js`、generate/route.js、`AssetsPage.jsx`。
- 生产模式改了 .js/.jsx，需 `npm run build` 重建 + 重启 4600 才生效。

### ★ 素材「按描述重写提示词」按钮（2026-12-16 新增，工作区未提交）

- **需求**：改了素材的中文「描述」后，希望下面的「提示词」对应改。
- **认知**：描述(description)与提示词(prompt)是两个独立字段，改描述不会动提示词；且手动保存过的提示词被 `prompt_locked=1` 上锁，LLM 不覆盖（故意设计）。故加一个显式按按钮触发。
- **新接口** `app/api/projects/[id]/assets/[aid]/rewrite-prompt/route.js`：接收 name/description/category/currentPrompt，**只生成不落库**；复用 `llmChat(cfg.llm)`，语言跟随现有提示词（英文→英文、中文→中文、空→英文），避免把英文提示词改成中文导致出图质量下降。解析用自写 `cleanPrompt`（抗包裹引号/markdown/JSON）。
- **前端** `AssetsPage.jsx`：提示词 Field 的 `action` 位加「按描述重写」按钮（`Wand2` 图标，size=xs），新增 `rewritePrompt()` 调接口、把结果填回 `edit.prompt`；用户点「保存」才走原 `saveEdit` 落库（沿用 prompt_locked 逻辑）。取消弹窗无副作用。
- **备份**：`AssetsPage.jsx.bak_addRewritePrompt_20261216_004238`；新接口为新增文件。

### Tela 加速接入（2026-12-09/10 新增）

- 插件：`D:\Comfy-Desktop\ComfyUI-Installs\ComfyUI\ComfyUI\custom_nodes\ComfyUI-Mie-Tela-Easy`（本机 RTX 5070Ti，约 1.9 倍提速）
- 保留的本地补丁：`backend.py` / `latent_node.py` / `latent_worker.py`（修 release 清单兜底、worker exit 5 inline fallback）
- 自定义工作流必须带 `roles:` 包裹，否则 prompt/seed 注入失效
- 两个按钮（`ShotsPage.jsx`）：
  - 全镜审查页：`Tela 全镜渲染` → `renderAllShots('local-tela')`，分辨率跟随本机
  - 单镜：`TELA渲染` → `regen(s.id, true, true, 'local-tela', true)`，分辨率跟随「9700 768P」档（`follow9700`）
- 提词里 `CreateVideo` 必须接音频：`"audio": ["6", 1]`，否则成片无声
- 端到端验证产物：`VERIFY_Tela_00001_.mp4`（带音轨）
- **UI 收敛（12-15）**：删除分镜审查页的「R9700 全渲染小样2步/4步」两个全渲按钮（单镜下拉档位与正8步/Tela 仍保留），备份 `ShotsPage.jsx.bak_delSampleBtns_*`。

#### Tela 模型档位（2026-12-11 切换到 NVFP4）

- **当前 4600「Tela 加速」按钮用的模型**（`workflows/custom_tela加速-5070ti.json` 节点 1）：
  - `ref2va_model` / `fl2va_model` = `minimax-h3-ref2va-nvfp4.safetensors`（官网 NVFP4 DiT，12.83G）
  - `text_encoder` = `qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors`（15G，原有）
  - `video_vae` = `minimax_h3_video_vae_int8_convrot.safetensors`（2.81G，12-11 新下）
  - `audio_vae` = `minimax_h3_audio_vae_fp32.safetensors`（原有）
- **关键坑**：NVFP4 DiT 必须配 **INT8 convrot video VAE**，配 fp16 VAE 会报 dtype 不匹配；text encoder 用 NVFP4-AWQ 版
- 官网模型下载源：`hf-mirror.com/sfumato-ai/MiniMax-H3-NVFP4`（DiT）、`hf-mirror.com/Comfy-Org/MiniMax-H3`（VAE），直连被墙走 hf-mirror
- **实测对比**（EP29 表白镜，同 4 图 / 同 seed / 同参数，跑两轮）：NVFP4 平均 86.2s vs 旧 INT8 94.1s，**只快约 8%**（官方 1.4–1.8 倍是 96G 满血卡数据，5070Ti 16G 受固定开销摊薄）
- NVFP4 真正价值：**显存友好**（DiT 44/50 块驻留 vs INT8 25/50），长镜头/高分辨率更稳不爆显存；短镜头提速不明显
- 切换是**热读**：工作流 JSON 每次提交从磁盘读（workflow-runner `loadSpecSource`），改完立即生效，无需重建/重启
- 备份：`workflows/custom_tela加速-5070ti.json.bak_切NVFP4前_*`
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
- 备份：`workflows/custom_tela加速-5070ti.json.bak_加LoRA前_*`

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
| **12-11** | 原生 ComfyUI 接口 Bearer 鉴权 + 全接口集成测试 | 合入；`comfyui.js` 冲突保留本地兜底版 |
| **12-13** | 导演台导出走机位预览/真MP4/帧率修正 + 开发期热更新与静态资源缓存修复 | 合入（dev-version 接口、dev-watch 脚本、next.config、server.js） |
| **12-14** | `@modelcontextprotocol/sdk` 1.29.0→1.32.0（CVE-2026-111767） | 合入，安全修复 |
| **12-16** | `ad79777` 菜单底部开源版/商业版入口 + 问卷提示 + 前端配置 | **按用户要求不更新**，合并到父提交 `17f4f84` 排除掉 |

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
5. 页面确认：设置→硬件适配有 8 台机器；分镜页有 Tela 渲染按钮；素材页有 MOSS生图/一键场景/一键道具/按描述重写；无问卷弹窗
6. 不想更新的提交（如 `ad79777`）确认未混入：`git merge-base --is-ancestor ad79777 HEAD` 应返回非 0

---

## 出问题怎么办

| 症状 | 处理 |
|---|---|
| 合并冲突 | 两边都要（上游新逻辑 + 本地定制）；`comfyui.js` 保留本地兜底版；启动脚本注释冲突保留本地英文注释 |
| **GitHub fetch 502/connection reset** | **走 gitcode 镜像**：`env -u HTTP_PROXY -u HTTPS_PROXY -u ALL_PROXY git fetch gitcode --prune`（代理 127.0.0.1:49227 会干扰） |
| 定制功能缺失 | 自检标 `[X]`，对照上面清单补回 |
| 数据库坏了 | `data/` 下找最新 `ic.db.before-sync-*` 恢复 |
| 页面不更新 | 生产模式不热更新，必须重建 + 重启 |
| `EADDRINUSE` 刷屏 | 多个启动窗口抢端口，留一个，其余关掉 |
| 想完全放弃定制层 | `git checkout gitcode/main`（切到纯上游） |

---

## 相关记忆

- 工作区日志：`D:/新建文件夹/spaces/2026_11_18_15-00-04/.workbuddy/memory/`
- 提词铁律：`~/.workbuddy/skills/SI-SK/references/h3-ic-guardrails.md`
- 本公开说明：`kfc8689-cmd/kkk` 仓库 → `infinite-creation_定制补丁清单.md`
