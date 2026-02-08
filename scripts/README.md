# 运维脚本说明

- **deploy.sh**：在本地或 CI 中执行，构建镜像并 rsync 代码到 `admin@118.190.155.0`，再 SSH 执行服务器端启动。
- **deploy-server.sh**：在服务器上执行，于当前目录 `docker compose build && docker compose up -d`。

部署前请阅读项目根目录 **DEPLOYMENT.md**，在服务器上配置 `.env`（如 `LLM_API_KEY`）后再启动。
