#!/bin/bash
# 回退 XUAN 原生后端补丁（保留原作者更新）
# 用法：在项目根目录执行  bash patches/xuan-native/revert.sh
set -e
cd "$(dirname "$0")/../.."
echo "=== 回退 XUAN 原生后端补丁 ==="

for p in 05-tools-xuan-config.patch 04-config.patch 02-shots-page.patch 01-backend.patch 03-xuan-js.patch; do
  echo "--- 回退 $p ---"
  if git apply -R --check "patches/xuan-native/$p" 2>/dev/null; then
    git apply -R "patches/xuan-native/$p"
    echo "  ✓ $p"
  else
    echo "  ✗ $p 无法干净回退（文件已被改动，需手动处理）"
  fi
done

echo "=== 完成 ==="
