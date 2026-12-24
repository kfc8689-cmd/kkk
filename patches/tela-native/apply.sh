#!/bin/bash
# 给 4600 打上 tela-rocm 独立引擎后端补丁（需在 XUAN 补丁已应用之后执行）
# 用法：在 /e/infinite-creation-author 项目根目录执行  bash patches/tela-native/apply.sh
set -e
cd "$(dirname "$0")/../.."
echo "=== tela-rocm 原生后端补丁 ==="
if grep -q "isTela" lib/core/backend.js 2>/dev/null; then
  echo "检测到 tela 补丁已应用（backend.js 含 isTela），跳过。"
  exit 0
fi
cp patches/tela-native/tela.js.source lib/core/tela.js
if git apply --check "patches/tela-native/10-tela-rocm.patch" 2>/dev/null; then
  git apply "patches/tela-native/10-tela-rocm.patch"
  echo "  ✓ 10-tela-rocm.patch"
else
  echo "  ✗ 10-tela-rocm.patch 无法干净应用（需先应用 XUAN 补丁；如冲突请手动合并）"
  exit 1
fi
echo "=== 完成 ==="
grep -n "isTela" lib/core/backend.js | head -3
ls -lh lib/core/tela.js
