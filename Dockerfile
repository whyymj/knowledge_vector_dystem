# 企业级知识向量系统 - 生产镜像
# Python 3.9+，多阶段构建，非 root 运行
FROM python:3.12-slim AS builder

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1
ENV PIP_NO_CACHE_DIR=1

# 构建依赖（编译部分 C 扩展等）
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    git \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --user -r requirements.txt

# ---------------------------------------------------------------------------
FROM python:3.12-slim AS runtime

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PATH="/root/.local/bin:$PATH"

# 运行时依赖（如 git 用于 GitExtractor）
RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    && rm -rf /var/lib/apt/lists/*

# 从 builder 拷贝已安装的包
COPY --from=builder /root/.local /root/.local

# 应用代码与配置
COPY config/ ./config/
COPY src/ ./src/

# 数据目录（ChromaDB、同步状态等）建议挂载到宿主机
RUN mkdir -p /app/data/chroma /app/data/meetings

# 默认配置可由环境变量覆盖；正式配置见 config/settings.yaml
ENV CHROMA_PERSIST_DIRECTORY=/app/data/chroma
ENV API_HOST=0.0.0.0
ENV API_PORT=8000

EXPOSE 8000

# 健康检查（与 /health 一致）
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')" || exit 1

CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
