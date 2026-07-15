#!/usr/bin/env bash
# 一键重启前后端开发环境（DDD 漫剧中台）
#
# 用法：
#   ./restart.sh            # 重启前后端
#   ./restart.sh backend    # 仅重启后端
#   ./restart.sh frontend   # 仅重启前端
#   ./restart.sh admin      # 重启 admin 后台（等同重启前端，定位 /admin 入口）
#   ./restart.sh stop       # 停止前后端
#   ./restart.sh status     # 查看运行状态
#
# 后端：uvicorn manju.interfaces.api.main:create_app --factory --reload @ :8000
# 前端：pnpm dev (vite) @ :5173，/api 代理至 http://localhost:8000
# admin：企业管理后台，挂载于前端 SPA 的 /admin/* 路由，无独立进程
set -euo pipefail

# ---- 路径与常量 ----
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WEB_DIR="$ROOT_DIR/web"
VENV_DIR="$ROOT_DIR/.venv"
LOG_DIR="$ROOT_DIR/.dev-logs"
RUN_DIR="$ROOT_DIR/.dev-run"

BACKEND_HOST="0.0.0.0"
BACKEND_PORT="${BACKEND_PORT:-8000}"
FRONTEND_PORT="${FRONTEND_PORT:-5173}"
# admin 后台入口路径（挂载在前端 SPA 下，非独立服务）
ADMIN_PATH="/admin"

BACKEND_PID_FILE="$RUN_DIR/backend.pid"
FRONTEND_PID_FILE="$RUN_DIR/frontend.pid"
BACKEND_LOG="$LOG_DIR/backend.log"
FRONTEND_LOG="$LOG_DIR/frontend.log"

mkdir -p "$LOG_DIR" "$RUN_DIR"

# ---- 彩色日志 ----
c_blue()  { printf "\033[1;34m%s\033[0m\n" "$1"; }
c_green() { printf "\033[1;32m%s\033[0m\n" "$1"; }
c_yellow(){ printf "\033[1;33m%s\033[0m\n" "$1"; }
c_red()   { printf "\033[1;31m%s\033[0m\n" "$1"; }

# ---- 工具：按端口杀进程 ----
kill_port() {
  local port="$1"
  local pids
  pids="$(lsof -ti tcp:"$port" 2>/dev/null || true)"
  if [[ -n "$pids" ]]; then
    c_yellow "  端口 $port 占用中，结束进程：$pids"
    # shellcheck disable=SC2086
    kill $pids 2>/dev/null || true
    sleep 1
    pids="$(lsof -ti tcp:"$port" 2>/dev/null || true)"
    if [[ -n "$pids" ]]; then
      # shellcheck disable=SC2086
      kill -9 $pids 2>/dev/null || true
    fi
  fi
}

# ---- 工具：按 pid 文件停进程 ----
stop_by_pidfile() {
  local pid_file="$1" name="$2"
  if [[ -f "$pid_file" ]]; then
    local pid
    pid="$(cat "$pid_file" 2>/dev/null || true)"
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
      c_yellow "  停止 $name (pid $pid)"
      kill "$pid" 2>/dev/null || true
      sleep 1
      kill -0 "$pid" 2>/dev/null && kill -9 "$pid" 2>/dev/null || true
    fi
    rm -f "$pid_file"
  fi
}

# ---- 后端依赖准备 ----
ensure_backend() {
  if [[ ! -d "$VENV_DIR" ]]; then
    c_blue "[backend] 创建虚拟环境 .venv"
    python3 -m venv "$VENV_DIR"
    c_blue "[backend] 安装依赖 pip install -e '.[dev]'"
    "$VENV_DIR/bin/pip" install --upgrade pip >/dev/null
    "$VENV_DIR/bin/pip" install -e "$ROOT_DIR[dev]"
  fi
}

# ---- 前端包管理器探测 ----
# 与 scripts/setup-web.sh 策略一致：按优先级 bun > pnpm > npm > yarn 自动选择。
# 探测前先加载常见版本管理器（nvm/fnm/bun）补全 PATH（非交互 shell 默认不加载）。
WEB_PM=""
detect_web_pm() {
  [[ -n "$WEB_PM" ]] && return 0
  [ -n "${BUN_INSTALL:-}" ] && export PATH="$BUN_INSTALL/bin:$PATH"
  [ -d "$HOME/.bun/bin" ] && export PATH="$HOME/.bun/bin:$PATH"
  [ -s "$HOME/.nvm/nvm.sh" ] && . "$HOME/.nvm/nvm.sh" >/dev/null 2>&1 || true
  command -v fnm >/dev/null 2>&1 && eval "$(fnm env)" >/dev/null 2>&1 || true

  if command -v bun >/dev/null 2>&1; then
    WEB_PM="bun"
  elif command -v pnpm >/dev/null 2>&1; then
    WEB_PM="pnpm"
  elif command -v npm >/dev/null 2>&1; then
    WEB_PM="npm"
  elif command -v yarn >/dev/null 2>&1; then
    WEB_PM="yarn"
  else
    c_red "[frontend] 未找到任何 JS 包管理器（bun/pnpm/npm/yarn），请先安装 Node 或 Bun"
    exit 1
  fi
}

# ---- 前端依赖准备 ----
ensure_frontend() {
  detect_web_pm
  if [[ ! -d "$WEB_DIR/node_modules" ]]; then
    c_blue "[frontend] 安装依赖 $WEB_PM install"
    (cd "$WEB_DIR" && "$WEB_PM" install)
  fi
}

# ---- 启动后端 ----
# 开启创作域持久化：项目/剧集/工作流/分镜/产物/角色等整链路落库，进程重启可恢复。
# 环境变量优先级高于 .env.local；默认走 MySQL（正式后端，建表交 alembic）。装配失败后端会自动回退内存态。
CREATIVE_PERSISTENCE_ENABLED="${CREATIVE_PERSISTENCE_ENABLED:-true}"
CREATIVE_PERSISTENCE_BACKEND="${CREATIVE_PERSISTENCE_BACKEND:-mysql}"
start_backend() {
  ensure_backend
  stop_by_pidfile "$BACKEND_PID_FILE" "backend"
  kill_port "$BACKEND_PORT"
  c_blue "[backend] 启动 uvicorn @ :${BACKEND_PORT}（创作域持久化=${CREATIVE_PERSISTENCE_ENABLED}/${CREATIVE_PERSISTENCE_BACKEND}）"
  (
    cd "$ROOT_DIR"
    CREATIVE_PERSISTENCE_ENABLED="$CREATIVE_PERSISTENCE_ENABLED" \
    CREATIVE_PERSISTENCE_BACKEND="$CREATIVE_PERSISTENCE_BACKEND" \
      nohup "$VENV_DIR/bin/uvicorn" manju.interfaces.api.main:create_app \
      --factory --reload --host "$BACKEND_HOST" --port "$BACKEND_PORT" \
      >"$BACKEND_LOG" 2>&1 &
    echo $! >"$BACKEND_PID_FILE"
  )
  c_green "  后端日志：$BACKEND_LOG  (pid $(cat "$BACKEND_PID_FILE"))"
}

# ---- 启动前端 ----
start_frontend() {
  ensure_frontend
  stop_by_pidfile "$FRONTEND_PID_FILE" "frontend"
  kill_port "$FRONTEND_PORT"
  c_blue "[frontend] 启动 $WEB_PM dev @ :$FRONTEND_PORT"
  (
    cd "$WEB_DIR"
    VITE_API_TARGET="http://localhost:$BACKEND_PORT" \
      nohup "$WEB_PM" run dev -- --port "$FRONTEND_PORT" >"$FRONTEND_LOG" 2>&1 &
    echo $! >"$FRONTEND_PID_FILE"
  )
  c_green "  前端日志：$FRONTEND_LOG  (pid $(cat "$FRONTEND_PID_FILE"))"
}

# ---- 状态 ----
# 端口就绪等待：servers 启动需要时间，立即检查会误报「未运行」。
wait_port() {
  local port="$1" tries="${2:-60}"
  for ((i = 0; i < tries; i++)); do
    lsof -ti tcp:"$port" >/dev/null 2>&1 && return 0
    sleep 0.5
  done
  return 1
}

status() {
  local b="未运行" f="未运行"
  lsof -ti tcp:"$BACKEND_PORT" >/dev/null 2>&1 && b="运行中"
  lsof -ti tcp:"$FRONTEND_PORT" >/dev/null 2>&1 && f="运行中"
  c_blue "服务状态："
  printf "  后端   http://localhost:%s        %s\n" "$BACKEND_PORT" "$b"
  printf "  前端   http://localhost:%s        %s\n" "$FRONTEND_PORT" "$f"
  printf "  admin  http://localhost:%s%s  %s\n" "$FRONTEND_PORT" "$ADMIN_PATH" "$f"
}

# ---- 停止 ----
stop_all() {
  c_blue "停止前后端"
  stop_by_pidfile "$FRONTEND_PID_FILE" "frontend"
  stop_by_pidfile "$BACKEND_PID_FILE" "backend"
  kill_port "$FRONTEND_PORT"
  kill_port "$BACKEND_PORT"
  c_green "已停止"
}

# ---- 主流程 ----
ACTION="${1:-all}"
case "$ACTION" in
  all)
    stop_all
    start_backend
    start_frontend
    echo
    c_yellow "等待服务就绪…"
    wait_port "$BACKEND_PORT" || c_red "  后端未在预期时间内就绪，请查看 $BACKEND_LOG"
    wait_port "$FRONTEND_PORT" || c_red "  前端未在预期时间内就绪，请查看 $FRONTEND_LOG"
    echo
    status
    echo
    c_green "完成。访问前端：http://localhost:$FRONTEND_PORT"
    c_green "      admin 后台：http://localhost:$FRONTEND_PORT$ADMIN_PATH"
    c_yellow "查看日志：tail -f $BACKEND_LOG  /  tail -f $FRONTEND_LOG"
    ;;
  backend)  start_backend; wait_port "$BACKEND_PORT" || c_red "  后端未就绪，请查看 $BACKEND_LOG"; echo; status ;;
  frontend) start_frontend; wait_port "$FRONTEND_PORT" || c_red "  前端未就绪，请查看 $FRONTEND_LOG"; echo; status ;;
  admin)
    # admin 后台挂在前端 SPA 的 /admin 路由下，无独立进程，重启前端即可。
    start_frontend
    wait_port "$FRONTEND_PORT" || c_red "  前端未就绪，请查看 $FRONTEND_LOG"
    echo
    status
    echo
    c_green "完成。访问 admin 后台：http://localhost:$FRONTEND_PORT$ADMIN_PATH"
    c_yellow "提示：admin 依赖后端 API，若后端未起请先执行 ./restart.sh backend"
    ;;
  stop)     stop_all ;;
  status)   status ;;
  *)
    c_red "未知参数：$ACTION"
    echo "用法：./restart.sh [all|backend|frontend|admin|stop|status]"
    exit 1
    ;;
esac
