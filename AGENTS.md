# AI Agent Entry Guide

本文件是仓库的**跨工具 AI 入口适配层**，不是规范正文。
统一规范源在 `docs/ai-standards/`，详细后端架构权威文档仍在 `docs/architecture/system-design.md`。

## Read Order

若仓库根目录存在 `AGENTS.local.md`，先读取本机补充指令；本地提示词约定见 `docs/ai-standards/index.md`。

任何任务都先读：

1. `docs/ai-standards/index.md` — 规范地图与权威关系

然后根据任务类型按需补读下表对应的页面，**不要无差别地一次性读完所有标准页**。

## When To Read Which Standard

| 标准页 | 何时必须读 | 何时可以跳过 |
|---|---|---|
| `docs/ai-standards/index.md` | 任何任务开始时；需求、方案与任务规划讨论时核对其中的 ROI 原则 | 永远不跳过 |
| [共享 Checks](docs/ai-standards/checks/index.md) 与项目索引（若有） | 实现或审查变更时先看索引，按风险选条目，交付前核对证据。修复后按索引自动回传可共享的通用检查，汇报同步结果 | 纯问答、无行为描述变化的排版 |
| `docs/ai-standards/architecture.md` | 新增/修改 `src/backend/` 下的模块、调整跨层依赖、新增 engine 或 infrastructure 实现、新增对外 HTTP/CLI 入口；设计或评审公共入口、共享模型、跨模块文件格式时核对共享契约边界 | 不涉及上述边界的前端、文档、测试或构建改动 |
| `docs/architecture/system-design.md` | 开始**任何**新的后端功能、新增四层之间的契约、改动 composition root、新增独立服务边界 | 已经只是小范围 bugfix 或参数调整，不动层间契约时 |
| `docs/ai-standards/code-reuse.md` | **任何**新增或修改代码前；考虑提取 helper、判断是否复制粘贴、函数参数 ≥4 个、文件接近 500 行、运行 `just lint --reuse` 之前；交付前必须完成其中的 **AI 编码自检清单** | 纯文档排版或纯配置改动且无任何代码逻辑变更 |
| `docs/ai-standards/naming.md` | 新增 Python 变量、函数、类、模块；命名风格不确定时 | `tests/playwright-e2e/` 内的 TypeScript 改动 |
| `docs/ai-standards/comments-docstrings.md` | 新增/修改公共 Python API；写模块/类/函数 docstring；做文件 I/O 涉及编码问题 | 仅改私有实现细节且不涉及公共 docstring 时 |
| `docs/ai-standards/documentation.md` | 改动公共函数签名、配置项、业务流程、API 提示或用户可见文案；新增长期文档页；更新 `mkdocs.yml` 导航 | 纯内部重构且无对外行为或文档变化 |
| `docs/ai-standards/frontend-design.md` | 新增或修改前端界面的布局、视觉、主题、组件或交互；制作需贴合产品的原型 | 不涉及界面的后端、文档或构建改动 |
| `docs/ai-standards/reliability.md` | 设计、实现、评审或排查资金与权益变更、文件上传、外部调用、后台任务、重试及故障恢复时 | 不涉及这些流程或风险时 |
| `docs/ai-standards/testing.md` | **任何代码变更开始前**；制定验证策略、收集证据或声称完成前必须重新核对；写 PRD 的 Realistic Validation Plan；**遇到测试失败或打算修改 `tests/guards/` 守卫测试时** | 仅改注释、纯文档排版或无可执行行为变化的纯配置 |
| `docs/ai-standards/tooling.md` | 选择运行命令；用户要求提交、推送或合并改动（按授权范围选择流程）；改 `justfile` / `pre-commit` / `mkdocs` / Docker 配置；处理 PRD 归档流程；处理 lint flag 或重复检测 hooks；撰写提交信息；清理本地 Git 分支 | 在已熟悉常用 `just` 命令、且本次不动工具链配置、不涉及 PR 交付时 |
| `docs/ai-standards/alembic.md` | 新增、重命名或修改 Alembic migration；检查迁移链或 `down_revision` | 不涉及 `alembic/versions/` 时 |

`tests/playwright-e2e/` 是独立 TypeScript/Node 包，遵循该目录自己的 `README.md`，不强制套用 Python 规范。

## Critical Summary

- 需要分支的任务，若当前目录未明确分配给本任务作为独立 Git worktree，则先创建独立 worktree，再修改、验证和提交。优先使用仓库提供的 `just worktree <branch> enter_shell=false`（非交互终端默认自动跳过子 shell），仓库未提供该命令时用 `git worktree add`。原地切换分支或更新原目录当前检出的分支须经用户明确授权。详见 [并行会话的 Worktree 隔离](docs/ai-standards/tooling.md#并行会话的-worktree-隔离)。
- 每次需求、方案与任务规划讨论默认评估 ROI，考虑当前收益、实施及维护成本和更低成本的替代方案，优先推荐最小有效方案；不强行量化，可选改进说明触发条件。详见 `docs/ai-standards/index.md` 的「讨论与规划的 ROI 原则」。
- 项目以 AI Agent 理解并执行指令为核心；不为追求 100% 规范遵守率而逐条增加程序校验或硬门禁。指令执行偏差先修正执行结果、指令与上下文，不默认转成校验器开发；详见 `docs/ai-standards/index.md` 的「Agent 指令与程序边界」。
- 后端必须遵守四层依赖方向：
  `src/backend/api/ -> src/backend/core/ -> src/backend/engines/ -> src/backend/infrastructure/`
- Python 项目优先使用 `uv` 和 `just`
- `just test` 是常规验证命令，任务要求运行时无需单独征求用户确认；提交钩子因测试标记过期而阻止提交时，直接运行 `just test` 后重试。
- 新增 Alembic migration **必须**通过 `just new-migration <slug>`（或其底层 `scripts/shared/alembic/new_migration.sh`）生成；禁止手工创建、命名或伪造秒级时间戳。生成后再仅用补丁填写 `upgrade()` / `downgrade()`，并执行 `uv run alembic heads` 确认唯一 head。
- 公共 Python API 使用 Google Style Docstrings；后端启用 Ruff `D100`–`D107`/`D419` 强制检查
- 内部注释、docstring、JSDoc/TSDoc 统一使用中文（专有名词除外）
- 用户可见提示默认使用英文；双语界面中中文页可以保留英文，英文页不得出现中文界面文案，除非当前需求明确要求中文演示。沿用已有国际化约定；内部日志和团队维护文档默认中文。调用方按状态或错误标识处理，不匹配提示文字；详见 `docs/ai-standards/documentation.md` 的「用户提示与内部内容的语言」。
- 前端启用 `eslint-plugin-jsdoc` 强制公共函数/类/方法写 JSDoc/TSDoc（当前 warn，逐步升级 error）
- Python 文本文件 I/O 必须显式写 `encoding="utf-8"`
- 变量命名必须具有来源、类型或状态语义，避免 `data`、`item`、`res`
- 新增或修改代码前先搜索现有实现；禁止复制粘贴后微调，参数超过 4 个时收敛到对象
- **「提交」只做本地提交，「提交合并」默认通过 PR 合并。** 未经用户授权，不主动暂存、提交、推送或发起 PR。单说「提交」时，验证、暂存并在本地提交后停止。用户要求「提交合并」或「提交并合并」时，继续推送任务分支、创建或复用 PR，满足仓库条件后合入远端目标分支，无需逐步重复确认。用户明确限定范围时按其要求执行。详见[对话中的 PR 交付](docs/guides/ai-pr.md)。
- 收尾时检查并及时清理已合并或过期且没有待保留改动的本地分支；squash/rebase merge 需核验 PR/MR 合并状态，不能只看提交祖先关系；有未合并工作或状态不明时保留。不要自动删除远端分支，详见 `docs/ai-standards/tooling.md` 的「本地分支清理」
- 提交信息统一用英文并遵循 Conventional Commits（`type(scope): subject`，标题 ≤ 72 字符，正文解释 why），详见 `docs/ai-standards/tooling.md` 的 Commit Messages 小节
- 单代码文件非空行不超过 1000 行；`just lint` 会对此发出警告
- 随手想法先落 `tasks/inbox/`：只在**想法边界**捕获（用户明确要求，或话题收敛到可开 PRD 的状态），条目 = 用户原话逐字**引用** + 标注为 `AI 派生` 的背景块，**只追加**到 `tasks/inbox/ideas.md`（禁止改写已有条目）；AI 维护 `tasks/inbox/summary.md` 做总结；想法成熟后用 PRD 流程升级到 `tasks/pending/`。详见 `docs/guides/idea-inbox.md`
- 执行 `tasks/pending/` 下任何 PRD 前先 `just prd start <prd-file>` 领取执行锁（知道工具名就 `--tool` 自报）；若报告他人新鲜锁，立即停止并向用户报告持锁者，不要继续实现。详见 `docs/ai-standards/tooling.md` 的 PRD 执行锁小节
- 自动验证与自动修复应在请求人工审阅前完成；人工明确接受、合并、关闭或接管后，按其决定收尾，不因旧失败、标签或证据空缺重新启动验证；新改动、具体缺陷或用户明确要求才触发相关验证。详见 `docs/ai-standards/testing.md` 的「自动验证与人工介入的边界」。
- PRD 正常交付时生成验证计划、收集证据；独立 verifier `PASS` 后勾选有证据的非人工项、完成 Final Reconciliation 并归档。验证确实受阻时允许**阻塞归档**：保留执行侧空框，横幅写 `⏸️ 验证阻塞`，并在 Final Reconciliation 填非空 `Validation blocker` 与 `Validation follow-up`；不得代勾、改写 `[~]` 或称为待人工验收。**归档只代表代码落地**，不等于验证或人工验收完成。阻塞项补验后回到正常 `🧍 待人工验收 / ✅ 已验收` 路径；人工验收若发现 PRD 自身 oracle/范围未达成则重开，需求变化则新开关联 PRD。PR 流程仍须呈递 §9.1 与证据，阻塞 PRD 不因 merge 变成已验收
- 禁止为了可测性修改生产代码：不得为了让测试或负控能变红而往 `src/`、前端 app 加故障注入开关、失败模式、test-only 配置项、计数器或观测钩子；无法变红时记 `negative_control: not feasible — <原因>`
- verifier finding 必须分 `BLOCKER` / `NON-BLOCKING` / `SECURITY`，只有 `BLOCKER` 触发重跑；验证最多 2 轮，之后交人决定，不开第 3 轮
- PRD 必须包含 Realistic Validation Plan，验收清单需覆盖最高可行保真度的真实入口验证，或说明无可执行行为变更
- 前端截图必须标注验证层级；临时预览页、直接渲染组件或手工注入状态仅属于 `component preview`，不得称为真实验证。涉及 Dialog、Portal、父级布局或用户流程时，验收证据必须保留对应生产边界；无法走真实入口时必须披露限制
- 变更代码时同步更新 `docs/` 与 `mkdocs.yml`
- 守卫测试（`tests/guards/`，文件头标注"守卫测试（guard test）"）失败时，修复触发它的源代码或配置，不要修改守卫测试本身让测试通过；仅当约定本身变更时才改守卫测试，并同步更新对应文档。修改 `tests/guards/**` 需 `GUARD_UPDATE_ACK=1 git commit`。新增守卫测试按被测对象归位：守护 upstream-owned 代码（`hooks/shared`、`scripts/shared` 等）的放 `tests/guards/shared/`（随 sync 分发），守护项目自有对象的放根目录
- 新增给密钥类的配置变量（密钥别名、端点注册信息等）应放到 `config.toml`，实际密钥值仍由 `.env/.env.local` 注入；默认 env 未填写时，配置加载仍须正常完成
- `.env.example` 按默认启用状态表达必填性：默认流程必填的变量保留未注释；可选功能或发布流程才需要的变量保持注释，仅作提示。密钥变量真实值始终留空；默认流程必填的密钥变量用未注释空值（如 `MODEL_API_KEY=`），可选密钥变量用注释形式（如 `# OPTIONAL_API_KEY=`）。
- 需要调用大模型的项目，用 `.env` 的 `MODEL_BASE_URL` / `MODEL_API_KEY` / `MODEL_NAME` 三件套声明端点，经 `load_primary_model_settings()` 读取；模板提供轻量 OpenAI 兼容 HTTP 执行适配，但不维护 provider 目录，派生项目可在既有端口替换实现。详见 `docs/guides/configuration.md`
- `tests/playwright-e2e/` 是独立 TypeScript/Node 包，使用 `pnpm`，不强制套用 Python SSA 命名规范

## Maintenance Rule

- 共享规范优先写入 `docs/ai-standards/`，不要把长篇规则重新复制回本文件
- 新增标准页时，同时在上方 **When To Read Which Standard** 表中加一行触发条件，保持入口可路由
