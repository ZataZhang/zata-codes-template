# 新项目初始化清单

复制后，在第一次业务改造前和项目负责人确认首版要走通的用户流程。把下表的「待定」改成「保留、替换、移除、暂缓」之一，并记录入口或理由。暂缓项写明何时再决定。清单用于记录选择，修改表格不会改变代码或配置。

## 能力盘点

| 能力 | 模板交付状态 | 本项目决定与依据 |
| --- | --- | --- |
| 前台与品牌 | 包含首页、功能和定价示例，以及登录后的 `/app/dashboard` 和 `/app/settings`。核对导航、文案、标识、双语资源和页面元数据 | 待定 |
| 管理后台 | `/sign-in` 登录后默认进入 `/users`。按角色提供组织、账号、注册、Agent 和运行管理。外观设置保存在浏览器 | 待定 |
| 账号与会话 | 前后台会话分离。确认注册策略、管理员初始化和是否需要 OIDC | 待定 |
| 数据库与缓存 | 默认使用 PostgreSQL 和 Redis。复制时准备项目数据库，运行时需提供连接配置 | 待定 |
| Agent、Skill 和 Run | 包含后端接口及管理入口。若首版只需调用模型，单独评估编排、审批和追踪的去留 | 待定 |
| 模型调用 | 提供 OpenAI 兼容适配。调用前配置 `MODEL_BASE_URL`、`MODEL_API_KEY`、`MODEL_NAME`，确认实际服务商 | 待定 |
| A2A 和 MCP | 分别核对入站发布与出站授权。A2A 默认不允许外部主机，MCP 默认关闭 | 待定 |
| 沙箱 | 含运行时代码。按需要配置执行后端、镜像或外部服务凭据 | 待定 |
| 对象存储 | 模板的 `project-capabilities/` 目录不随项目复制。需要时从模板单独引入并验证 | 待定 |

## GitHub 协作设置

绑定 GitHub 远端后，运行 `just github-init` 预览[仓库默认设置与标签](github-issues.md)。确认仓库名、Projects、Wiki 和分支清理策略后用 `just github-init --apply` 应用。每份克隆可另行[安装 main 推送保护](pr-merge.md)。

## 首次交付前

1. 参照[配置指南](configuration.md)在本地填写 `DATABASE_URL`、`REDIS_URL` 和需要的凭据。清单只记录变量名。用 `just sync dev` 安装依赖，运行 `just run`。
2. 从真实登录入口走通首版主流程，检查默认落点、角色权限、刷新和退出。未配置的外部能力标明验证限制。
3. 按[重构与行为保留](../ai-standards/checks/engineering/refactoring.md)处理替换和移除项。同步检查旧链接、后台任务、配置、依赖、测试及文档，保留仍被调用的共享实现与历史迁移。
4. 运行 `just test` 和受影响前端的构建、端到端用例。首次运行 Playwright 前先执行 `just e2e-install`，再用 `just e2e tests/smoke/admin-sign-in.admin.spec.ts` 验证后台。将验证结果和待处理事项记入首次交付说明。
