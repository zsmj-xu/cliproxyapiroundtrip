# Router Usage Sync

帮助在 router-for.me 管理 API 上导出/导入路由器使用计数的小型 CLI 工具。可以在重启前备份计数器，重启后立即恢复。

## 配置方式

复制 `config.yaml` 并填入 API 基础 URL 和 token：

```yaml
base_url: "https://router-for.me/api"
token: "YOUR_API_TOKEN_HERE"
export_dir: "./exports"
```

运行时可通过以下 CLI 选项覆盖配置：

- `--base-url`：API 服务器地址
- `--token`：Bearer token
- `--export-dir`：默认导出目录
- `--config`：自定义配置文件路径

若设置了环境变量 `ROUTER_USAGE_BASE_URL`、`ROUTER_USAGE_TOKEN`、`ROUTER_USAGE_EXPORT_DIR`，也会被读取并优先生效。

## CLI 用法

```bash
python usage_sync.py export --output ./exports/pre-restart.json
python usage_sync.py import --input ./exports/pre-restart.json
python usage_sync.py roundtrip --file ./exports/roundtrip.json
```

- `export`：调用 `GET /usage/export`，将 JSON 写入文件。
- `import`：读取 JSON 并调用 `POST /usage/import`。
- `roundtrip`：一次性完成导出→等待→导入，可在导出后暂停以手动重启服务。

一旦发生错误，程序会输出错误信息到 stderr 并返回非零退出码。

## Docker 部署

构建镜像：

```bash
docker build -t router-usage-sync ./router-usage-sync
```

挂载配置和输出目录即可运行：

```bash
# 重启前导出
docker run --rm -v $(pwd)/router-usage-sync/config.yaml:/app/config.yaml \
  -v $(pwd)/exports:/app/exports router-usage-sync export \
  --output /app/exports/pre-restart.json

# 此处重启 router 服务

# 重启后导入
docker run --rm -v $(pwd)/router-usage-sync/config.yaml:/app/config.yaml \
  -v $(pwd)/exports:/app/exports router-usage-sync import \
  --input /app/exports/pre-restart.json
```

如果希望自动化整个流程，可使用：

```bash
docker run --rm -v $(pwd)/router-usage-sync/config.yaml:/app/config.yaml \
  -v $(pwd)/exports:/app/exports router-usage-sync roundtrip \
  --file /app/exports/pre-restart.json
```

请妥善保护配置文件与 token，尤其是在通过挂载方式注入容器时。

## Conda 本地环境

推荐使用独立 conda 环境隔离依赖，所有命令均在仓库根目录执行：

```bash
conda create -n router-usage-sync python=3.12 -y
conda activate router-usage-sync
python -m pip install --upgrade pip
pip install -r requirements.txt
```

若后续 `requirements.txt` 更新，重新激活环境后再次执行 `pip install -r requirements.txt` 即可。导入导出文件统一保存在 `./exports`，请确保目录具有写权限。

## CLIProxyAPI Compose 资源

`cliproxyapi/` 目录内包含从 CLIProxyAPI 仓库复制的 `docker-compose.yml`、`config.yaml`、`auths/`、`logs/` 等资产，便于在 `router-usage-sync` 仓库内直接启动代理服务。

- 默认卷挂载：
  - `./cliproxyapi/config.yaml` → `/CLIProxyAPI/config.yaml`
  - `./cliproxyapi/auths` → `/root/.cli-proxy-api`
  - `./cliproxyapi/logs` → `/CLIProxyAPI/logs`
- 如需自定义路径，可在启动前设置以下环境变量：
  - `CLI_PROXY_CONFIG_PATH`
  - `CLI_PROXY_AUTH_PATH`
  - `CLI_PROXY_LOG_PATH`
  - 还可指定 `CLI_PROXY_IMAGE`、`VERSION`、`COMMIT`、`BUILD_DATE` 等镜像参数。
- `cliproxyapi/config.yaml` 基于 `config.example.yaml`，请填入实际的 API key、远端路由配置及可选的日志/代理设置。
- `cliproxyapi/auths/.gitkeep` 保留目录结构，可在其中放置需要挂载的认证文件；`cliproxyapi/logs/` 将接收容器写入的日志。

常用命令：

```bash
# 启动 CLIProxyAPI（前台观察日志可加 -d 和 logs）
docker compose -f cliproxyapi/docker-compose.yml up -d

# 查看日志
docker compose -f cliproxyapi/docker-compose.yml logs -f cli-proxy-api

# 重启模拟服务重启
docker compose -f cliproxyapi/docker-compose.yml restart cli-proxy-api

# 停止并清理
docker compose -f cliproxyapi/docker-compose.yml down
```

## 本地联调流程示例

1. **启动 CLIProxyAPI**：在仓库根目录运行 `docker compose -f cliproxyapi/docker-compose.yml up -d`，等待 8317 端口可访问（可选用 `curl http://127.0.0.1:8317/healthz` 验证）。
2. **激活 conda 环境**：`conda activate router-usage-sync`，或使用 `source ~/miniconda3/bin/activate router-usage-sync` 等等。
3. **导出数据**：
   ```bash
   python usage_sync.py export --output ./exports/pre-restart.json --base-url http://127.0.0.1:8317
   ```
   成功后可在 `exports/pre-restart.json` 查看导出的 JSON。
4. **模拟服务重启**：`docker compose -f cliproxyapi/docker-compose.yml restart cli-proxy-api`。
5. **导入数据**：
   ```bash
   python usage_sync.py import --input ./exports/pre-restart.json --base-url http://127.0.0.1:8317
   ```
   CLI 会在成功时输出 `Import succeeded` 并返回 0。
6. **可选 Roundtrip**：
   ```bash
   python usage_sync.py roundtrip --file ./exports/roundtrip.json --base-url http://127.0.0.1:8317 --no-prompt
   ```

完成后可执行 `docker compose -f cliproxyapi/docker-compose.yml down` 关闭代理服务。整个流程同样适用于容器化运行：在 CLIProxyAPI Compose 运行的同时，可用前文 Docker 章节的镜像/Compose 服务执行导出与导入。