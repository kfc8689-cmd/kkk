#!/bin/bash
# 回退 tela-rocm 补丁：在 /e/infinite-creation-author 执行 bash patches/tela-native/revert.sh
set -e
cd "$(dirname "$0")/../.."
git apply -R patches/tela-native/10-tela-rocm.patch 2>/dev/null || { echo "反向应用失败，请手动还原"; exit 1; }
rm -f lib/core/tela.js
echo "✓ tela 补丁已回退"
