# tela-rocm 原生后端补丁（9700 / R9700）

给 4600 Studio 增加第四种渲染后端 `provider: "tela"`，对应机器池里的 **`amd9700-tela`**，
Studio 分镜页显示为「**R9700 tela-rocm**」按钮（在「R9700 XUAN」按钮旁边）。

## 组成

| 文件 | 作用 |
|---|---|
| `lib/core/tela.js` | 新增文件。把 4600 的 ComfyUI 工作流翻译成 tela 提交参数；上传参考图、提交、轮询、下载成片，接口签名与 `xuan.js` 一致 |
| `lib/core/backend.js` | 增加 `provider === 'tela'` 分派（提交/上传/下载/中断/释放/检查 6 处） |
| `lib/agent/tools.js` | ① 机器池条目的 `tela` 配置注入 `cfg.tela`；② 无人值守重试正则加入 `TELA 服务重启导致任务丢失` |
| `app/studio/pages/ShotsPage.jsx` | 新增整章「R9700 tela-rocm」按钮 + 单镜「9700 TELA」按钮（在「9700渲染」与「3080渲染」之间）、确认弹窗档位说明与 toast |
| `config.json` | 机器池新增 `amd9700-tela`（`provider:"tela"`, `baseUrl:"http://192.168.1.241:8192"`, `workflow:"minimax_h3_r2v_sol_amd9700"` 等） |
| `tela_server.py` | 部署在 9700 的 `/home/si/tela_server.py`，监听 **8192**；收图/提交/状态/取消/下载，内部调度 `tela render` |
| `tela.js.source` | `lib/core/tela.js` 完整源码副本（便于对照/重建） |
| `10-tela-rocm.patch` | 针对 4600 项目现有代码（已打 XUAN 补丁后）的统一 diff，可 `git apply` |

## 9700 侧部署（已完成，2026-12-24）

- 文件：`/home/si/tela_server.py`（从本目录 scp）
- 启动：`setsid python3 -u /home/si/tela_server.py >> /home/si/tela_server.log 2>&1 < /dev/null &`
- 已追加到 `/home/si/xuan_boot.sh` 末尾（开机自启 + 每 5 分钟自愈；原文件备份 `/home/si/xuan_boot.sh.bak_before_tela_20261224`）
- 引擎本体：`/home/si/tela-rocm-v0.5.23-rocm-linux-x86_64/bin/tela`（v0.5.23-rocm）
- 输出目录：`/home/si/tela_output/`；参考图目录复用 `/home/si/xuan_bridge/input/`
- **GPU 忙门控**：tela_server 启动任务前检查 8188(ComfyUI) 队列与 8799(XUAN)，忙则任务停在 `waiting` 等空闲，避免 32G 卡被两套引擎同时抢
- **watchdog 补丁**（`patch_watchdog.py`，9700 侧 `/home/si/xuan_vmm_watchdog.py`）：给显存守护加 8192 tela 忙门控，防止 tela 渲染时整机显存飙高被误判成 XUAN 残留而重启 h3_server

## tela 渲染参数（与 2026-12-24 EP27-07 实测一致）

固定走实测通过的组合，来自 `config.json → machines[amd9700-tela].tela`：

- `--checkpoint minimax_h3_hybrid_fl2va_ref2va_b25-49-int8.safetensors`
- `--text-encoder qwen3vl_32b_minimax_h3_int8_convrot.safetensors`
- `--sampler euler --steps 8 --cfg 1.0 --shift 12/3 --spark on --audio none --quant vae-video-dec=int8`
- `--lora <工作流里挂的 LoRA>:<strength>:fold`（当前 Sol 工作流= pika `1.0`，**折叠进主模型**，提亮兑现比 ComfyUI 分支加载更足）
- 分辨率/帧数/seed/参考图全部从 4600 工作流实时解析（480P 竖屏 480×864、768P 竖屏 768×1376，帧数 17k+5）

## 实测结果（EP27-07，480×864，10s，8步，同 seed/5图）

| 路线 | 全片亮度 | 耗时 | 构图 |
|---|---|---|---|
| 5070Ti 原版（带 pika） | 57.9 | — | 基准 |
| 9700 Sol + pika 1.0（正式档） | 54.0 | 235s | 一致 |
| 9700 XUAN + pika 1.0 | 39.0 | 175s | 跑偏 |
| **9700 tela-rocm + pika 1.0 fold** | **66.0** | **171s** | **一致** |

## 4600 侧应用 / 回退

```bash
# 在 /e/infinite-creation-author 根目录（已打 XUAN 补丁的代码上）
git apply patches/tela-native/10-tela-rocm.patch
cp patches/tela-native/tela.js.source lib/core/tela.js

# 回退
git apply -R patches/tela-native/10-tela-rocm.patch
rm -f lib/core/tela.js
```

改完需重新构建并重启 4600（`start-studio-prod.bat --builder`，或停服后 `pnpm build` 再启动）。

## 注意

- tela 属于独立引擎，走 4600 的独立渲染槽位（`provider|baseUrl` 不同 → 不阻塞 ComfyUI 9700 任务）；但物理上同一张 9700 显卡，tela_server 自己会在显卡被 8188/8799 占用时等待。
- 当前仅 480P 实测；768P 未单独验，必要时先拿一镜确认。
- tela 输出画面比 5070Ti 略亮（亮度 66 vs 58，尾部几秒偏亮），如需贴近基准可把 `config.json → amd9700-tela.tela.loraStrength` 调低（但 tela.js 优先用工作流里 LoRA 节点的 strength，要改需两者一致或在工作流里改）。
- `tela_server.py` 无持久化任务表：若服务重启，进行中任务会返回 404，tela.js 会抛「TELA 服务重启导致任务丢失，请续跑」，整章任务的重试/续跑机制同 XUAN。
