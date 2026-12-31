# 部署指南

本文档提供模板项目在不同环境下的部署建议。

## 部署前检查

- 确保 `uv lock` 与 `uv sync` 能正常执行。
- 校验环境变量完整性，特别是数据库和模型 API Key。
- 执行测试：`just test`。
- 构建文档：`uv run mkdocs build --strict`。

## GitHub Actions Runner 选择

新项目可在仓库 Settings → Secrets and variables → Actions → Variables 设置以下变量。
值为非空 JSON 字符串数组，实例必须匹配全部标签。删除变量可恢复默认值。

| 变量 | 未配置 | 示例 |
| --- | --- | --- |
| `CI_RUNNER_LABELS` | GitHub 托管 Ubuntu 最新版 | 组织共享 `["self-hosted","Linux","X64"]` |
| `E2E_RUNNER_LABELS` | 继承 CI，均为空时使用 Ubuntu 26.04 | 专用 `["project-web"]` |
| `RELEASE_RUNNER_LABELS` | GitHub 托管 Ubuntu 最新版 | 单独隔离的 `["project-release"]` |

手动 CI 的 `e2e_runner` 选择 auto 时遵循上表，指定 Ubuntu 版本时使用对应托管镜像。
发布与 PR 信息检查有写权限，发布独立选择，PR 信息检查始终使用托管机。
组织共享实例需在 Runner 组中授权仓库。仅让可信代码进入常驻实例，
有外部贡献的项目请使用托管或隔离的一次性实例。自托管环境需提供 Docker、gh、Chromium 系统库。
PostgreSQL、MySQL 使用回环端口 5432、3306，预览使用 3000、5173。每台主机只安排一个实例，
或将实例放入独立网络环境，避免端口冲突。用新 PR 核对各任务的 Runner 名称及测试结果。

### 工作流

模板仓库的 CI 和发布工作流，默认放在 `.github/workflows/`：

1. `ci.yml`
   - 触发时机：`pull_request`、推送到 `main`、手动触发。
   - 执行内容：`uv sync --all-extras --all-groups --frozen`、`pre-commit`、本地测试集、`mkdocs build --strict`、发布包烟雾构建。
2. `cd.yml`
   - 触发时机：推送 `v*` 标签、手动触发。
   - 标签推送时，检查通过后将工作区内唯一的非空 ZIP 直接附到 GitHub Release。构建、附件匹配或正式发布失败会阻断任务。无需先上传 Actions 制品。
   - 手动运行 Release 仅验证和打包，不创建正式版本。运行摘要中的 `Temporary ZIP upload` 表示临时副本的上传结果。

两个数据库任务均验证打包，手动 CI 仅由 PostgreSQL 任务上传一份。自动 CI 不上传发布包。需要下载时手动运行 CI 或 Release，临时 ZIP 保留 1 天。配额不足时可选上传失败不改变构建和测试结论。排查见[制品与正式发布检查](../ai-standards/checks/engineering/release-artifacts.md)。

如果下游项目直接继承此模板，通常只需要根据自身情况调整：

- `PYTHON_VERSION`
- 标签规则（默认 `v*`）
- 测试命令或额外构建步骤
- 是否保留 GitHub Release 发布逻辑

## 运维能力（备份、S3 检查、VPS 初始化）

> **运维能力已迁出**：数据库备份/恢复、S3 连通性诊断、VPS + Traefik 初始化、ACME 修复、日志查看、终端看板等运维能力已迁到`zata-ops` CLI（独立仓库，模板仓库不再自带 `scripts/backup_service/`、`scripts/diagnostics/` 与 `deploy/vps-traefik/*.sh`。

### 安装 `zata-ops`

```bash
cd /path/to/zata-ops
uv tool install --force .
zata-ops --version
```

### 通过模板 just recipe 委托

模板的 `justfile` 提供了对 `zata-ops` 的薄封装：

```bash
just ops-backup --dry-run     # 调 zata-ops db backup --dry-run
just ops-backup --force-full  # 真实执行 full backup
just ops-restore --from 2026-06-07_180000 --restore-db --yes
just ops-provision --host 1.2.3.4 --user deploy --dry-run
just ops-check                # zata-ops db check
just ops-dashboard --mock     # 终端状态看板
```

每条 recipe 都会先验证 `zata-ops` 在 PATH 中存在，然后以当前项目目录为 CWD 调用，
这样 `zata-ops` 会自动加载本项目的 `.env` / `.env.local`。

### 备份调度

`zata-ops` 不再附带常驻 scheduler；请选用：systemd timer、cron、GitHub Actions
`schedule:` workflow、Dokploy Scheduled Job，或在维护窗口前手工执行。完整示例
见 `zata-ops/docs/guides/scheduling.md`。

## 推荐部署流程

1. 拉取代码并同步依赖。
2. 注入生产环境变量。
3. 执行数据库初始化（按项目实际实现）。
4. 启动服务入口（如 `src/backend/main.py`、根目录 `main.py` 包装器，或任务调度器）。
5. 配置 `zata-ops db backup` 的调度方式。

## Dokploy Docker Compose 部署

这是模板项目的默认生产部署路径。

生产环境模板使用根目录的 `docker-compose.dokploy.yml`。该 compose 文件部署三个服务：

- `<slug>-backend`：Python 后端 API，暴露 `/health`、`/auth/*`、`/admin/*`、`/agents`、`/agent-runs` 与独立的 `/a2a/*` 协议入口。
- `<slug>-admin`：管理平台前端（`frontend-admin/`），Nginx 监听 80 端口，通过 `admin.${DOMAIN}` 访问。
- `<slug>-public`：前台官网（`frontend-public/`），Next.js standalone 监听 3000 端口，通过 `${DOMAIN}` 访问。

后端镜像使用 BuildKit 缓存 `uv` 下载的 Python 包，并把同时下载数限制为 4，降低网络受限构建环境的并发压力。默认使用根目录 `uv.lock`；网络受限环境可通过构建参数 `UV_LOCK_FILE` 指向构建上下文内、使用可达镜像的等价锁文件。替代锁必须保持原锁中的包版本和分发文件哈希不变。首次构建仍需访问依赖源；同一构建器上的重试和后续构建会复用已下载的包。

两个前端都直接面向最终用户：public 站点负责营销首页和登录/注册，admin 站点负责登录后的管理入口。浏览器 API 经同源 `/api/*` 代理到 Compose 项目名对应的专属后端别名；A2A 客户端使用公开的 `/a2a/*` 路径，由前端容器直接转发后端，避免与浏览器 `/api` baseURL 重复加前缀。Traefik 只对 `/api/` 路由应用速率、并发和 1 MiB 请求体上限，页面与静态资源使用普通站点路由。模板不再包含 `<slug>-backup` 服务——备份能力由独立的 `zata-ops` CLI 提供，通过 Dokploy Scheduled Job 调用即可。

> **网络边界**：`just copy <slug>` 会把 Compose 服务和卷的占位前缀替换为项目名。生产栈只让 admin/public 前端接入共享的 `dokploy-network` 或 `traefik` 网络；后端只加入项目私有 `backend-app` 网络。前端通过 `${COMPOSE_PROJECT_NAME}-backend` 别名访问后端，后端不发布宿主机端口，也不直接暴露给共享入口网络。
>
> **Traefik 全局名称**：router、service 和 middleware 名称使用 `${COMPOSE_PROJECT_NAME}` 前缀。Docker Compose 会把实际 Compose 项目名提供给文件插值；Dokploy 为各 Compose 部署生成独立项目名，因此复用模板部署新应用时会自动获得不同路由名称，无需手动修改。若多个部署被强制使用相同项目名，仍会冲突。
>
> `tests/guards/test_deployment_stack.py` 会检查 Traefik 名称使用该变量前缀，并检查服务网络命名空间。

在 Dokploy 的 Compose Environment 中必须配置：

```env
DOMAIN=app.example.com
```

`DOMAIN` 只填写域名，不要包含 `http://`、`https://` 或路径。本地 `.env.dokploy.example` 只是模板文件，实际值填进 Dokploy UI 的 Environment。

Dokploy 会把 Environment 面板的变量写成 compose **同目录的 `.env`**（[官方说明](https://docs.dokploy.com/docs/core/docker-compose)：写入 `.env`，但不会自动注入容器）。backend 服务因此声明了 `env_file: - .env`：**在面板里新增的变量会自动进容器，不需要再同步修改 `docker-compose.dokploy.yml` 的 `environment` 白名单**。白名单只保留文档与显式默认的作用，且 `environment:` 的优先级高于 `env_file`，需要覆盖时仍写显式条目。

引入这一层的背景：白名单是手工同步的，新开关漏加进去就等于「面板里配了但不生效」，且往往到线上才发现——`LOG_LEVEL` 就是先例，它只出现在 `.env.dokploy.example` 而从未进入 compose。`deploy/vps-traefik/` 那条路径用 `env_file: app.env`，一直没有这个问题，现在两条路径的注入方式一致。因此只在 VPS compose 里显式列出的键（例如 `OBSERVABILITY_*`）现在也能在 Dokploy 的 Environment 面板中覆盖。

DNS 需要把 `${DOMAIN}` 与 `admin.${DOMAIN}` 都解析到 Dokploy 服务器。部署后访问 404 时，优先检查：

1. `docker compose -f docker-compose.dokploy.yml config | grep 'Host'` 是否生成了 `Host(\`${DOMAIN}\`)` 与 `Host(\`admin.${DOMAIN}\`)` 两条规则。
2. `<slug>-admin`、`<slug>-public` 与 `<slug>-backend` 容器是否都处于运行状态。
3. `docker logs <slug>-backend --tail=100` 是否有数据库、迁移或配置错误。
4. 实际访问的域名是否正好匹配 Traefik 的 Host rule。

Public 前端的 Next.js standalone 会在 `next build` 时固化 `/api` 与 `/a2a` 的转发目标。构建镜像必须通过 Docker build arg `API_BASE_URL` 指定后端服务地址（默认 `http://zata-codes-template-backend:8000`）；只修改运行时环境变量不会改变已构建镜像中的代理目标。Public 容器只接收该代理地址，不加载包含数据库、认证或模型密钥的后端 `app.env`。Admin 前端则在运行时渲染 Nginx 配置。

本地开发时，Admin 的 Vite 代理按 `^/a2a/` 匹配独立协议路径；不要使用会命中 `/a2a-approvals/` 管理页的宽泛 `/a2a` 前缀。

前端 Nginx 配置使用 Docker 内置 DNS 做运行时重解析：

- `resolver 127.0.0.11 ipv6=off valid=5s`
- `BACKEND_UPSTREAM` 由 Compose 设置为 `${COMPOSE_PROJECT_NAME}-backend:8000`；Nginx 容器启动时只替换该变量，保留 `$host`、`$remote_addr` 等 Nginx 自身变量
- `/api/*` 先 `rewrite` 去掉 `/api` 前缀，再 `proxy_pass http://$backend_upstream`
- `/a2a/*` 保留完整路径代理到同一后端；A2A Card 使用后端配置的 `A2A_PUBLIC_BASE_URL`

Docker DNS 运行时重解析可以避免 Dokploy 或 Docker Compose 只重建 backend 时，未重启的前端 Nginx 继续使用旧 backend 容器 IP。使用变量形式的 `proxy_pass` 时不要在 upstream 后追加尾部 `/`，否则 Nginx 不会沿用普通 `proxy_pass http://<slug>-backend:8000/` 的 URI 替换语义，可能把请求错误转发到根路径。

发布 A2A Agent Card 时，在后端环境设置 `A2A_PUBLIC_BASE_URL=https://<public-origin>`。Admin 与 Public 前端容器都转发 `/a2a/*`，因此该 origin 可选其一，但必须与外部客户端实际访问的 host 一致。出站 A2A 另需按部署情况填写精确 `allowed_outbound_hosts`；外部对端 Bearer token 只放在服务端环境中。

## VPS + Traefik 部署

`deploy/vps-traefik/` 提供一条可选的自托管 VPS 部署路径，适用于不走 Dokploy、但仍希望使用 Docker Compose + 宿主机级 Traefik 的项目。该目录会随 `just copy <slug>` 一起实例化，默认占位前缀 `zata-codes-template` 会替换为新项目目录名。

该路径使用 `${COMPOSE_PROJECT_NAME}-backend` 作为显式网络别名。后端与前端通过项目私有 `backend-app` 网络通信；只有 Admin 和 Public 连接外部 Traefik 网络。`/api/` 路由另有来源速率、并发和 1 MiB 请求体上限，限值可在 `.env` 中调整。

生产 Compose 默认启用 API 限流、HTTPS Cookie 和后端私有网络。上游 CDN/WAF、宿主机防火墙、源站保护和告警仍需在实际云账号与服务器上配置；详见[API 与部署安全基线](security.md)。

目录内容：

| 文件 | 用途 |
| --- | --- |
| `docker-compose.yml` | 服务器 `/opt/apps/<slug>/` 下的生产编排文件，使用外部 Traefik 网络。 |
| `.env.example` | 部署元数据模板：`DOMAIN`、`TRAEFIK_NETWORK`、镜像引用。 |
| `app.env.example` | 运行时配置和密钥模板：数据库、认证、模型 key。 |
| `github-actions-deploy.yml.example` | 可选的 GitHub Actions 构建镜像、推送 registry、SSH 更新 compose 示例。 |
| `README.md` | 部署目录索引。 |

> 之前的 `install-docker-traefik.sh`、`bootstrap.sh`、`fix-acme-email.sh` 已迁入 `zata-ops`，请使用 `zata-ops env provision --host ... --acme-email ...` 与 `zata-ops env fix --host ... --email ...` 代替。

### 1. 安装宿主机 Traefik

通过 `zata-ops`（推荐 dry-run 先看一次再真正执行）：

```bash
zata-ops env provision \
    --host 1.2.3.4 \
    --user root \
    --acme-email you@your-domain.com \
    --traefik-network traefik \
    --dry-run
```

去掉 `--dry-run` 后会通过本地 `ssh` 在远程主机上运行打包好的 `install-docker-traefik.sh` 模板。

如果服务器已有 Traefik 但浏览器一直显示证书无效：

```bash
zata-ops env fix --host 1.2.3.4 --user root --email you@your-domain.com
```

### 2. 部署应用目录

`deploy/vps-traefik/docker-compose.yml` 仍由模板维护；将其连同 `.env` / `app.env` 放在 `/opt/apps/<slug>/` 下，然后 `docker compose up -d`。可通过 SSH 手工准备目录与 `deploy` 用户，或参考 `zata-ops env provision` 输出脚手脚本自行执行。

### 3. 启用可选 GitHub Actions 部署

模板仓库默认 `.github/workflows/cd.yml` 只生成 release zip，不会部署服务器。派生项目若要启用 VPS 部署，可复制示例 workflow：

```bash
cp deploy/vps-traefik/github-actions-deploy.yml.example .github/workflows/deploy-vps-traefik.yml
```

Repository secrets：

| Secret | 用途 |
| --- | --- |
| `REGISTRY_HOST` | 镜像仓库 host，例如 `ghcr.io` 或 `registry.cn-shanghai.aliyuncs.com`。 |
| `REGISTRY_NAMESPACE` | 镜像仓库命名空间、组织或用户名。 |
| `REGISTRY_USERNAME` | 推送镜像使用的 registry 用户名。 |
| `REGISTRY_PASSWORD` | 推送镜像使用的密码或 token。 |

`production` environment secrets：

| Secret | 用途 |
| --- | --- |
| `SERVER_HOST` | VPS IP 或域名。 |
| `SERVER_USER` | 项目专用部署用户，例如 `<slug>-deploy`。 |
| `SERVER_SSH_KEY` | 项目专用部署用户的独立 SSH 私钥完整内容。 |
| `SERVER_KNOWN_HOSTS` | 经已有可信渠道核验的服务器主机公钥，遵循 known_hosts 格式。 |
| `SERVER_PORT` | 可选 SSH 端口；不填为 22。 |

在已有管理员连接中核对主机公钥指纹后再设置 `SERVER_KNOWN_HOSTS`，不要直接信任未经核对的
`ssh-keyscan` 输出；非 22 端口使用 `[host]:port`。示例启用严格主机校验和批处理认证。
部署用户需能写应用目录、读 `app.env` 并拉取私有镜像。Docker 组权限接近 root，
无需配置通用免密 sudo；独立部署用户不等于严格权限隔离，也不是初始化命令自动创建的承诺。

生产发布按目标串行，而非 Git ref，避免不同 tag 同时更新同一应用。派生项目增加 staging 时，
构建应读取对应 environment 配置，并采用 `<SHA>-staging` / `<SHA>-production` 等隔离标签，
防止共用 registry 时覆盖同名镜像。

可选 `production` environment variables：

| Variable | 用途 |
| --- | --- |
| `PRODUCTION_DOMAIN` | GitHub deployment 页面展示的线上 URL。 |
| `PRODUCTION_APP_DIR` | 服务器应用目录；不填时使用 `/opt/apps/<slug>`。 |

workflow 示例构建 backend、admin（`frontend-admin/`）和 public（`frontend-public/`）三个镜像，用 commit SHA 作为不可变 tag，SSH 到服务器更新 `/opt/apps/<slug>/.env` 中的镜像引用，然后执行 `docker compose pull && docker compose up -d --remove-orphans`。备份镜像不再由模板 CD 构建。

镜像命名：

- `<registry>/<namespace>/<slug>-backend:<sha>`
- `<registry>/<namespace>/<slug>-admin:<sha>`
- `<registry>/<namespace>/<slug>-public:<sha>`

并在 `deploy/vps-traefik/docker-compose.yml` 中定义对应服务。

## 环境变量管理

- 使用平台密钥管理工具保存敏感信息。
- 避免把真实密钥写入仓库。
- 为不同环境准备差异化配置，例如开发、测试、生产。
- `zata-ops` 自动加载当前 CWD 下的 `.env` / `.env.local`，所以备份 / S3 配置可以放在与应用相同的 env 文件里，但应用容器自身不再读取 S3 credentials。

## 后台任务与迁移边界

可选 VPS workflow 是 Compose 发布示例，未内置 Celery、任务排空或自动回滚。
带计费、长时间任务的派生项目应先暂停领取新任务，再等待 active / reserved / scheduled 全部为空；
队列为空不代表 Worker 空闲。状态未知或排空超时时终止发布并恢复消费，不强制停止任务。
失败回滚前也需排空新 Worker 可能已领取的任务。业务项目的服务名和容器布局不应照搬到模板。

上线前核对目标 SHA 是否包含远程 main 的已知修复，记录实际源码与镜像版本。
即使最终使用 OSS，上传和结果处理仍需非 root 用户可写的临时目录；
权限错误应快速失败，网络操作应有超时和有界退避。上游任务已完成时优先恢复已有结果，
不要盲目重新提交或重放早确认的任务，以免重复消耗额度。

验收应区分配置完成、SSH 通过、镜像拉取、任务控制预演和实际发布成功。
保持线上镜像不变的预演，不能证明新版本上线或生产故障回滚已经验证。

## 可观测性建议

- 接入集中日志平台采集 `logs/app.log`。
- 补充错误告警策略。
- 针对关键任务建立成功率与耗时监控。
- 在维护操作前用 `zata-ops dashboard` 快速查看项目健康状态。
