#!/usr/bin/env bash
# 云服务器部署脚本示例（目标：admin@118.190.155.0）
# 用法：在本地或 CI 执行 ./scripts/deploy.sh，或在服务器上执行 scripts/deploy-server.sh
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_DIR"

REMOTE="${REMOTE:-admin@118.190.155.0}"
REMOTE_APP_DIR="${REMOTE_APP_DIR:-/opt/company-knowledge-vector-system}"

echo "==> 部署到 $REMOTE ($REMOTE_APP_DIR)"
echo "==> 1. 本地构建镜像（可选：在服务器上构建则跳过）"
docker build -t company-knowledge-vector-api:latest .

echo "==> 2. 同步代码与配置到服务器（不含 .env，需在服务器单独配置）"
rsync -avz --delete \
  --exclude '.git' \
  --exclude '__pycache__' \
  --exclude 'data' \
  --exclude '.env' \
  --exclude 'venv' \
  "$PROJECT_DIR/" "$REMOTE:$REMOTE_APP_DIR/"

echo "==> 3. 在服务器上拉取/构建并启动"
ssh "$REMOTE" "cd $REMOTE_APP_DIR && docker compose pull 2>/dev/null || true && docker compose build --no-cache && docker compose up -d"

echo "==> 4. 健康检查"
sleep 5
curl -sf "http://118.190.155.0:8000/health" || echo "请稍后在浏览器访问 http://118.190.155.0:8000/health 与 http://118.190.155.0:8000/docs"
