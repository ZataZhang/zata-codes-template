# 配置说明

## `.env.example` 与必填变量

`.env.example` 中未注释的变量会进入默认环境，应仅用于默认流程必填项；可选功能或独立发布流程才需要的变量保持注释，并注明启用条件。密钥即使必填也只能提供空值，不能把真实凭据或可用默认值写入示例。密钥属性决定值如何保护，是否必填决定变量是否默认启用。

模板本身不启用模型调用、E2B 沙箱或 OTLP 外部上报，因此对应变量默认保持注释；派生项目启用这些能力时，再在本地 `.env.local` 中取消注释并填写。

本项目通过 `src/backend/infrastructure/config/settings.py` 中的 `AppSettings` 统一管理配置，并组合多个子配置模型，实现工程化的配置分层。

## 配置来源优先级

总优先级从高到低：

1. 进程环境变量（包括显式空值）
2. `.env.local`
3. `.env`
4. Nacos JSON 或 text/dotenv（配置了地址时）
5. `config.toml`
6. 代码默认值

## 关键配置模块

- **应用层配置**：应用名、日志级别、日志目录。
- **数据库配置**：后端类型、主机、端口、库名、驱动。
- **可观测性配置**：指标/请求 ID 开关、服务名、日志格式。
- **认证配置**：初始管理员种子、会话窗口，以及可选的 admin/public OIDC 客户端。
- **HTTP 安全配置**：请求体上限、API 限流、生产 Cookie 安全属性。
- **主模型配置**：调用大模型所需的端点三件套（见下节，按需启用）。
- **A2A 配置**：Agent Card 对外 origin、经批准的出站主机名单与可选加密密钥别名。
- **基础设施配置**：Redis 等（派生项目按需扩展）。

## 常用实践

- 推荐在 `.env` 中存放密钥与敏感信息。
- 推荐在 `config.toml` 中维护非敏感默认项。
- 所有业务代码统一从 `config` 实例读取，不直接散落调用 `os.getenv`。
- 生产安全项的阈值与代理边界见[API 与部署安全基线](security.md)。

## OIDC 企业账号登录

admin 与 public 的 OIDC 客户端分别配置；协议包不自动读取环境变量，宿主配置加载器将值显式传给客户端。配置完整后显示对应登录入口；`*_OIDC_ENABLED` 默认为 `true`，但 issuer、client ID、client secret、callback URI 任一为空时，该入口不可用。显式设为 `false` 也会关闭入口。配置不完整不会阻断服务启动，也不会影响原有密码登录。

| 环境变量 | 用途 | 配置要求 |
|---|---|---|
| `ADMIN_OIDC_ENABLED` | 管理端 OIDC 开关，默认 `true` | 设为 `false` 可显式关闭 |
| `ADMIN_OIDC_ISSUER` | 管理端身份中心 issuer | 使用该 OIDC issuer 的准确 URL |
| `ADMIN_OIDC_CLIENT_ID` | 管理端 confidential client ID | 与身份中心客户端配置一致 |
| `ADMIN_OIDC_CLIENT_SECRET` | 管理端 client secret | 只从环境或密钥管理系统注入，不写入代码或文档 |
| `ADMIN_OIDC_CALLBACK_URI` | 管理端 callback | `https://<admin-origin>/api/admin/auth/oidc/callback` |
| `USER_OIDC_ENABLED` | 前台 OIDC 开关，默认 `true` | 设为 `false` 可显式关闭 |
| `USER_OIDC_ISSUER` | 前台身份中心 issuer | 可与 admin 相同或不同；必须与该客户端实际 issuer 一致 |
| `USER_OIDC_CLIENT_ID` | 前台 confidential client ID | 与身份中心客户端配置一致 |
| `USER_OIDC_CLIENT_SECRET` | 前台 client secret | 只从环境或密钥管理系统注入 |
| `USER_OIDC_CALLBACK_URI` | 前台 callback | `https://<public-origin>/api/auth/oidc/callback` |
| `AUTH_ADMIN_BOOTSTRAP_EMAIL` | 种子平台管理员邮箱 | 配置为身份中心已验证、且唯一对应的管理员邮箱，供首次绑定使用 |

本地 TOML 也可在 `[admin_oidc]` 与 `[user_oidc]` 设置 `enabled`、`issuer`、`client_id`、`client_secret` 和 `callback_uri`。常规部署建议把 issuer、client ID、callback 放入 TOML 或环境变量，把 secret 仅放在 `.env.local`、容器环境或密钥管理系统中；配置来源仍遵循本页前述优先级。`.env.example` 提供空密钥示例，不包含可用凭据。

身份中心客户端须逐字注册相应 callback URI，且前端开发代理、生产反向代理必须保留 `/api/.../oidc/callback` 路径。首次上线时先确认管理端和前台各自的 origin、HTTPS 与 Cookie `Secure` 设置；admin 与 public 可以使用不同客户端，也可指向同一 issuer。

`AUTH_ADMIN_BOOTSTRAP_EMAIL` 不会从用户名推断；没有可匹配邮箱的种子管理员无法通过邮箱首绑。管理员被首次绑定后，后续 OIDC 登录按稳定 `(issuer, subject)` 匹配，邮箱变化不自动解绑或改绑。管理员禁用和解绑是本地账户操作，不等同于身份中心停用或全局登出。详见[认证与会话逻辑](../architecture/authentication.md)和[OIDC 企业账号登录指南](oidc.md)。

## Nacos 启动配置与本地开发

本地开发继续使用 `.env.local`；未配置 Nacos 地址时不会连接外部配置服务。
部署时可只在进程环境中提供 Nacos 连接参数，其余应用配置由 Nacos JSON 或 text/dotenv 提供。
程序先合并 `.env` / `.env.local`（进程已有的变量优先，包括空字符串），再解析本地
`[config_provider]` 与环境变量中的连接信息，读取一次 Nacos，补充尚未声明的环境变量，
最后创建全局 `AppSettings` 并校验各子配置。数据库引擎、迁移、Redis 等依赖在此后初始化。
读取失败或文档无效会阻止启动，避免用默认值连到错误的数据库。

```dotenv
NACOS_SERVER_ADDR=https://nacos.example.com
NACOS_USERNAME=application-reader
NACOS_PASSWORD=由部署环境提供
NACOS_NAMESPACE_ID=my-app-staging
NACOS_GROUP=MY_APP
NACOS_DATA_ID=my-app-runtime.json
```

基础 URL 只填协议和域名，客户端自动请求 `/nacos/...` 路径，通过 HTTPS 443 访问。
`host:port` 格式仍选择 Nacos Python SDK，需要 gRPC 9848 可达。Namespace 必须填写实际 ID，
留空表示 public；Group / Data ID 必须与 Nacos 配置完全一致。
连接参数只能来自本地环境及 TOML，远端文档不能包含 `NACOS_*`、`PROVIDER`、
`CONFIG_PROVIDER`，或通过 `nacos_username_env` / `nacos_password_env` 指定的凭据变量。
这些限制保证连接信息不依赖尚未读取的远端文档。

Nacos 可选择 `text` 类型，一行一个环境变量，正文遵循 dotenv 语法：

```dotenv
APP_NAME=my-app-staging
DB_HOST=database.internal
DB_PORT=5432
REDIS_URL=redis://redis.internal:6379/0
OBSERVABILITY_ENABLED=false
MCP_ALLOWED_HOSTS='["app.example.com"]'
runtime_config='{"feature_flags":{"new_flow":false}}'
```

变量名使用大写环境变量名；`runtime_config` 是唯一允许的小写特殊键，值必须是 JSON 对象。
支持注释、引号、空值和引号内多行值，不展开 `${VAR}`；重复键、未赋值键、非法语法和 NUL 均拒绝。
Data ID 后缀不决定解析格式；沿用现有 ID 时无需改连接配置。

也兼容原有 JSON 类型，使用与 `.env.local` 相同的大写环境变量名：

```json
{
  "APP_NAME": "my-app-staging",
  "DB_HOST": "database.internal",
  "DB_PORT": 5432,
  "REDIS_URL": "redis://redis.internal:6379/0",
  "OBSERVABILITY_ENABLED": true,
  "MCP_ALLOWED_HOSTS": ["app.example.com"],
  "runtime_config": {
    "feature_flags": {"new_flow": false}
  }
}
```

字符串保持原文，不执行 `${VAR}` 展开；数字、布尔、列表和对象编码成环境变量字符串，
随后由现有 Settings 校验转换。`null` 不合法；不需要覆盖时省略该键，空字符串表示显式空值。
任意派生项目的环境变量名也可使用，未知变量是否消费由派生项目的 Settings 决定。
选择 JSON 类型时使用 JSON 正文；dotenv 正文选择 `text` 类型。损坏的 JSON 不会回退解析为 dotenv。

启动配置按进程读取一次，修改 Nacos 后需要重启所有消费进程。当前应用装配不订阅更新，
`NACOS_POLL_INTERVAL_SECONDS` 仅供显式使用底层 provider 订阅接口的派生实现使用。
`runtime_config` 是可选的对象，作为启动快照暴露给 `app.state.runtime_config`；
未启用 Nacos 时仍从本地 TOML 的 `[runtime_config]` 读取。旧的纯运行时 JSON 文档需要将业务键
移入 `runtime_config`，顶层只放大写环境变量名。

数据库、API Key 等敏感配置应通过部署环境或密钥管理系统提供，做法见下节「密钥与 OpenBao」；
如果存入 Nacos，拥有该配置读取权限的账号可以获取其值。Nacos 连接账号应使用应用只读账号。
Nacos 文档中出现疑似密钥的键时，启动日志会记录一条警告，只列键名、不输出值，也不阻断启动：
键名最后一段为 `PASSWORD`、`PASSWD`、`SECRET`、`TOKEN`、`KEY`、`CREDENTIAL(S)`，
或值是内嵌账号密码的 URL（如 `postgresql://user:pass@host/db`）。
加载器复用现有 provider 的认证、读取、文档解析和关闭逻辑，不在日志中输出配置正文。
本地 `.env.local` / 容器环境的同名项会覆盖 Nacos，因此线上不要保留不必要的旧覆盖项。

`NACOS_SERVER_ADDR` 接受 `host:port`。生产 Compose 的后端只加入项目私有 `backend-app` 网络，
不再加入共享 Traefik / Dokploy 网络。若 Nacos 运行在另一个容器中，应将它接入受控的项目私有网络，
或配置后端可达的私网地址。Nacos 客户端还需要 gRPC
端口 `9848` 可达；不要把该端口作为 HTTP 路由代理。`NACOS_USERNAME`
和 `NACOS_PASSWORD` 应使用专门的应用账号，并只授予目标 Namespace / Group / Data ID 的读取
权限；它们与 Nacos 服务容器自身的 `NACOS_AUTH_TOKEN`、identity key/value 是不同凭据。


## 密钥与 OpenBao

新应用按应用和环境隔离配置。以 `my-app` 的开发环境为例：

- Nacos 使用独立的 Namespace ID `my-app-dev`、Group `MY_APP` 和 Data ID `my-app-runtime.json`。每个环境使用独立账号，只允许读取目标文档。
- OpenBao 默认把同一应用、同一环境的密钥放在一条 KV v2 记录 `kv/<环境>/<应用>/runtime` 中。开发环境使用 `kv/dev/my-app/runtime`，字段与环境变量同名大写，包括 `NACOS_PASSWORD`。读取身份只授权对应环境的记录。
- 读取记录会取得全部字段，回滚也以整条记录为单位。局部更新用 `kv patch` 保留其他字段。消费者权限不同或必须独立轮换、回滚时再拆分。已有应用保留原路径和字段映射，迁移另行安排。

Nacos 保存普通配置，密钥由 OpenBao 保管。两者都以**同名环境变量**进入应用，应用代码不需要区分来源：
进程环境变量优先于 Nacos，因此 OpenBao 注入的值会覆盖 Nacos 中的同名项。

| 放 Nacos | 放 OpenBao |
| --- | --- |
| `APP_NAME`、`DB_HOST`、`DB_PORT`、开关、阈值、公开地址 | `NACOS_PASSWORD`、`POSTGRES_PASSWORD`、`MODEL_API_KEY`、`*_CLIENT_SECRET`、对象存储密钥 |
| 不含账号密码的 `REDIS_URL` | 内嵌账号密码的 `DATABASE_URL`、`REDIS_URL`（整条 URL 作为一个密钥） |

判断标准：值泄露后需要立即更换的放 OpenBao。连接 Nacos 的 `NACOS_PASSWORD` 也放 OpenBao，
这样部署环境中只剩不敏感的 Nacos 地址、Namespace、Group 和 Data ID。

### 通过 Dokploy Secrets Providers 注入

Dokploy v0.30.0 起支持在部署时从 OpenBao 读取密钥。值不存入 Dokploy 数据库，界面上只显示引用。
`docker-compose.dokploy.yml` 的后端通过 `env_file: .env` 读取 Environment 面板，无需修改 Compose。

1. 在 OpenBao 的 KV v2 中选择挂载点 `kv`，将生产密钥写入 `prod/my-app/runtime`。
2. 为 Dokploy 签发只读 token：策略只授予该应用路径的 `read`（界面自动补全另需 metadata 路径的 `list`），
   并用 `token_bound_cidrs` 限定 Dokploy 服务器的 IP，配置有效期和轮换提醒。长期部署可使用[周期令牌和服务器自动续期](openbao-deployment-renewal.md)。
3. Dokploy → Settings → Secrets → Add Provider，选择 HashiCorp Vault / OpenBao，填写名称（如 `prod-openbao`）、
   OpenBao 地址、上一步的 token 和 KV Mount，测试连接后分配给项目。
4. 在应用的 Environment 面板中，不敏感项直接填写，密钥只写引用：

```dotenv
NACOS_SERVER_ADDR=https://nacos.example.com
NACOS_USERNAME=my-app-prod-reader
NACOS_NAMESPACE_ID=my-app-prod
NACOS_GROUP=MY_APP
NACOS_DATA_ID=my-app-runtime.json

NACOS_PASSWORD=${{vault.prod-openbao.prod/my-app/runtime:NACOS_PASSWORD}}
DATABASE_URL=${{vault.prod-openbao.prod/my-app/runtime:DATABASE_URL}}
MODEL_API_KEY=${{vault.prod-openbao.prod/my-app/runtime:MODEL_API_KEY}}
```

引用格式为 `${{vault.<Provider 名称>.<KV 路径>:<字段>}}`。引用的密钥不存在时部署失败，不会注入空值。
[Dokploy Secrets Providers](https://docs.dokploy.com/docs/core/secrets-providers)

注意事项：

- **轮换需重新部署**：OpenBao 中的值更新后，在 Dokploy 重新部署才会生效；Nacos 配置变更按上节说明重启进程。
  轮换数据库密码或 Nacos 读取密码按「先新增、再切换、最后废弃」执行：先在数据库或 Nacos 侧新增密码（或新账号）并保留旧凭据，
  再更新 OpenBao 并重新部署，确认所有实例已用新值建立连接后，最后废弃旧凭据。不要先改服务端密码再更新 OpenBao，
  否则两步之间应用会因旧凭据失效而连接失败；Nacos 若不支持单账号多密码，用新只读账号完成切换后再删除旧账号。
- **迁移与值保真**：迁移 `DATABASE_URL`、加密密钥等值时先保持原值，把密码轮换留到独立变更，比较时区分「未设置」与空字符串。
  Compose 变量插值可能让 `docker compose config` 的展示文本（例如 `$` 的数量）与容器实际收到的值不一致
  （[Compose 插值规则](https://docs.docker.com/compose/how-tos/environment-variables/variable-interpolation/)）。
  切换前后在内存中比较新旧容器实际环境值的比对结果（只记录是否一致，不打印值），不要按展示文本回头修改 OpenBao。
- **故障时的行为**：运行中的容器已持有注入的环境变量，OpenBao 暂时不可用或封存（seal）通常不影响其运行，
  但后续重新部署会因 Dokploy 拉取不到密钥而失败。Nacos 不可达时新进程拒绝启动，已在运行的进程继续使用内存中的配置。
  本地 `just run` 在映射字段已有非空本地值时不访问 OpenBao，需要取密而 OpenBao 不可达或登录失效时会阻止启动。
- **网络边界**：Dokploy 服务器需能访问 OpenBao；不要为此把 OpenBao 暴露到公网，应走私网或 WireGuard 等受控通道。
- **落盘与可见范围**：Compose 部署时 Environment 面板会写成服务器上的 `.env`，取出的值是否落盘以实际部署为准；
  能在服务器执行 `docker inspect` 或管理 Dokploy 的人可以看到注入的值，应按 OpenBao 管理员的标准保护这些入口。
- **最小权限**：每个应用使用独立的 OpenBao 路径、Dokploy Provider token 和 Nacos 只读账号，不共用。

### 本地开发登录与自动取密

本地默认使用 `.env.local`。设置 BAO_ADDR 后，`just run` 的后端入口从 OpenBao KV v2 补齐映射字段中缺少或为空的凭据。进程环境优先于 dotenv，非空本地凭据优先于远端值。

`just run backend` 委托给 `scripts/dev/run_backend.py`。复制运行入口到隔离目录时须同时携带该脚本；端口仍由 `.env.run-state` 管理，启动器保留传入的 `PORT`。

先安装 OpenBao CLI（`bao`），在项目的 config.toml 中填写明确的开发路径与字段映射：

```toml
[development_secrets]
mount = "kv"
path = "dev/my-app/runtime"

[development_secrets.fields]
NACOS_PASSWORD = "NACOS_PASSWORD"
MODEL_API_KEY = "MODEL_API_KEY"
```

字段左侧为应用已有的环境变量，右侧为 KV 记录字段。可以映射数据库连接串、对象存储凭据或其他提供方密钥。应用自定义 Nacos 密码变量名时，应同步映射对应名称。未映射的 KV 字段不会注入应用。

在 .env.local 配置本机入口：

```dotenv
NACOS_SERVER_ADDR=https://nacos.example.com
NACOS_USERNAME=my-app-dev-reader
NACOS_NAMESPACE_ID=my-app-dev
NACOS_GROUP=MY_APP
NACOS_DATA_ID=my-app-runtime.json
BAO_ADDR=https://bao.example.com
BAO_TOKEN_PATH=~/.config/my-app/openbao-token
# 私有 CA 可配置 BAO_CACERT=/path/to/ca.pem
```

首次或登录过期时执行 `just dev-login YOUR_USERNAME`，按 CLI 提示输入密码。登录态由 bao CLI 保存；请在受限的本机目录存放 Token。平时继续 `just run` 或 `just run backend`，重启时读取最新凭据。CLI 沿用本机 HTTPS 代理配置。

### 个人开发会话续期

当后端启动需要从 OpenBao 取密时，启动器先查 `BAO_TOKEN_PATH` 中的登录态，只为可续期的 Userpass 会话请求续期。显式 `BAO_TOKEN`、AppRole 和纯本地启动不参与自动续期。续期失败会提示，仍尝试正常读取，不输出令牌。登录缓存应按实例分开保存。

期限由服务端决定。团队采用 7 天有效期、首次签发起最多 30 天的策略时，需在到期前启动后端才能延长会话。持续运行没有后台续期。超过期限或策略变更后，重新执行 `just dev-login YOUR_USERNAME`。

项目自己的后台任务入口可复用 `uv run python scripts/dev/run_backend.py "YOUR_WORKER_COMMAND"`。启动器会清除传给业务子进程的 BAO_TOKEN 和 VAULT_TOKEN 环境变量。密钥只注入进程环境，管理员或同一用户仍属于受信任边界。

映射字段缺失、读取失败或登录失效会阻止需要取密的后端命令启动。所有映射值已由本地提供时无需访问 OpenBao。Docker 部署继续使用上面的 Dokploy Secrets Provider。

### 给已有开发账号追加权限

由运维为应用创建仅含目标开发路径 read 的策略，再追加到个人账号的现有策略列表。使用 operator 时先核对实际权限；若其可管理应用 ACL/AppRole，可通过限定目标用户的短时管理 AppRole 读取账号并更新 policies 子接口。保留现有策略与账号设置，操作后重新个人登录验证新增路径、已有应用和未授权环境的权限，再清理临时角色、策略与会话。具体实例凭据和管理命令由运维仓库维护。


## 主模型配置

需要调用大模型的项目，在 `.env` / `.env.local` 声明端点三件套：

| 环境变量 | 作用 | 说明 |
|---|---|---|
| `MODEL_BASE_URL` | OpenAI 协议端点 | 通常以 `/v1` 结尾 |
| `MODEL_API_KEY` | 端点密钥 | 无需鉴权的本地端点（Ollama / vLLM）也要填占位值 |
| `MODEL_NAME` | 模型 id | 原样发送给端点，自带斜杠的写法（如 `anthropic/claude-3.5-sonnet`）同样可用 |

示例：

```bash
MODEL_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
MODEL_API_KEY=sk-xxxx
MODEL_NAME=qwen3-max
```

用 `load_primary_model_settings()` 读取：

```python
from backend.infrastructure.config.settings import load_primary_model_settings

primary_model_settings = load_primary_model_settings()
if primary_model_settings is not None:
    chat_model = ChatOpenAI(  # 或 openai.OpenAI(...)，模板不限定 SDK
        base_url=primary_model_settings.base_url,
        api_key=primary_model_settings.api_key.get_secret_value(),
        model=primary_model_settings.model_name,
    )
```

规则：

- 三项必须同时填写或同时留空。只填一部分会抛 `PrimaryModelConfigError` 并列出缺失的变量名——
  静默回退会让调用方在真正发请求时才收到含义不明的 401 或 404。
- 三项都留空时返回 `None`，表示本项目不使用模型；这是模板的默认状态，不影响启动。
- `api_key` 是 `SecretStr`，取值要显式 `.get_secret_value()`，避免误打进日志。
- **模板只提供轻量 OpenAI 兼容 HTTP 执行适配，不维护 provider 目录**。在线 Agent 经
  `OpenAICompatibleAgentExecutor` 复用这三项配置；需要其他 SDK 或多个端点的项目可在既有执行端口
  替换实现或自建注册表。

## A2A 对外入口与出站对端

对外发布 Agent Card 时，在 `config.toml` 的 `[a2a]` 或部署环境设置 `A2A_PUBLIC_BASE_URL`，填写公开 origin，不带路径。例如：

```toml
[a2a]
public_base_url = "https://app.example.com"
allowed_outbound_hosts = ["approved-agent.example.net"]
allow_loopback_for_dev = false
```

生产环境使用 HTTPS。卡片 endpoint 从此配置生成，不采信请求的 Host。未填写或格式不符时，Agent Card 返回不可用；普通服务启动不受影响。本地协议验证可设置 `A2A_PUBLIC_BASE_URL=http://localhost:8000` 并显式设 `A2A_ALLOW_LOOPBACK_FOR_DEV=true`，该开关不得用于生产。

出站对端需先经组织管理员登记，再由平台管理员审批；登记时拒绝 URL 内嵌凭据、查询参数和跨 origin 的 Card/REST 地址；`allowed_outbound_hosts` 只列精确 DNS 主机名。客户端拒绝非公网 DNS 结果、重定向和 Card / REST 端点跨 origin。对端 Bearer 值只通过环境别名 `credential_env_alias` 解析，浏览器保存的是别名，数据库密文使用 `A2A_CREDENTIAL_ENCRYPTION_KEY` 加密。该密钥在 `.env.example` 中留空，不进入 `config.toml`、前端构建或运行轨迹。

## Worktree 相关环境变量

`just worktree`（底层实现位于 `scripts/shared/worktree/create.sh`）支持以下环境变量来控制新 worktree 的依赖准备行为：

- `KODA_WORKTREE_BASE_BRANCH`
  - 新 worktree 默认使用的本地基底分支，默认值为 `main`。
  - 命令行参数 `--base <branch>` 会覆盖这个环境变量。
  - `just worktree --prune` 也用同一个值作为默认比对基线（同样可被 `--base` 覆盖）。
- `WORKTREE_FRONTEND_STRATEGY`
  - `install-per-worktree`：默认值。扫描 worktree 根目录和子目录中的前端项目，并在各自目录执行锁文件驱动的依赖安装。
  - `symlink-from-main`：不重新安装依赖，而是尝试把新 worktree 中的前端项目 `node_modules` 链接到源仓库对应目录。
- `WORKTREE_SKIP_FRONTEND_INSTALL`
  - 仅在 `WORKTREE_FRONTEND_STRATEGY=install-per-worktree` 时生效。
  - 设为 `true` 后，跳过前端依赖安装步骤。
- `WORKTREE_SKIP_SUBMODULES`
  - 仓库含 `.gitmodules` 时，新 worktree 会在安装前端依赖前执行 `git submodule update --init --recursive`。
  - 设为 `true` 后跳过这一步；依赖 submodule 的前端（例如 `file:` 指向 submodule 的包）可能无法安装或构建。

对包含多个前端子项目的仓库，默认策略会覆盖类似 `demo-frontend/`、`admin-frontend/` 这类嵌套目录，而不是只处理仓库根目录。

## 数据库建库选项

`scripts/shared/template/setup_copied_database.py` 在创建 Worktree 专用数据库前，会从
`.env.local` 读取以下四个选项来控制目标方言的字符集 / 排序规则 / locale。**未设置则
使用脚本默认**，与下游业务标准一致即可无需修改。

| 环境变量 | 作用于 | 默认值 | 说明 |
|---|---|---|---|
| `DATABASE_CHARSET` | MySQL | `utf8mb4` | 新建库的字符集。 |
| `DATABASE_COLLATION` | MySQL | `utf8mb4_unicode_ci` | 新建库的排序规则。 |
| `DATABASE_LOCALE` | PostgreSQL | 空（走 cluster 默认） | 拼到 `CREATE DATABASE ... LOCALE = '<value>'`，仅在显式设置时生效。 |
| `DATABASE_ENCODING` | PostgreSQL | 空（走 cluster 默认） | 拼到 `CREATE DATABASE ... ENCODING = '<value>'`，仅在显式设置时生效。 |

### 何时需要覆盖

- **MySQL 8.0+**：脚本默认 `utf8mb4_unicode_ci` 与 MySQL 5.7 / MariaDB 默认一致，
  跨版本兼容。如项目硬编码依赖 `utf8mb4_0900_ai_ci` 或其他 collation，直接在
  `.env.local` 设 `DATABASE_COLLATION` 即可。
- **PostgreSQL**：脚本默认从 `template0` 复制，**不**主动给 `LOCALE` / `ENCODING`——
  这能避免在某些 OS locale 不匹配的环境里报错。若项目有强制 locale 需求（例如
  想用 `C.UTF-8` 走纯 ASCII 排序加速），在 `.env.local` 设 `DATABASE_LOCALE` /
  `DATABASE_ENCODING` 即可。注意 PostgreSQL 要求 `ENCODING` 与 `LC_COLLATE` /
  `LC_CTYPE` 都与 OS locale 匹配；若集群未安装该 locale 会报错。

### 不要做的

- **不要**只改 `DATABASE_URL` 而不更新字符集相关 env var——脚本会落到默认
  `utf8mb4_unicode_ci`，与迁移链期望不一致时仍会触发 `Illegal mix of collations`。
- **不要**在脚本调用后再手工 `ALTER DATABASE` 改 collation——业务修复应在校验 /
  迁移层做（参见 `just lint --reuse` 与项目自身的 `docs/architecture/system-design.md`）
  而不是在 provisioning 阶段打补丁。

## 模板同步配置

`just sync-template` 会读取 `config.toml` 中的 `[template_sync]` 表，用来决定默认模式下哪些项目路径不参与模板同步。

- `project_skip_paths`：默认跳过的项目路径，例如 `src/backend/`、`frontend-admin/`、`infra/`。
- `project_include_paths`：即使命中 `project_skip_paths` 也仍然显示的路径。

默认模式（不带 `--all`）只显示上游维护的基础设施（`justfile.shared`、`scripts/shared/*`、`scripts/build/*`、`.pre-commit-config.yaml`、`hooks/shared/*`、E2E 基础设施等）。`pytest.ini` 与 `ruff.toml` 需要承载项目自己的 markers、addopts 和 lint 例外，因此归项目所有，默认不同步。默认模式也**不显示 AI 适配层文件**（`docs/ai-standards/`、`.github/copilot-instructions.md`、`.github/instructions/`、`.cursor/commands/`、`AGENTS.md`、`CLAUDE.md`）--这些文件派生项目常会自定义，只在 `--all` 模式才作为同步候选出现。详见 `scripts/shared/template/sync_template.sh` 的 `_is_ai_adapter_file`。

运行 `just sync-template --all` 时会忽略这些项目路径过滤规则，临时查看所有模板差异。

也可以用环境变量临时覆盖：

- `SYNC_TEMPLATE_PROJECT_SKIP_PATHS`：逗号或空格分隔的跳过路径列表。
- `SYNC_TEMPLATE_PROJECT_INCLUDE_PATHS`：逗号或空格分隔的保留显示路径列表。
- `SYNC_TEMPLATE_PYTHON`：指定解析 `config.toml` 所用的 Python 解释器。

读取 `[template_sync]` 需要 TOML 解析器：Python 3.11+ 自带 `tomllib`，更低版本需装 `tomli`。脚本按 `SYNC_TEMPLATE_PYTHON` → 项目 `.venv/bin/python` → `PATH` 上的 `python3` → `python3.14`/`3.13`/`3.12`/`3.11` 的顺序挑第一个可用的。macOS 自带的 `python3` 至今是 3.9，通常由项目 `.venv` 兜底。一个都挑不到、而 `config.toml` 又确实写了 `[template_sync]` 时，脚本会**报错退出**而不是静默回退到内置默认跳过列表——否则你配的路径会被丢弃且毫无提示。

## 日志相关配置

日志位于 `logs/` 目录，默认文件为 `logs/app.log`，并通过 `TimedRotatingFileHandler` 按天切分。

## 数据库 URL 解析

`AppSettings.resolved_database_url` 支持：

- 直接使用 `DATABASE_URL`。
- 在未提供完整 URL 时，通过组件拼接生成连接字符串。

### A2A 出站凭据引用授权

部署方必须在 `config.toml` 的 `a2a.credential_bindings` 中按组织 ID、完整的已登记 endpoint URL
列出允许的环境变量别名，例如
`credential_bindings = { "org-id" = { "https://peer.example/a2a" = ["ORG_PEER_TOKEN"] } }`。
真实 token 仍由环境变量注入；空映射允许应用启动，但拒绝任何带密钥引用的登记或轮换。
组织管理员不能引用平台模型密钥或其他组织、其他对端的凭据；轮换保留相同授权校验。
模型 SSE 若未返回结束原因就关闭连接，运行会失败，已收到的部分回复不会标记为成功。
