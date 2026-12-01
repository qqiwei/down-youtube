#!/usr/bin/env bash
# 把 dyt 链接到 PATH 中的目录（默认 ~/.local/bin）
set -euo pipefail

REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
DEST_DIR="${1:-$HOME/.local/bin}"

mkdir -p "$DEST_DIR"
ln -sfn "$REPO_DIR/bin/dyt" "$DEST_DIR/dyt"
chmod +x "$REPO_DIR/bin/dyt"

echo "✓ 已安装: $DEST_DIR/dyt -> $REPO_DIR/bin/dyt"

case ":$PATH:" in
  *":$DEST_DIR:"*) ;;
  *) echo "! $DEST_DIR 不在 PATH 中，请加入 shell 配置（如 ~/.zshrc）" ;;
esac

echo "→ 初始化 yt-dlp 配置（下载目录等）: dyt init"
echo "→ 检查环境: dyt doctor"
