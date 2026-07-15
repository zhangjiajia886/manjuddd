#!/usr/bin/env bash
# 统一依赖安装脚本：自动探测可用的 JS 运行时/包管理器（bun > pnpm > npm > yarn），
# 加载常见版本管理器（nvm/fnm）后再探测，安装 web 前端所需依赖。
# 用法：bash scripts/setup-web.sh
set -euo pipefail

WEB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../web" && pwd)"

# 运行时依赖（后台企业级列表/表单/图表）
RUNTIME_DEPS=(@tanstack/react-table react-hook-form zod recharts)

echo "==> web 目录: $WEB_DIR"

# 尝试加载常见版本管理器，补全 PATH（非交互 shell 默认不加载）
[ -n "${BUN_INSTALL:-}" ] && export PATH="$BUN_INSTALL/bin:$PATH"
[ -d "$HOME/.bun/bin" ] && export PATH="$HOME/.bun/bin:$PATH"
[ -s "$HOME/.nvm/nvm.sh" ] && . "$HOME/.nvm/nvm.sh" >/dev/null 2>&1 || true
command -v fnm >/dev/null 2>&1 && eval "$(fnm env)" >/dev/null 2>&1 || true

# 按优先级选择包管理器
PM=""
if command -v bun >/dev/null 2>&1; then
  PM="bun"
elif command -v pnpm >/dev/null 2>&1; then
  PM="pnpm"
elif command -v npm >/dev/null 2>&1; then
  PM="npm"
elif command -v yarn >/dev/null 2>&1; then
  PM="yarn"
else
  echo "!! 未找到任何 JS 包管理器（bun/pnpm/npm/yarn）。" >&2
  echo "   请先安装 Node 或 Bun 后重试。" >&2
  exit 1
fi

echo "==> 使用包管理器: $PM ($($PM -v 2>/dev/null || echo '?'))"

cd "$WEB_DIR"

echo "==> 安装既有 package.json 依赖"
case "$PM" in
  bun)  bun install ;;
  pnpm) pnpm install ;;
  npm)  npm install ;;
  yarn) yarn install ;;
esac

echo "==> 新增运行时依赖: ${RUNTIME_DEPS[*]}"
case "$PM" in
  bun)  bun add "${RUNTIME_DEPS[@]}" ;;
  pnpm) pnpm add "${RUNTIME_DEPS[@]}" ;;
  npm)  npm install "${RUNTIME_DEPS[@]}" ;;
  yarn) yarn add "${RUNTIME_DEPS[@]}" ;;
esac

echo "==> 完成。可用命令："
echo "    cd web && $PM run dev        # 启动开发服务器"
echo "    cd web && $PM run typecheck  # 静态类型校验"
