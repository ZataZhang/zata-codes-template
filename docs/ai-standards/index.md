# AI Standards Hub

`docs/ai-standards/` 是本仓库面向 AI 编码代理的**统一规范源目录**，也是 AI 相关规则的 `source of truth`。

目标很简单：

- 把通用规范按主题拆分，而不是按工具拆分
- 让 GitHub Copilot、Claude、Cursor、Codex 等入口共享同一套规则
- 避免 `AGENTS.md`、`CLAUDE.md`、`.github/copilot-instructions.md` 之类入口文件各自膨胀成独立规范正文

首次改造派生项目时，若存在 `docs/guides/project-initialization.md`，先核对其中的能力选择。结合首版流程确认待定项，避免把样例当成业务需求。

## Source Of Truth

本目录是 AI 规范的主入口，但不是唯一的详细技术文档来源。

权威关系如下：

- `docs/ai-standards/`：AI 通用规范主入口
- `docs/architecture/system-design.md`：后端四层架构的详细权威文档
- `tests/playwright-e2e/README.md`：Playwright 包的详细适配说明

工具入口文件只做适配：

- `AGENTS.md`
- `CLAUDE.md`
- `.cursor/commands/cursor.md`
- `.github/copilot-instructions.md`
- `.github/instructions/*.instructions.md`

## Read Order

开始任务时，建议按这个顺序读取：

1. 本页
2. 与任务最相关的标准页
3. 若涉及后端新功能，再读 `docs/architecture/system-design.md`
4. 若涉及 Playwright，再读 `tests/playwright-e2e/README.md`

## 模板专用项目能力

根目录 `project-capabilities/` 保存供派生项目初始化时显式选择的组件源码与说明。它不是全局 Skill，也不进入 `skills/`、本机 Skill 安装候选、`just copy` 或模板同步产物。用户明确选择能力后，按目录内 Skill 的指引只复制选定 overlay，并在消费项目自行接入业务授权和 composition；维护约定见[项目能力目录指南](../guides/project-capabilities.md)。

## Git 交付

按 [Tooling](tooling.md) 区分本地提交与远端交付。单说「提交」只做本地提交。要求「提交合并」或「提交并合并」时，按[对话中的 PR 交付](../guides/ai-pr.md)合入远端目标分支。

## 本地提示词与私密环境信息

- 仓库根目录统一使用 `AGENTS.local.md` 保存本机补充指令；任务开始时，若文件存在，先读取，再结合共享规范执行。
- 个人偏好、私有服务器与运维入口、环境对应关系等仅保存在本地文件；共享 `AGENTS.md` 和规范页只记录通用约定，不复制具体私密内容。
- `AGENTS.local.md` 必须被 Git 忽略；创建或迁移后使用 `git check-ignore AGENTS.local.md` 确认。该文件不保存密码、token 或私钥，凭据仍使用既有安全存储。
- 这是仓库约定，不假定各 Agent 工具原生自动加载此文件；工具入口通过本页或显式引用引导读取。本地指令不覆盖更高优先级指令和用户当前明确要求。

## Checks

实现或审查变更时先看[共享 Checks 索引](checks/index.md)和项目的 `docs/checks/index.md`（若有），只读命中的主题。修复并验证故障后，按索引评估复用价值。项目特有检查留在本仓库，可共享的通用检查自动回传本地模板并同步当前项目。

## Standards Map

- [Architecture](architecture.md) — 新增或评审公共入口、共享数据模型或跨模块文件格式时，核对「共享契约与业务规则的边界」。
- [Alembic Migrations](alembic.md)
- [Code Reuse](code-reuse.md)
- [Naming](naming.md)
- [Comments And Docstrings](comments-docstrings.md)
- [Documentation](documentation.md)
- [Frontend Design](frontend-design.md)
- [可靠性与故障恢复](reliability.md) — 涉及资金、权益、上传、外部调用、后台任务或重试时必读。
- [Testing](testing.md)
- [Tooling](tooling.md)

## 讨论与规划的 ROI 原则

每次需求、方案与任务规划讨论默认评估 ROI（投入产出比），优先推荐满足当前需求的最小有效方案。

- 说明当前收益、发生频率，以及实施、验证、维护和使用复杂度带来的成本；考虑现有配置、复用或手工操作等更低成本的替代方案。
- 有可靠依据时估算节省的时间、成本或回本周期；收益不确定时明确标注假设并做定性判断，不强行量化或编造精确数字。
- 必要的正确性、安全和架构约束应计入收益，不以短期省事为由省略。
- 不为未提出的未来需求默认增加抽象、扩展点或基础设施；可选改进说明触发条件，不默认纳入本次实施范围。
- 根据讨论规模简短给出「现在做、缩小范围做、暂缓」的判断及理由；无需为每次回答增加固定表格、评分或程序门禁。

## Agent 指令与程序边界

本项目以 AI Agent 理解并执行指令为核心，不以通过程序强制 Agent 100% 遵守全部规范为目标。不要把每一条 skill、模板或交付要求都转成校验器、解析器、守卫测试或硬门禁，使 Agent 工作流逐渐变成由程序逐项控制的软件工程流程。

发现交付偏差时，先区分执行方没有遵守清晰指令，还是指令、上下文或流程设计存在歧义。前者应修正交付并改善执行，后者应简化和统一规范；不要默认归因为「缺少程序验证」，也不要默认提出新增校验器。

验证用于证明产品行为、真实入口和必要的安全边界，而不是替代 Agent 对规范的理解与判断。新增程序约束必须有独立的产品正确性或安全需求依据，不能仅以「防止 Agent 再次漏掉一条规范」为理由。既有验证按其现有约定执行，本原则不要求删除已有测试或门禁。

在产品内的 AI Agent 与对话能力中，同样遵循这条边界：**禁止用正则表达式或关键词词表代替模型理解自然语言意图**。自然语言指令识别、语义路由与信息抽取（例如用户用口语要求“记住 / 修改 / 遗忘”某条信息）应交给模型通过受控工具调用或结构化输出完成；程序代码只守住确定性的硬边界（身份与权限隔离、路径约束、容量与计费上限、事务提交、显式 `/command` 语法及高确定性凭据防泄露），不枚举口语句式替模型做自然语言解析。

## 自动闭环与人工决定

自动验证与修复应在请求人工审阅前完成。人工明确接受、合并、关闭或接管后，按其决定收尾；旧失败记录、标签或证据空缺不自动触发补验。只有新改动、具体缺陷或用户明确要求才启动相关验证。具体边界见 [Testing](testing.md#自动验证与人工介入的边界)。

## When To Update This Hub

以下情况应同步更新本目录：

- 架构边界或依赖方向发生变化
- 命名、Docstring、编码或注释规范发生变化
- 常用命令、工具链或验证流程发生变化
- 新增一类长期维护的技术子树，例如新的前端约束或新的测试栈

## Maintenance Rules

- 优先修改本目录中的主题页，再同步各工具入口
- 入口文件应保持简短，只保留最关键的高信号摘要
- 不要把一整份长文复制到多个入口文件中
- 若新增主题页，同时更新 `mkdocs.yml` 导航和相关入口文件引用
