#!/bin/bash
# 一键打上 XUAN 原生后端补丁（原作者更新 4600 后重新执行）
# 用法：在 /e/infinite-creation-author 项目根目录执行  bash patches/xuan-native/apply.sh
set -e
cd "$(dirname "$0")/../.."   # 回到项目根目录
echo "=== XUAN 原生后端补丁 ==="
echo "项目根目录: $(pwd)"

# 若本次改动已在，提示无需重复
if grep -q "isXuan" lib/core/backend.js 2>/dev/null; then
  echo "检测到 XUAN 补丁已应用（backend.js 含 isXuan）。如需重打，请先 git checkout 还原基线文件。"
  # 补打检查：老版本部署可能缺 05-tools-xuan-config.patch（cfg.xuan 未注入）
  if ! grep -q "m.xuan" lib/agent/tools.js 2>/dev/null; then
    echo "警告：检测到缺少 05 补丁（tools.js 未注入 cfg.xuan）。"
    echo "       当前靠 xuan.js 硬编码默认值运行；建议手动补上："
    echo "       在 tools.js 的 'cfg.comfyui = {...}' 行后加 'if (m.xuan) cfg.xuan = { ...(cfg.xuan||{}), ...m.xuan };'"
  fi
  exit 0
fi

for p in 03-xuan-js.patch 01-backend.patch 02-shots-page.patch 04-config.patch 05-tools-xuan-config.patch; do
  echo "--- 应用 $p ---"
  if git apply --check "patches/xuan-native/$p" 2>/dev/null; then
    git apply "patches/xuan-native/$p"
    echo "  ✓ $p"
  else
    echo "  ✗ $p 无法干净应用（原作者更新可能与补丁冲突，需手动合并）"
    echo "    可尝试: git apply --3way patches/xuan-native/$p"
    exit 1
  fi
done

echo "=== 完成。检查：==="
grep -n "isXuan" lib/core/backend.js | head -3
ls -lh lib/core/xuan.js
echo "提示：config.json 里 amd9700-xuan 机器需指向网关 http://192.168.1.241:8191"
