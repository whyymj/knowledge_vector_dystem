# 企业级知识向量系统 (Company Knowledge Vector System)

基于 ChromaDB 的企业知识向量存储与检索服务，支持多数据源（Git、Confluence、Jira、会议记录）、语义搜索与 RAG 问答，可本地或 Docker 部署。

## 技术栈

- Python 3.9+ / ChromaDB / Sentence Transformers / FastAPI / Pydantic  
- 可选：OpenAI/DeepSeek 等兼容 API 用于 RAG

## 项目结构

```
company-knowledge-vector-system/
├── src/
│   ├── core/           # 配置、异常、数据模型
│   ├── extractors/     # Git、Confluence、Jira、Meeting 提取器
│   ├── processors/     # 分块、向量化、质量过滤
│   ├── vector_db/      # ChromaDB 管理
│   ├── services/       # 搜索、同步、RAG
│   ├── api/            # FastAPI + MCP
│   ├── agents/         # Code / Docs / Troubleshooting 智能体
│   └── utils/
├── config/             # settings.yaml、prompts
├── scripts/            # 部署与运维脚本
├── Dockerfile
├── docker-compose.yml
└── DEPLOYMENT.md       # 云服务器部署说明
```

## 如何启动服务

### 方式一：本地同时启动后端 + 前端（开发推荐）

**1. 启动后端 API（在项目根目录）**

```bash
cd /path/to/company-knowledge-vector-system
pip install -r requirements.txt
cp .env.example .env   # 编辑 .env，至少设置 LLM_API_KEY
uvicorn src.api.main:app --host 0.0.0.0 --port 8000
```

- API 文档：http://localhost:8000/docs  
- 健康检查：http://localhost:8000/health  

**2. 启动前端管理台（新开一个终端）**

```bash
cd /path/to/company-knowledge-vector-system/frontend
pnpm install
pnpm dev
```

- 管理台：http://localhost:5173  
- 前端会通过 Vite 代理把 `/api` 请求转发到后端 `http://127.0.0.1:8000`，无需额外配置。

### 方式二：仅用 Docker 启动后端

```bash
cd /path/to/company-knowledge-vector-system
cp .env.example .env   # 编辑 .env，设置 LLM_API_KEY 等
docker compose up -d
```

后端地址：http://localhost:8000。前端仍可在本机 `cd frontend && pnpm dev`，代理目标为 `127.0.0.1:8000`，无需改配置。

## 如何管理知识库

启动前端管理台（http://localhost:5173）后，通过左侧菜单即可完成知识库的增、查、删与同步。

### 1. 概览

- **菜单位置**：概览  
- **作用**：查看系统健康状态、各集合文档数量、各数据源最近同步时间。  
- **操作**：点击「刷新」重新拉取统计。

### 2. 新增 / 更新知识

| 方式 | 菜单位置 | 说明 |
|------|----------|------|
| **上传文件** | 数据摄入 → 上传文件到知识库 | 拖拽或「选择文件」添加 .txt/.md/.py/.json 等文本文件，点击「开始摄入」写入 **local** 集合。 |
| **按数据源摄入** | 数据摄入 → 按数据源摄入 | 选择 Git / Confluence / Jira / 会议记录 / 本地目录，可选填路径等参数，点击「开始摄入」。 |
| **触发同步** | 同步 | 选择数据源或「全部」，点击「触发同步」，用于定时或手动拉取最新数据。 |

- 本地目录：默认 `./data/local_docs`，可在配置中改 `data_source.local_files_path` 或请求时传 `options.local_path`。  
- Git：需配置 `DS_GIT_REPO_PATH` 或保证项目本身为 Git 仓库。

### 3. 检索与问答

| 功能 | 菜单位置 | 说明 |
|------|----------|------|
| **语义搜索** | 知识搜索 | 输入查询，可选限定来源（Git/Confluence/Jira/会议/本地文件），查看匹配片段与相关度。 |
| **RAG 问答** | RAG 问答 | 输入问题，基于检索结果与 LLM 生成回答，并展示引用来源。需配置 `LLM_API_KEY`。 |

### 4. 清理与维护

- **菜单位置**：清理  
- **作用**：按**数据源类型**（如「本地文件」「Git」）或按**集合名称**删除对应向量集合，**不可恢复**。  
- **注意**：只删向量库中的该集合，不影响原始数据源（如 Git 仓库、本地文件）。

### 5. 数据源与集合对应关系

| 数据源 | 集合名（前缀为 company_knowledge_） |
|--------|-------------------------------------|
| Git | git |
| Confluence | confluence |
| Jira | jira |
| 会议记录 | meeting |
| 本地文件 / 上传 | local |

通过 **概览** 可查看当前各集合文档数；通过 **清理** 可删除指定类型或指定名称的集合。

## Docker 部署（云服务器）

**详细步骤、环境变量、Nginx、防火墙与故障排查见 [DEPLOYMENT.md](./DEPLOYMENT.md)。**

简要步骤（目标服务器示例：`admin@118.190.155.0`）：

```bash
# 服务器上
git clone <repo> /opt/company-knowledge-vector-system
cd /opt/company-knowledge-vector-system
cp .env.example .env   # 编辑 .env，设置 LLM_API_KEY 等
docker compose up -d
curl http://118.190.155.0:8000/health
```

## 主要 API

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | /health | 健康检查 |
| POST | /ingest | 按数据源摄入（body: source_type, options） |
| POST | /ingest/upload | 上传文件摄入（multipart files） |
| GET | /search | 语义搜索 |
| GET/POST | /rag | RAG 问答 |
| GET | /stats | 统计与同步状态 |
| POST | /sync | 触发同步 |
| DELETE | /cleanup | 按 source_type 或 collection_name 清理集合 |

## 配置

- 正式配置：`config/settings.yaml`  
- 敏感/覆盖：`.env` 或环境变量（如 `LLM_API_KEY`、`LLM_BASE_URL`、`LLM_MODEL`）

## 后续扩展

见 [DEPLOYMENT.md](./DEPLOYMENT.md) 第 9 节（监控、认证、限流、CI/CD、多副本、数据源与 Cursor/MCP 集成等）。
