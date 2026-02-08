#!/usr/bin/env bash
# 在云服务器上执行：拉取代码后构建并启动（或仅重启）
# 用法：在服务器上 cd /opt/company-knowledge-vector-system && ./scripts/deploy-server.sh
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_DIR"

BUILD="${BUILD:-1}"
if [ "$BUILD" = "1" ]; then
  docker compose build --no-cache
fi
docker compose up -d
docker compose ps
