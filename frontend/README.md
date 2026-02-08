# 企业知识向量系统 - 管理台

Vue 3 + Vite + Element Plus 前端，用于管理知识库、搜索与 RAG。

## 环境要求

- Node.js 18+
- pnpm 9+（推荐）

## 安装与运行

本项目已配置 **pnpm** 与 **国内镜像**（`.npmrc` 中 `registry=https://registry.npmmirror.com`）。

```bash
# 安装 pnpm（若未安装）
npm install -g pnpm --registry=https://registry.npmmirror.com

# 进入前端目录
cd frontend

# 安装依赖（使用国内镜像）
pnpm install

# 开发
pnpm dev
```

浏览器访问：http://localhost:5173。接口请求会通过 Vite 代理到后端 `http://127.0.0.1:8000`（需先启动后端 API）。

## 脚本

| 命令 | 说明 |
|------|------|
| `pnpm dev` | 开发环境 |
| `pnpm build` | 生产构建 |
| `pnpm preview` | 预览构建结果 |

## 配置

开发时代理在 `vite.config.js` 中配置：`/api` → `http://127.0.0.1:8000`。生产环境需将前端部署到 Nginx 等，并配置反向代理到后端 API。
