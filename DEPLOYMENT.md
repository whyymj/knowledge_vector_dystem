# 企业级知识向量系统 - 云服务器部署说明

本文档说明如何将本系统通过 Docker 部署到云服务器（示例：`admin@118.190.155.0`），对外提供 API 服务，并供后续 AI/人工完善与扩展。

---

## 1. 目标环境

| 项目     | 说明 |
|----------|------|
| 服务器   | 118.190.155.0 |
| SSH 用户 | admin |
| 服务端口 | 8000（容器内）；可经 Nginx 反向代理到 80/443 |
| 接口文档 | `http://<服务器IP>:8000/docs` |
| 健康检查 | `GET http://<服务器IP>:8000/health` |

---

## 2. 服务器前置要求

- **Docker** 与 **Docker Compose**（v2 以上）
- 若需从公网访问：开放 **8000** 端口（或 Nginx 的 80/443）
- 建议：至少 2GB 内存（Sentence Transformers 首次拉取模型会占一定内存）

安装 Docker（以 Ubuntu 为例）：

```bash
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER
# 安装 Docker Compose 插件（v2）
sudo apt-get update && sudo apt-get install -y docker-compose-plugin
```

---

## 3. 部署步骤

### 3.1 在服务器上放置代码

**方式 A：Git 克隆（推荐）**

```bash
ssh admin@118.190.155.0
sudo mkdir -p /opt/company-knowledge-vector-system
sudo chown admin:admin /opt/company-knowledge-vector-system
cd /opt
git clone <你的仓库地址> company-knowledge-vector-system
cd company-knowledge-vector-system
```

**方式 B：本地 rsync（见 scripts/deploy.sh）**

在本地项目根目录执行：

```bash
export REMOTE=admin@118.190.155.0
export REMOTE_APP_DIR=/opt/company-knowledge-vector-system
./scripts/deploy.sh
```

### 3.2 配置环境变量（必做）

在服务器项目根目录创建 `.env`，**不要提交到 Git**：

```bash
cd /opt/company-knowledge-vector-system
cp .env.example .env
vim .env   # 或 nano .env
```

至少配置大模型（RAG 依赖）：

```bash
# 大模型（必配其一，否则 RAG 仅返回提示未配置）
LLM_API_KEY=你的DeepSeek或OpenAI的Key
LLM_BASE_URL=https://api.deepseek.com
LLM_MODEL=deepseek-chat

# 可选：生产环境
ENVIRONMENT=prod
```

其他可选项见 `config/settings.yaml` 及 `.env.example`；数据源（Git/Confluence/Jira/会议）可按需配置。

### 3.3 构建并启动

```bash
cd /opt/company-knowledge-vector-system
docker compose build --no-cache
docker compose up -d
docker compose ps
```

或使用脚本：

```bash
./scripts/deploy-server.sh
```

### 3.4 验证

- 健康检查：`curl http://118.190.155.0:8000/health`
- API 文档：浏览器打开 `http://118.190.155.0:8000/docs`
- 搜索测试：`curl "http://118.190.155.0:8000/search?query=test&k=5"`

---

## 4. 数据持久化

- **ChromaDB 与同步状态**：通过 `docker-compose.yml` 中的 volume `chroma_data` 持久化，重启容器不丢失。
- 备份建议：定期备份 Docker volume 或挂载目录（如将 volume 映射到宿主机路径）。

查看 volume：

```bash
docker volume inspect company-knowledge-vector-system_chroma_data
```

---

## 5. 可选：Nginx 反向代理与 HTTPS

若希望通过 80/443 访问并配置域名，可在同一台机安装 Nginx，并添加站点配置（示例）：

```nginx
# /etc/nginx/sites-available/company-knowledge-api
server {
    listen 80;
    server_name your-domain.com;  # 或 118.190.155.0
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

启用并重载：`sudo ln -s /etc/nginx/sites-available/company-knowledge-api /etc/nginx/sites-enabled/`，`sudo nginx -t && sudo systemctl reload nginx`。HTTPS 可使用 Let’s Encrypt（certbot）。

---

## 6. 防火墙

若使用 ufw：

```bash
sudo ufw allow 8000/tcp
# 若用 Nginx：sudo ufw allow 80/tcp && sudo ufw allow 443/tcp
sudo ufw reload
```

---

## 7. 常用运维命令

| 操作           | 命令 |
|----------------|------|
| 查看日志       | `docker compose logs -f api` |
| 重启服务       | `docker compose restart api` |
| 停止           | `docker compose down` |
| 停止并删 volume | `docker compose down -v`（慎用，会清空向量库） |
| 进入容器       | `docker compose exec api bash` |

---

## 8. API 接口一览（供前端/集成使用）

| 方法 | 路径 | 说明 |
|------|------|------|
| GET  | /health | 健康检查 |
| POST | /ingest | 数据摄入（body: source_type, options） |
| GET  | /search | 语义搜索（query, source_types, k, offset, limit） |
| GET  | /rag    | RAG 问答（query, k, prompt_template_key） |
| POST | /rag    | RAG 问答（body: query, k, collection_names, prompt_template_key） |
| GET  | /stats  | 集合统计与同步状态 |
| POST | /sync   | 触发同步（query: source_type=git\|confluence\|jira\|meeting\|all） |
| DELETE | /cleanup | 按 collection_name 或 source_type 删除集合 |

---

## 9. 后续可完善项（供 AI/开发者扩展）

- **监控**：对接 Prometheus/Grafana，对 `/health`、请求延迟、Chroma 集合大小做监控。
- **认证**：为 API 增加 API Key 或 JWT 鉴权（中间件或 Nginx 前置校验）。
- **限流**：Nginx 或 FastAPI 中间件做 rate limit。
- **日志**：统一 JSON 日志、落盘与轮转，便于检索。
- **CI/CD**：在 Git 仓库配置 GitHub Actions / GitLab CI，构建镜像并推送到私有仓库，服务器拉取后执行 `scripts/deploy-server.sh`。
- **多副本**：若 ChromaDB 改为服务端模式或外接向量库，可多实例 + 负载均衡。
- **数据源**：在 `.env` 或 `config/settings.yaml` 中配置 Confluence/Jira/Git 等，通过 `/sync` 或 `/ingest` 做定时/手动同步。
- **Cursor/MCP**：在 Cursor 中配置 MCP 指向本机或本服务器上的 MCP 服务（需另行暴露或 SSH 隧道）。

---

## 10. 故障排查

- **容器反复重启**：`docker compose logs api` 查看报错；常见为内存不足（首次拉取嵌入模型）、或 `CHROMA_PERSIST_DIRECTORY` 无写权限。
- **/health 超时**：首次启动需下载 Sentence Transformers 模型，`start_period` 已设为 90s；若仍不够可适当增大或先本地预拉模型再构建镜像。
- **RAG 返回“LLM not configured”**：在服务器 `.env` 中正确设置 `LLM_API_KEY`（或 `OPENAI_API_KEY`）并重启容器。

文档版本与项目代码同步更新；若目录或脚本路径有调整，请以仓库内实际文件为准。
