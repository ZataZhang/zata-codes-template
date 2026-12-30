# Tooling Standards

## 并行会话的 Worktree 隔离

- 需要分支的任务只有在当前目录已明确分配给本任务作为独立 Git worktree 时，才可直接使用该目录。否则先按仓库文档使用 `just worktree <branch> enter_shell=false`（非交互终端默认自动跳过子 shell）创建独立 worktree，仓库未提供该命令时用 `git worktree add`，再在那里修改、验证、暂存、提交和处理 PR。无需探测是否有其他会话正在使用原目录。
- 原目录当前检出的分支由用户管理。原地切换分支或执行会更新原目录当前检出分支和工作文件的操作，须经用户明确授权。这包括 PR 合并后快进本地默认分支。可刷新远端跟踪引用来核验合并。
- 常规任务收尾只清理本任务创建的 worktree 和分支。清理前确认改动已合入目标分支、worktree 干净且无后续工作。其他会话或 KedaCode 管理的 worktree 由其所有者或明确授权的清理任务按仓库流程处理。

## Environment Example Files

`.env.example` 使用是否启用来表达默认配置要求，而不是按变量是否敏感决定是否注释：

- 默认流程必填的变量保持未注释；必填密钥只保留空值，不写真实凭据或可用默认值。
- 可选功能、外部集成或发布流程才需要的变量保持注释，并在相邻注释中说明启用条件。
- 变量是否属于密钥，只决定示例中能否出现真实值；不会让可选变量自动变成默认启用项。
- 仅供独立部署脚本使用的变量可以留在项目 `.env.example` 中作为注释说明，但不得以未注释空值注入默认应用环境。

## 工作树的增量测试缓存

启用 pytest-testmon 的项目在本机全量 `just test all` 通过后，将一份 SQLite 快照原子写入
Git 公共目录的 `worktree-testmon-<环境摘要>.sqlite`。摘要来自 Python 版本和 testmon 识别的依赖清单。每个环境保留最近一份，删除来源工作树不影响复用。
新工作树按修改时间从当前环境快照、旧版 `worktree-testmon.sqlite` 和主目录的 `.testmondata` 中选取兼容的副本。使用目标环境中
testmon 2.2 的 `TestmonData._init_for_local_run` 和 `fetch_or_create_environment` 的比对口径，
检查默认环境的 Python 版本、依赖和测试记录。不会改写环境标识、覆盖目标现有缓存或复制测试通过标记。

没有兼容快照时首次运行会重新采集。缓存操作失败不阻止创建工作树或改变测试结果。
`WORKTREE_SKIP_TESTMON_SEED=true` 关闭快照读写，自定义 `TESTMON_DATAFILE` 时也不参与共享。
未安装 testmon 的项目不发布快照，仍保留原先从主目录复制已有 SQLite 缓存的行为。

## Preferred Tools

### Python

- 包管理：`uv`
- 任务入口：`just`
- 文档：`mkdocs`

优先顺序：

- 用 `uv` 代替 `pip` / `conda`
- 用 `just` 代替手工记忆零散命令

读代码与看改动优先用本机查看器（已安装时用 `zview`；模板仓库还提供私有快捷入口 `just view`，
两者都不编辑仓库，可暂存改动或把当前文件交给系统默认应用打开），而不是为此起一个完整 IDE；
它和 `just docs-serve` / `just prd review` 属于同一类「一条命令起一个本机页面」。需要
**可发送、可归档**的改动报告时仍走 `skills/git-diff-report/`，两者职责不重叠。

## Common Commands

| Command | Purpose |
|---|---|
| `just sync` | 同步开发依赖 |
| `just run` | 运行主应用（后端 + 管理平台前端 + 前台官网）；启动后台服务前会以非交互模式预检 pnpm workspace 依赖 |
| `just run backend_port=8010 frontend_admin_port=13173 frontend_public_port=3001` | 使用指定端口运行主应用，并保存为当前 Git worktree 的默认端口 |
| `just run frontend-public` | 只启动前台官网（Next.js，端口读取当前 run-state） |
| `just frontend-public dev` | 委托 `just run frontend-public`，读取当前 run-state 端口 |
| `just down` | 按当前 Git worktree 保存的端口停止本地开发服务 |
| `just copy <new-dir>` | 派生新项目；生成英文 `README.md` 和简体中文版 `README.zh.md`，随机分配三个互不重叠的端口避免多副本端口冲突，并根据新项目名自动生成独立 PostgreSQL 数据库 |
| `just worktree <branch>` | 仅能从 Git primary worktree 创建；自动分配端口；`.env.local` 声明了 PostgreSQL/MySQL `DATABASE_URL` 时创建专用空库并执行迁移（否则跳过），开发与 E2E 共用该 Worktree 的数据库；CI/AI/非交互环境默认跳过子 shell（也可显式传 `enter_shell=false`）；没有 `just` 时按[PR 交付指南](../guides/ai-pr.md)使用 `git worktree add` |
| `just worktree -o <worktree-name>` | 打开已有 worktree；名称接受分支全名、分支最后一段、PRD slug、PRD 文件名（可带 `.md`）与 `tasks/pending/....md` 路径，歧义时报错列候选、未命中时列可用 worktree |
| `just worktree --prune [--dry-run\|--yes\|--force] [--base <branch>]` | 清理已并入 base 的分支及 worktree，也清理提交可从远端跟踪引用到达的本地别名；默认列计划并确认一次，gone 且无远端副本的独有提交需 `--force` |
| `just test` | 默认本地 AST 纯增量测试（派生项目可用 `JUST_LOCAL_TEST_MODULE` 选择[本地快速档](testing.md)）：按工作区差异经反向 import 依赖图选关联测试，单次 pytest 执行；文档/纯前端/仅导航免测，未知影响运行本地守卫，无守卫时提示 `just test all` 并退出 2 |
| `just ci-local [--all-frontends] [--base-ref <ref>]` | 运行本地 CI 预检（对齐 `.github/workflows/ci.yml` 的 `uv lock --check`、Alembic 单 head、后端 1000 行硬限制、i18n 文案 key 校验，以及按改动筛选的前端 `typecheck` / 非浏览器 `test` / `build`）；也是 `.kedacode.toml` 提交前默认门禁之一 |
| `just test all` | 全量测试（`-m ''`，含 slow / real_api / redis） |
| `just test-changed` | 与 `just test` 同一 AST 选集内核跑关联测试（不写提交标记）；免测跳过退出 0，未知影响提示 `just test all`（退出码 2） |
| `just test-budget [junit]` | 汇总耗时和用例数，省略文件时先跑全量档。本地仅报告，CI 通过 `--enforce-seconds` 强制耗时上限 |
| `just test-debt [top]` | 测试瘦身证据：重复用例块、最贵重复文件、最慢文件榜；只出证据不改代码 |
| `just bench-test` | 验证 warm / after-edit 场景的 `just test` 是否满足 30 秒预算 |
| `just view [路径]` | **随 `just copy` 初始化，不随 `just sync-template` 同步。** 打开本机改动查看器（默认改动视图，按 `Staged Changes` / `Changes` 两段列出，后者由未暂存与未跟踪合并而来；重命名合并为一条 `R` 项并标出旧路径——包括普通 `mv` 造成的「删除 + 未跟踪新文件」，服务端在仓库外的一次性索引上按内容相似度配对，真实索引不受影响；`--files` 切文件视图；`Git Log` 首次打开时才加载代码与本地/远程分支提交图，每页 50 条；选中提交后可跳转到既有改动界面浏览该提交的文件列表与逐文件 diff；`Changes` 旁的加号可 `git add`；内容区头部可把当前文件交给系统默认应用打开）；第二条命令起复用常驻实例（秒开） |
| `just view-install` / `zview [目录或文件 ...]` | **`view-install` 为模板仓库私有；`zview` 用全局那一份即可。** 全局 `zview` 支持打开一个目录、一个文件或多个文件；多文件在同一个查看器标签栏中切换。相对路径从当前 shell 目录解析，打开文件时以这些文件父目录的最近共同目录作为浏览根；Git 仓库子目录只显示该子树的文件、改动和历史，普通目录只浏览文件；全局登记与日志保存在用户缓存目录 |
| `just diff` | 模板仓库私有的 `just view --diff` 薄别名 |
| `uv run mkdocs build` | 验证文档站点 |
| `just docs-serve` | 本地预览文档 |
| `just ai check <file> [claude\|kimi]` | 用 AI 审查单个文件；使用 kimi 时会自动恢复当前工作目录的上一个会话，方便追问 |
| `just ai fix [claude\|kimi]` | 用 AI 解决当前 git 冲突（rebase/merge/cherry-pick 等） |
| `just ai commit [claude\|kimi]` | 先跑 `just test`，再由 AI 暂存相关文件并直接提交；只修复本次改动引起的测试失败 |
| `just ai implement <prd-file> [claude\|kimi]` | 按 PRD 实现功能 |
| `just install-push-guard` | 每份克隆安装一次本地 main 防误推钩子，不覆盖自定义钩子 |
| `just github-init [--apply]` | 默认预览新仓库的[协作设置和标签](../guides/github-issues.md)，仅 `--apply` 写入 GitHub |
| `just github-labels [--apply]` | 默认预览，显式补建 [Issue 基础标签](../guides/github-issues.md) |
| `just pr-merge <编号> [--dry-run]` | 按 [PR 合并指南](../guides/pr-merge.md) 核对现有 PR，默认等待 CI，通过后 Squash 合并 |
| `just ai pr <context.json> [auto\|only\|confirm] [wait-seconds]` | 当前对话提供原话/任务/验收上下文，创建或复用 Issue/PR；检测规则后合并，primary worktree 调用时返回默认分支，隔离 worktree 合并后安全检查通过即清理本次 worktree 与分支，否则输出原因及后续步骤 |
| `just prd status [all\|pending\|archive] [--detail] [--table]` | PRD 状态看板：已归档且横幅为 `🧍 待人工验收` 的记录（含分支里已归档、尚待合并的）汇总成 `AWAITING HUMAN` 段并附等待时长，`tasks/pending` 里的记录列为 `PENDING` 逐条列出、其余归档记录按月折叠，展示验收清单勾选进度、影响树触达进度（FILES 列）、证据包状态与运行态（ACTIVITY 列）；默认逐条输出英文字段块（`PRIORITY` / `FILE` / `TITLE` / `ACCEPTANCE` 等），`--table` 切横行一条的宽表格，`--detail` 追加描述摘要行 |
| `just prd start <prd-file> [--tool <名称>] [--branch <名称>]` | 领取 PRD 执行锁：他人新鲜锁拒绝开工（退出 1）并输出持锁者信息；过期锁自动接管并留档；同归属重复领锁幂等刷新 |
| `just prd heartbeat <prd-file>` | 续期当前会话持有的执行锁；锁丢失或归属不符时警告并非零退出 |
| `just prd release <prd-file> [--force]` | 释放执行锁；归属不符需显式 `--force` |
| `just prd review <prd-file> [--print]` | 打开该 PRD 的人工审查清单（证据目录分支副本优先，交互 HTML 优先于 Markdown）：未完成 Human-Confirmed 项、9.1 人读呈递区与人工待决事项的集中页；无清单时回退打开证据报告，两者皆无时列出证据目录现状 |

`just ai` 保留 AI CLI 的非零退出状态；执行失败时不再继续 push 或 Git 冲突恢复。自定义提示词按字面传递，通用工具参数应使用可执行文件名或路径（不接受 Shell 表达式或别名）。AI 成功退出仍不等于测试通过，需结合输出检查结果。

### 本地分支清理

完成分支任务或工作收尾时，主动检查并及时清理已合并或过期且不再包含待保留工作的本地分支。先刷新远端引用，并确认目标默认分支及关联 worktree 状态。

- 先运行 `git fetch --all --prune` 刷新远端引用，再用 `just worktree --prune --dry-run --base <默认分支>` 预览已并入默认分支的分支，以及本地 tip 可从 remote-tracking ref 到达的本地别名；确认后执行清理。
- 远端保留组只删除本地分支引用，不删除远端分支。为避免触碰仍在使用的工作，分支必须没有活动 upstream，且不能在任何 worktree 中检出；输出会列出包含本地 tip 的远端跟踪引用。
- 没有 upstream 且 tip 没有远端跟踪副本的本地独有分支会显示为待人工核验，不纳入自动删除或 `--force` 组。
- 上游分支仍存在时，默认清理命令可能看不到通过 squash/rebase merge 合并的本地分支。核验对应 PR/MR 已合并且改动已在默认分支后，若该分支有 worktree，先确认干净并移除，再用 `git branch -D <branch>` 删除本地分支；不要因此删除远端分支。
- `just worktree --prune` 会保留 upstream 已删除、仍有独有提交、且没有其他远端跟踪引用包含本地 tip 的分支，因为仅凭 Git 提交图无法区分 squash merge 与未合并关闭。检查权威 PR/MR 状态并确认改动已进入默认分支后才可清理；未合并或状态不明则保留。
- `--force` 会影响所有 upstream 已删除且仍有独有提交的候选。只有这些候选都已确认合并时才使用；否则逐个清理已确认的分支，并确保关联 worktree 干净且未检出该分支。
- 不删除当前检出的分支、有未提交改动的 worktree 分支或仍有待保留提交的分支。删除远端分支必须有用户明确要求。

### 对话中的 PR 交付与数据留存

用户单说「提交」时，验证、暂存并在本地提交本次改动后停止，不推送、不创建 Issue 或 PR，也不调用 `just ai pr`。要求「提交并推送」时，推送任务分支后停止。
用户要求「提交合并」「提交并合并」或明确要求完整 PR 交付时，按[对话中的 PR 交付](../guides/ai-pr.md)执行，直到确认 PR 已合入远端目标分支或遇到具体阻塞。用户明确限定范围时按其要求执行。只要求修改或验证时，不主动暂存、提交或发布。

在独立 worktree 中实现，避免切换用户当前分支或覆盖其工作区。由当前 Agent 准备上下文文件，再从该 worktree 调用 `just ai pr`。相关原话与 AI 整理分开，需求来源和真实验收状态必须如实填写。
没有 `just` 时，按 PR 指南用原生 `git worktree` 建立隔离目录；自动 PR 脚本仍要求 `just test`，不能把直接运行
Python 脚本当作免除该依赖的方式。
默认 `auto`，用户可选择仅创建或合并前确认；不因有权限就忽略未完成的真实验证。
多轮修复复用同一 Issue/PR 并追加观察，合并后才发现失败则创建关联修复 PR。长期数据整理约定见
[Agent 数据集构建](../guides/agent-dataset.md)。
本地检查、GitHub CI、Agent 报告的真实入口验证和人工验收分别记录，不写笼统的总体 passed。
评论只概述本轮变化，完整上下文折叠保存；未明确提供人工验收时，不自动声称用户已验收。

### PR 与 CI 的节奏

CI 只是异步门禁，不要守着它等。三条约定：

- **推完就去做下一件事。** 本地跑 `just test`（AST 关联增量），PR 与 main 常规推送也只跑关联增量，
  双库全量由每日有新提交的 Nightly 统一兜底（见 testing.md 的「测试分层与本地纯增量」）。
  不要为了「推之前更放心」在本地反复跑全量。CI 结果回来再处理。
- **已经绿了的 PR 先合，新的改动另开 PR。** 不要在已绿的 PR 上继续叠改动：每次 push 都会
  让它重跑 CI，前面的绿也作废了。小 PR 各跑各的 CI，互不阻塞。
- **main 红了先处理它。** 看到「main CI 失败」Issue 时先修复或 revert，再继续合别的 PR。

## Commit Messages

提交信息统一使用**英文**，并遵循 Conventional Commits：

- 格式：`type(scope): subject`，常见 `type` 为 `feat` / `fix` / `refactor` / `docs` / `test` / `chore`；`scope` 可省略。
- 标题行（subject）不超过 72 字符；正文用来说明 **why** 而非 **what**。
- 可以用正文列出关键改动点，但不要在标题里堆砌多条变更。
- 遵循「一次提交一个意图」：不要顺手把无关改动混进同一提交。

这条约定是 `just ai commit` / `just ai push` 生成提交信息时的默认行为（见 `justfile.shared` 中 `_ai_commit` / `_ai_push` 的 prompt），也是人工提交与各 AI 入口的共同基准。仓库目前**没有** `commit-msg` hook 或 commitlint 强制校验，因此需要自觉遵守；`frontend-admin/cz.yaml` 只配置了 commitizen 的 Conventional Commits 模板，不做语言检查。

## CI 全红时先确认 job 真的跑了

PR 的 check 全部失败、而每个 job 都是 0 个步骤、几秒就结束时，原因通常不在代码里。先看 job 的步骤数，再读 check-run 的 annotations：

```bash
gh run view <run-id> --json jobs --jq '.jobs[] | "\(.name) steps=\(.steps | length) id=\(.databaseId)"'
gh api repos/<owner>/<repo>/check-runs/<job-id>/annotations --jq '.[].message'
```

常见结论是 GitHub Actions 的账单或额度问题（"The job was not started because recent account payments have failed or your spending limit needs to be increased"）。这时对照默认分支最近几次运行确认是同一原因，在 PR 里写明、以本地门禁结果为准，并交给有权限的人处理账单；不要为了让 CI 变绿去改代码或反复重推。

## Justfile Layering

仓库根目录下的 `just` 入口被拆分为两层，分别由模板上游和派生项目自己拥有：

- 默认未配置 `test-budget.json` 时，本地只显示 JUnit 实测值。显式指定预算文件或启用 `--enforce-seconds` 时仍要求文件有效。预算采集沿用项目的 `JUST_FULL_TEST_FLAGS`，避免增量插件再次过滤选集。
- 共享测试命令 `test-changed`、`test-budget`、`test-debt` 与默认 `test` 配方统一由 `justfile.shared` 调用 `scripts/shared/testing/`。修复时先改模板，再同步共享入口与脚本。各项目保留自己的 `JUST_LOCAL_TEST_FLAGS`、`tests/conftest.py` 和 `test-budget.json`；`tests/core_set.txt` 与 `.test_durations.json` 不再参与测试选集（仅留给 `test-debt` 等参考输入）。固定名单刷新/名单榜命令 `test-core-refresh` 与 `test-tier-report` 已退役。
- 旧项目首次迁移时，删除根 `justfile` 中 `test-changed` 等共享同名覆盖并去掉 `JUST_LOCAL_TEST_FLAGS` 里的 `--core-tier`，把 conftest、CI 和测试中的旧脚本路径改为共享路径并同步新版 `ci-plan` / `nightly-check` 接线，确认没有引用后再删除旧副本。用 `just test-changed` 检查本项目的 AST 增量选集。
- `justfile.shared`：模板上游维护的共享 recipe 集合，由 `just sync-template` 同步。所有项目无关的脚手架命令（`sync`、`lint`、`test`、`ci-local`、`docs-serve`、`clean`、`release`、`check`、`codex-notify`、`staged_changes`、`worktree`、`implement`、`sync-template`、`e2e`、`e2e-install`、`export-env-encrypted` 以及内部 `_check-completion`）都在这里。**不要手改这个文件**——改了下次 `just sync-template` 会提示覆盖。
- `justfile`：项目私有入口，第一行启用 `set allow-duplicate-recipes` 后通过 `import 'justfile.shared'` 引入共享层，之后只保留与项目结构耦合、仅模板维护者使用，或会触达本机 AI 工具目录的 recipe：`default`、`run`、`down`、`frontend`、`ops`、`sync-local-skills`、`copy`。派生项目可以自由增删此文件中的 recipe，`just sync-template` 默认会跳过它。
- 注意上述 recipe 清单描述的是**模板仓自身**的 justfile。`just copy` 会把 `copy` 段（含其后的 `e2e-evidence`、`bench-test`）从派生项目的 justfile 剥掉——只有模板维护者需要派生新项目，因此派生项目的 justfile 不以 `copy` recipe 结尾是预期状态，守卫测试 `test_runtime_port_state` 对 copy 相关断言按段落是否存在条件执行。

行为约定：

- `import` 是 just 1.19+ 原生命名空间合并；私有 `justfile` 使用 `set allow-duplicate-recipes` 允许本地同名 recipe 覆盖共享版本。需要本地化某条共享命令时，直接在 `justfile` 中重写同名 recipe 即可，不要去改 `justfile.shared`。
- 裸 `just` 默认运行 `default` recipe；根 `justfile` 需要保留本地 `default`，并委托执行 `just --list`。
- `just sync-template` 的默认跳过名单（`scripts/shared/template/sync_template.sh` 的 `_is_skipped_by_default`）已包含 `justfile`；`justfile.shared` 仍按常规规则进入 NEW/CHANGED 候选清单。
- `just copy <dir>` 通过定位 `justfile` 中的 `# Copy template to a new directory` 段落标记，把 `copy` recipe 及其之后的内容从 destination 的 `justfile` 中 trim 掉；destination 仍保留 `set allow-duplicate-recipes`、`import 'justfile.shared'` 与 `default`/`run`/`down`/`frontend` 起始版本。该 marker 是 contract，调整 `copy` 上方注释时需保持 marker 文本不变。复制目标位于另一个 Git 仓库内部时，不安装父仓库 hooks、不暂存或提交父仓库内容，也不为副本强行创建初始提交；独立副本仍按原流程初始化 Git 并创建初始提交。
- `just copy <dir>` 的 rsync 排除名单分两类：构建产物与本地依赖（`.git`、`.venv`、`node_modules`、`dist`、缓存与日志等），以及模板维护者专属内容（`/skills`、`/prompt`、`.iar.toml`、`.kedacode.toml`、`zata_code_template.zip`）；内容目录均以 `/` 锚定根目录，避免误伤 `src/backend/engines/skills/` 这类同名子目录。
- `just copy` 显式保留根目录和子目录的环境配置示例，以兼容 macOS openrsync。查看器的 `inline_diff.py` 在模板里链接到 `skills/git-diff-report/`，派生时只将该链接展开为普通文件，保留独立运行能力。依赖模板专属 Skill 的测试和对应的 `tests/core_set.txt` 条目一起排除。
- 模板维护者的本机工具状态同样排除：`.kc-worktrees/`（任务工作树）、`.kedacode/`（KedaCode（kc）runner 会话记忆，`.kedacode.toml` 显式指向的新目录）、`.iar/` 与 `.iar-worktrees/`（改名前旧目录，残留防漏）、`.workbuddy-ai/`（AI 工具笔记）、`.agent-runner/`（自动化 runner 本地状态）与 `.env.view-state`（本机查看器端口）。它们在 `.gitignore` 里，但 rsync 不读 `.gitignore`，不显式排除就会随 copy 落进派生项目。`.env.local` 与其他非示例 dotenv 文件不进入派生项目；`just copy` 只在隔离数据库迁移期间临时使用来源 `.env.local`，完成后移除，并在 `--force` 情况下恢复目标项目原有文件。`.pnpm-store/`、Next `.next/` 输出、Playwright 报告/结果、覆盖率与类型检查缓存、`tasks/evidence/` 都是本机产物，复制时一并排除。
- 从单文件旧版升级时，建议手工把本地 `justfile` 重写为最小私有版（`import 'justfile.shared'` + 项目特有 recipe），避免与 import 进来的共享 recipe 重复定义。

### 从 Justfile 调用模板共享脚本

`import 'justfile.shared'` 共享的是 recipe 定义；需要复用某个 `scripts/shared/<area>/` 工具时，保留脚本为唯一实现，在项目自己的 `justfile` 里加一条薄 recipe，负责选择解释器、切回调用项目目录并透传参数。不要把脚本逻辑复制进 recipe。

例如，项目与模板仓库位于同一工作区的相邻目录时，可以这样委托 `just view`：

```just
_template_directory := justfile_directory() / "../zata_code_template"
_view_script := _template_directory / "scripts/shared/view/launch.py"
_view_python := if os_family() == "windows" { _template_directory / ".venv/Scripts/python.exe" } else { _template_directory / ".venv/bin/python" }
_view_python_command := if path_exists(_view_python) == "true" { quote(_view_python) } else { "uv run --project " + quote(_template_directory) + " --no-sync python" }

[positional-arguments]
view *args:
    cd {{quote(justfile_directory())}} && exec {{_view_python_command}} -X utf8 -S {{quote(_view_script)}} "$@"
```

- `cd` 必须回到调用方项目根目录：共享入口按当前工作目录识别要操作的仓库。若切到模板目录，查看器就会误把模板自身当成目标。
- 解释器和依赖使用模板仓库的环境；缺少现成 venv 时通过 `uv run --project` 选中模板项目。`-S` 是查看器为快速复用设计的入口优化，其他脚本只有在确认兼容时才照搬。
- 这种相邻路径委托适合模板仓库与项目同时存在的本机工作区，优先用相对路径，不要写开发者专属绝对路径。项目需要脱离模板仓库独立运行时，应通过 `just sync-template` 同步脚本并从项目内调用本地副本。
- 共享脚本负责功能与资源路径，项目 recipe 只负责启动上下文；通过 `"$@"` 逐个转发参数，保留路径中的空格。暂时不为单条委托再加生成器或额外的 Justfile 抽象。

## Run Port State

`just run` 会把运行状态写入项目根目录的 `.env.run-state`。该文件不进入版本控制（被 `.env*` 规则忽略）；每个 worktree 拥有自己独立的运行状态文件，天然避免多 worktree 端口冲突。

- 未传端口且状态文件不存在时，默认使用后端 `8000`、管理平台前端 `5173`、前台官网 `3000`。
- 传入 `backend_port`、`frontend_admin_port` 或 `frontend_public_port` 时，会保存本次端口配置。
- 后续 `just run` 和 `just down` 会复用保存的端口。
- `just run` 保存端口时还会写入 `DATABASE_NAME`（取自 `.env.local` 的 `DATABASE_URL` 的库名），供 `tests/conftest.py` 的共享库守卫区分「同一个库的 dev server」与「别处进程占了同名端口」；旧格式没有该字段时守卫保守拦截。详见 `docs/ai-standards/testing.md` 的「与 dev server 共用数据库」。
- 前端 Vite 使用 `strictPort`，端口被占用时直接失败，避免自动漂移后 `just down` 停错端口。
- `just copy <name>` 派生新项目时，会从三个互不重叠的区间随机分配端口（后端 `8000-8999`、管理平台前端 `5180-5999`、前台官网 `3010-3999`），并且只写入 destination 的 `.env.run-state`；不会改写 justfile、前端配置或文档中的 fallback。首次 `just run` 会读取随机端口，所选端口也会打印到 stdout。
- `just frontend dev` 与 `just frontend-public dev` 会委托给对应的 `just run` target，因此同样读取 `.env.run-state`，不会绕过已保存端口。
- `just run docker` 会把 `.env.run-state` 作为最后一层 Compose 插值环境，动态设置三个主机端口；容器内部端口仍固定为 backend `8000`、admin `80`、public `3000`，不属于需要随机化的主机端口。

## Local File Viewer

`just view`（模板和新建副本提供）与安装后的全局 `zview` 起一个只绑 `127.0.0.1` 的查看器（首次提交前也可读取当前分支；文件树 + 文件内容与文本编辑 + Markdown 任务清单直点切换 + 改动视图 + 按需加载的本地/远程 Git Log 图与提交 diff + 暂存 + 在系统中打开），
逻辑在 `scripts/shared/view/`，该目录**不随 `just sync-template` 下发**：派生项目
用全局 `zview` 一份即可，不必各带一份必须分别维护的副本。这里只记与工具链
约定相关的部分。

每次启动或复用 Git 查看器时，入口会异步执行 `git fetch --all --prune`，同一实例目录 5 分钟内
最多一次；`zview --no-fetch` / `just view --no-fetch` 可跳过。默认视图不等待网络；进入 Git Log
会等正在进行的 fetch 完成，失败时明确提示并显示本地引用。

`just view-install` 会把 `scripts/shared/view/zview` 链接到 `~/.local/bin/zview`（Windows 上改为
生成转发到 `launch.py` 的 `~/.local/bin/zview.cmd`）。全局入口以
目标目录作为工作区根：Git 子目录中的 Git 命令按该子树过滤；非 Git 目录走文件系统扫描，
不在目标目录写入登记或日志。

- **仓库写操作只保存已有文本文件、切换 Markdown 任务状态或暂存。** `POST /api/file/save` 接受
  不超过 256 KiB 的 UTF-8 文本、保留原换行格式；`POST /api/file/toggle-task` 只切换预览中定位到的
  Markdown 任务复选框。两者都用 SHA-256 摘要拒绝覆盖并发修改，不创建、删除或重命名文件。
  `POST /api/stage` 只做 `git add`；`POST /api/open` 把仓库内路径交给系统默认应用，不写仓库。
  所有写路由都要求 `Content-Type: application/json`，跨站表单式 POST 因此不能执行副作用。服务端只
  定义一个 `do_POST` 写方法处理器，路由白名单外的写请求一律拒绝；`/api/open` 只把 `resolve()` 后
  仍在仓库内的路径作为单个 argv 参数传给平台打开器，不经过 shell。首页使用一次性 CSP nonce；
  仓库 HTML/SVG 与 Markdown 预览脚本禁用，阻止仓库内容借同源调用写接口。新增写路由时同步更新
  本节、文件查看器指南与 `tests/guards/shared/test_view_server.py` 的安全边界说明。

- **常驻是刻意的，回收是必须的。** 查看器进程常驻本机换取「第二次打开是秒开」，因此
  它必须同时具备自动回收（默认 30 分钟无任何 HTTP 请求即退出）与显式回收
  （`just view --stop`）两条路径。这条约定直接来自本节 `just test` 的超时兜底记下的
  教训：**手敲的三次 `just test` 曾在本机常驻 14 小时**，只杀顶层进程对那种形态完全
  无效。不接受「常驻但没有回收路径」的工具。
- **页面不做心跳轮询。** 空闲口径是「没有请求」，加上轮询就等于「页面开着就永不回收」，
  自动回收会静默失效。页面在服务退出后显示明确的重新连接提示，而不是留一个坏页面。
- **实例登记按 worktree 独立。** 登记文件是仓库根的 `.env.view-state`，与 Run Port State
  的 `.env.run-state` 同构：被 `.gitignore` 的 `.env*` 规则覆盖、不进版本库。端口实际值
  只写在登记文件里，不在文档中硬编码。
- **结束实例走进程信号，不走 HTTP。** 保存、暂存与打开路由都服务于用户文件操作，不是运维通道；
  不要借用它们实现服务管理，也不要把管理接口混入用户操作白名单。
- **性能承诺只覆盖进程侧。** 复用命中路径有 150ms 预算，这也是 `just view` / `just diff`
  刻意写成普通单行 recipe 而不是 `#!/usr/bin/env bash` shebang 的原因：`just` 执行
  shebang recipe 每次要多花约 200ms 起一个临时脚本。浏览器冷启动不在承诺内。

## Run Process Guard

会启动 dev server 或触发前端构建的 `just` 入口（`run`，以及项目私有 justfile 中直接调用 `pnpm` 的前端 recipe）在执行前会 source `scripts/shared/just/process_guard.sh`，为整棵进程树设置 `RLIMIT_NPROC` 上限，兜住构建工具 fork 失控的场景。

- 触发背景：`next dev`(turbopack) 在陈旧 `.next` 产物下会无上限 spawn postcss worker，每个 worker 自带 `tailwindcss-oxide` 的 rayon 线程池（50–78MB / ~9 线程）且任务完成后不回收。实测一个页面请求即 spawn 159 个，数分钟可堆到数千进程、耗尽内存把机器压进 swap。撞上上限的代价只是该次构建失败，远小于整机失去响应。
- 上限按 **当前用户进程数 + 余量** 动态计算：`RLIMIT_NPROC` 统计的是整个 uid 的进程数而非本 shell 的子进程，写死一个小值会连启动命令自身都 fork 不出来。
- 余量默认 400；用 `RUN_PROCESS_HEADROOM=<n>` 调整，`RUN_PROCESS_HEADROOM=0` 关闭保护。
- 脚本缺失、余量非法、无法统计当前进程数或 hard limit 低于目标值时，打印告警并放行，不阻断启动。

## Project Database Isolation

`just copy <name>` 派生新项目时，会临时使用来源 `.env.local` 的 `DATABASE_URL` 为新项目名派生隔离数据库（小写、下划线连接、不超过 63 字节），连接 `postgres` 维护数据库创建目标数据库并执行 `uv run alembic upgrade head`。迁移完成后，干净的新目录不会保留来源 `.env.local` 或其他非示例 dotenv 文件；部署者需要在派生项目按 `.env.example` 配置自己的连接与密钥。使用 `--force` 更新已有目录时，原目标 `.env.local` 会恢复，不会被来源覆盖。

- 自动创建依赖当前环境已安装的 `psycopg2`；若不可用或连接失败，会打印手动建库命令。
- 若 `.env.local` 不存在、未配置 `DATABASE_URL` 或使用非 PostgreSQL 数据库，则跳过 PostgreSQL 建库步骤，但复制流程仍会执行 Alembic 迁移。
- 仅修改目标目录的 `.env.local`；模板源文件中的 `.env.example` 保持占位符不变。

## Worktree Database Isolation

`just worktree <branch>` 只能从 Git primary worktree 发起。创建时会复制必要环境配置，但会为目标 Worktree 重新派生唯一的 PostgreSQL 数据库名（包含分支标识和短哈希），改写**目标 Worktree** 的 `.env.local` 中 `DATABASE_URL`，然后由共享迁移入口校验目标库名，并在 Alembic 子进程中使用本地配置和该工作树的连接。复制来的 Nacos 地址仍供应用启动时使用。因此每个 Worktree 有独立的 `alembic_version` 和数据，开发服务与该 Worktree 的 E2E 测试共用这一个可丢弃的数据库。

- 不复制主开发库或生产库的数据；初始状态是空库加当前迁移及应用 bootstrap seed。
- 仅当目标 `.env.local` 声明了 PostgreSQL/MySQL `DATABASE_URL` 时才建专用库并迁移；此时创建数据库失败会让 Worktree 创建失败，避免静默回退到共享库。未声明（例如仅用 SQLite 保存运行数据的仓库）则没有共享库需要隔离，直接跳过建库与迁移并打印提示。
- Worktree 删除时数据库默认保留，方便排查；需要清理时手动删除对应数据库。
- 数据库隔离不解决 Alembic 源码迁移链并发：多个分支各自新增 migration 后，合并前仍必须 rebase 并运行 `uv run alembic heads`，确保仅有一个 head。

## Automatic Frontend Dependency Install

`just run`（以及 `just run frontend`、`just run frontend-public`）会在前端服务进入后台进程组前，以非交互模式运行 `pnpm install --frozen-lockfile --prefer-offline`。模板根目录是统一 pnpm workspace，因此 `all` 模式只执行一次预检。该步骤既安装缺失依赖，也修复 pnpm 判定为过期的 `node_modules` 元数据；lockfile 与清单不一致时则在任何长驻服务启动前明确失败。依赖预检不得留给后台的 `pnpm dev` 隐式执行，否则 pnpm 的清理确认可能因无法读取 TTY 而暂停整个服务进程组。

## Docker Local Run

> 本节仅适用于仍保留 `docker-compose.yml` / `just run docker` 的项目。派生项目若删除
> 整套容器部署（例如只提供本机面板的产品），应同时删除本节与 `justfile` 里的 docker
> 分支，避免文档继续承诺一个不存在的部署路径。

`just run docker` **强制要求当前目录存在 `.env.local`**（缺失时直接报错退出），并按 `settings.py` 的方式分层加载环境：**先 `.env`、后 `.env.local` 覆盖**。

- 实际命令是 `docker compose --env-file .env --env-file .env.local up --build`（`.env` 不存在时自动省略）。多个 `--env-file` 后者优先，所以 `.env.local` 覆盖 `.env` 中的同名键，并让 compose 的 `${VAR}` 替换读到最终值。
- `docker-compose.yml` 中各服务的 `env_file` 同样按 `[.env, .env.local]` 顺序列出（均 `required: false`），把两份文件合并注入容器，`.env.local` 优先。这与 `settings.py` 的 `env_file=(.env, .env.local)` 完全一致。
- 不做任何地址改写——你连哪个数据库 / 存储，由你在 `.env.local` 中自行决定。
- `docker-compose.dokploy.yml` 不使用 `env_file`，部署环境变量仍由 Dokploy 平台注入。

## PRD Workflow Hooks

本仓库通过 `pre-commit` 调用项目本地 `hooks/shared/check_prd_acceptance_checklist.py` 维护 PRD 交付状态；PRD skill 另带 `scripts/check_prd_acceptance_checklist.py`，供 agent 按 skill 相对路径运行，或由其他仓库自行接入：

- `tasks/pending/` 下的 PRD 可以保留未完成验收项
- `tasks/` 根目录下的旧 active PRD 必须完成 `Acceptance Checklist`，`Human-Confirmed` 分组内的空框除外；显式 `⏸️ 验证阻塞` 是唯一的未完成归档例外
- 新增、复制或重命名进入 `tasks/archive/` 的 PRD 通常必须完成执行侧清单，只放行 `Human-Confirmed` 空框；若执行侧验证确实无法完成，可用 `⏸️ 验证阻塞` 归档，但必须在 Final Reconciliation 填写非空 `Validation blocker` 与 `Validation follow-up`，且不得称为待人工验收或已验收
- 已存在的历史 archive PRD 不会因为普通修改被重新套用新规则
- 验收清单标题支持英文 `Acceptance Checklist`、中文 `验收清单` 和双语标题
- skill 内 checker 还会检查必需章节顺序、Part A 是否泄漏执行证据元数据、FR 编号是否连续，以及可执行 oracle 的证据链字段
- 准备归档时使用 `--check-provided --archive-ready <prd-path>`：正常路径要求执行侧完成、Final Reconciliation 完整且横幅与 §9 一致；阻塞路径额外要求上述两个字段。执行侧有空框 ⇔ `⏸️ 验证阻塞`；执行侧完成后，人属空框 → `🧍 待人工验收`，否则 → `✅ 已验收`；`⬜ 未开工`、缺横幅或未知状态都不可归档
- hook 做 `Human-Confirmed` 分组与 `⏸️ 验证阻塞` 横幅感知；完整横幅和阻塞字段一致性由 skill checker 把关。分组轻量解析仍须与 skill 的 `prd_contract` 同步

**PRD 归档动作**：通常在独立 verifier `PASS` 且执行侧条目全部完成后，随交付改动一并将 PRD 从 `tasks/pending/` 移到 `tasks/archive/`；验证受阻时也可按上述显式阻塞路径归档。归档只表示代码落地，不等于验证或人工验收完成。阻塞验证后续完成后，补新证据、勾选被证明的执行侧条目，再进入正常人工验收。人工验收若发现 PRD 自身 oracle / 范围未达成，则移回 pending 重开；需求本身变了则新开关联 PRD。

当 agent 已加载 PRD skill 时，也可以从 skill 目录运行：

```bash
python scripts/check_prd_acceptance_checklist.py --repo-root "$PWD" --all
```

### PRD 状态看板

`just prd status` 输出 `PENDING`、`VALIDATION BLOCKED`、`AWAITING HUMAN` 与 `ARCHIVE` 分区；后两个待办分区在任何 scope 下非空时都显示，空分区不打印：

- 明细默认逐条输出**字段块**，标签统一用英文并与表格列名同词：`PRIORITY` / `TYPE` / `CREATED`（取自文件名前缀）、`FILE`、`TITLE`、`ACCEPTANCE` + `CHECKLIST`（`已勾/总数`）、`EVIDENCE` + `IMPACT`（影响树触达），有内容时再追加 `DEPS` 与 `ACTIVITY`。一行一个字段，窄终端不会因为某列过长把右侧各列挤到下一行；`--table` 切回一行一条的对齐宽表格。
- **构建轴**是目录（pending → archive，归档 = 代码落地）；**验收轴**是四态横幅（`⬜ 未开工` / `⏸️ 验证阻塞` / `🧍 待人工验收` / `✅ 已验收`）。只有已归档副本才进入两个待办分区；pending 中残留的 `⏸️` 或 `🧍` 仍留在 PENDING。
- `⏸️ 验证阻塞` 记录进入 `VALIDATION BLOCKED`，提示原因与后续任务见 Final Reconciliation，ACTIVITY 显示 `⏸️ blocked <时长>`；`🧍 待人工验收` 记录进入 `AWAITING HUMAN`，显示 `🧍 waiting <时长>`。分支里已归档待合并的记录同样分区展示。
- 两类待办记录都从 ARCHIVE 月视图摘出，因此其中的空框不会被 `⚠ 有未勾完的清单` 误报为异常。剩余 `⚠` 只表示已验收但有空框、历史缺横幅或同名副本冲突等异常。
- `--detail` 在逐条视图中追加标题与描述摘要；archive 折叠视图不展开。

横幅解析只看引用块中的 `验收状态` / `Acceptance Status` 声明，取标记后最先出现的状态词；旧名 `✅ 可归档` 仍按已验收读取。没有横幅或状态未知时不进入待办分区，也不按 §9 结构反推。

**进度与证据取分支副本**：执行发生在 worktree 里，主仓库的 `tasks/pending` 副本与证据目录要等合并回主线才更新。因此存在匹配的 worktree 时，清单进度取该 worktree 内 `tasks/archive` → `tasks/pending` 的 PRD 副本，证据包按 `plan` / `report` / `verifier` 每个槽位单独「分支目录先查、主仓库目录后查」；没有匹配 worktree（例如直接在主仓库开工）时读主仓库副本。匹配优先按 PRD slug 对应的分支名；PRD 正文有唯一的 `GitHub Issue:` 行时，也可匹配 `issue-<N>` 分支（KedaCode runner 的 Issue 分支命名）。例外是主线 `tasks/archive` 已有该 PRD 时一律读主线副本（归档是终态，分支上合并前的快照已过时）。副本取自哪个目录同时决定它属于哪一段，所以主线已把 PRD 重开回 `tasks/pending`、而匹配的 worktree 里还留着旧的归档副本时，看板会按那份旧副本判段；清理掉用完的 worktree 即可恢复。

**FILES 列 = 影响树触达进度（弱信号）**：验收清单要到收尾才勾，从开工到验收之间看板原本没有任何进度粒度。FILES 列解析 PRD 的 `Change Impact Tree`，把其中的文件节点与**分支上实际改动过的文件集**求交，形如 `~7/12?2`。

- 判据是「本次分支碰过没有」，取 `git diff <与主线的分叉点>` 加未 `git add` 的新文件，覆盖已提交、已改未提交与新建三种状态。**不是**「文件在磁盘上存在」——模板历史 PRD 的影响树里 57% 的节点是 `[修改]`，那些文件开工前就在磁盘上，用存在性判定会让一条尚未动工的 PRD 直接显示过半完成。
- 树里点到**目录**（`src/backend/core/fcl_sync [修改]`）时，目录下任一文件被碰过即算触达；只做文件级精确比较会让这类节点永远判不出进度。
- 可判定性只认 **git 报出的真实路径**（`git ls-files`），不做文件系统探测：`Path.is_dir()` 在 macOS/Windows 上大小写不敏感，层级标签 `Docs` 会命中真实目录 `docs/`，让 `Docs/mkdocs.yml` 混进分母却永远匹配不上；被 gitignore 的目录（如运行时 `logs/`）同样会让跨仓库路径看起来讲得通。分母不该随操作系统或本地残留文件变。
- `?n` 后缀披露本地无法判定、因而**未计入分母**的节点数：跨仓库路径、`{a,b}.py` 花括号展开、通配符、`<由 … 生成>` 占位文件名。宁可少算也不用一个假分母换好看的百分比。
- 一行写多个文件时 ` / `、` + `、`、` 都是分隔符，后续文件继承第一个文件的目录（`locales/zh.json、en.json` 会拆成两个节点）。
- 只在存在分支名匹配的 worktree 时测量；没有分支可比对、PRD 没写影响树或树内没有可判定节点时显示 `-`。
- **永不转绿。** 它与 ACTIVITY 列的 mtime 启发式同级：影响树自己声明「以上为起点而非穷尽清单」，且「文件被碰过」不等于「改对了」——executor 换一条更合理的实现路径，触达率反而会掉。看板的强信号链仍是 CHECKLIST → EVIDENCE → verifier，FILES 不参与其中。

**看板是启发式视图，不是门禁**：清单进度按 `Acceptance Checklist` / `验收清单` 小节内的 `- [ ]` 与 `- [x]` 计数，`- [~]`（runner-owned gate）不计入总数；verifier 结论取报告中最后一次出现的显式结论行（`verdict:`、`结论：` 或整行独立的 `PASS`/`REJECT`），只能从散文推断时会加 `?` 标记。真正的把关仍由 `check_prd_acceptance_checklist.py` 与独立 verifier 完成，看板只用于快速定位。

### PRD 执行锁

执行 `tasks/pending/` 下的 PRD 前必须先领锁：`just prd start <prd-file>`（知道工具名就 `--tool` 自报）。锁语义：

- 锁是主仓库 `tasks/evidence/<prd-stem>/active.lock` 的本机 JSON 文件，被 gitignore 覆盖、不进版本库；在任意 linked worktree 内运行时经 `git rev-parse --git-common-dir` 反推主仓库根，各 worktree 共享同一份锁视图。
- 领锁原子化（排他创建）；他人**新鲜锁**硬拒绝并输出持锁者工具 / 分支 / worktree / 开始时间 / 最后心跳，想接手只能显式 `just prd release` 后重试；**过期锁**（心跳超 30 分钟）自动接管并把旧锁留档为 `active.lock.<时间戳>.stale`；同归属（worktree 相对路径一致）重复领锁幂等刷新。过期判定看心跳 + worktree 活性、不做 pid 探测——锁脚本与 agent 工具调用的会话都是短命的，pid 死亡不代表持锁会话已死；反过来，心跳过期但归属 worktree 在过期窗口内仍有文件改动时视为存活会话、拒绝接管，心跳只是无活性佐证时的兜底信号。
- 三个机械入口自动领锁：`just implement` 在校验 PRD 后、创建 worktree 前领锁（透传 `--tool` / `--branch`）；`just worktree`（`create.sh`）在分支名匹配 pending PRD 时先领锁、冲突即拒绝创建，创建成功后锁归属自动移交到新 worktree；`just worktree -o`（`open.sh`）打开已有 worktree 时同样尝试领锁（冲突仅提示持锁者、不阻塞打开），领锁记的是解析出的真实分支名。分支名 ↔ PRD 匹配规则的唯一事实源在 `scripts/shared/worktree/prd_branch_match.sh`（slug 与分支全名或分支最后一段相等即命中），与看板的文件名解析保持一致。`just worktree -o <worktree-name>` 接受看板与 PRD 流程里出现的各种名称——分支全名、分支最后一段、PRD slug、PRD 文件名（可带 `.md`）与 `tasks/pending/....md` 路径；精确分支名优先于 slug 等价匹配，命中多个 worktree 时报错并列出候选，未命中时列出当前可打开的 worktree（不猜旧约定路径 `$repo_parent/<名称>`）。
- 执行过程中每个主要步骤后运行 `just prd heartbeat <prd-file>` 续期；锁丢失或归属不符时 heartbeat 非零退出，便于 executor 发现锁已被接管。锁归属 worktree 有持续文件改动时活性探测会阻止误接管，心跳是兜底；主仓库持有的锁没有活性佐证，仍完全依赖心跳。
- 宽松兜底：提交时 `check_prd_lock_conflict` 钩子发现 staged 变更触及他人新鲜锁 PRD 的 `tasks/pending` / `tasks/evidence` 路径会输出警告，但永不阻断提交。
- 看板 ACTIVITY 列：**分支归档优先于一切锁信号**——存在分支名匹配的 worktree 且其中 `tasks/archive` 已有该 PRD 时，无论锁是新鲜还是过期（含带活性佐证的 RUNNING）一律显示绿色 `✔ branch-archived @<branch> · awaiting merge`（收尾已在分支完成，只差合并回主线；清单进度见 CHECKLIST 列，该列同样读分支副本，ACTIVITY 不再重复携带）；其余按锁状态渲染：新鲜锁显示 `RUNNING <tool> <时长> @<位置>`，位置按实际状态解析——锁归属主仓库（`worktree` 为空，例如 `just implement` 领锁后 worktree 尚未建出的窗口）显示 `@主仓库`，归属 worktree 仍存在时显示其当前实际检出的分支，目录已消失且锁里的分支也无处检出时显示归属标签本身（不照抄锁里的 `branch` 快照，否则看板会给出一个用 `just worktree -o` 打不开的名字）；过期锁但归属 worktree 仍有近期改动同样显示 `RUNNING`（活性佐证优先于心跳）；过期且无活性佐证显示 `STALE <最后心跳>`；已在主仓库归档、横幅为 `🧍 待人工验收` 且无活跃锁的记录显示黄色 `🧍 waiting <时长>`；无锁但存在分支名匹配的 worktree 且其中未归档该 PRD 显示黄色 `⚠ unlocked @<branch>`（互斥未生效，需进 worktree 补领锁）；无锁但 PRD 文件或证据目录 15 分钟内有改动显示暗色 `⚡ active <n>m ago`；其余 `-`。

### PRD 人工审查清单

当 PRD 只剩 `Human-Confirmed` 项、验收横幅翻成 `🧍 待人工验收`（此时 PRD 已随交付改动归档，人工验收不再阻塞归档）时，执行方在证据目录 `tasks/evidence/<prd-stem>/` 生成 `human-review-checklist.md`：按审查顺序集中全部未完成项，每项为人类阅读而写——**决策先行**（开头点明要拍板什么、判断错了的后果）、**自足可读**（原样引用 PRD 表述并白话展开，引用只用于核验而非理解）、**稳定锚点**（按章节引用如 `§9.2 Human-Confirmed 第 N 条`，禁止行号——PRD 一编辑行号即漂移）、**渐进披露**（一句话结论 → 引文 → 证据 → 复跑命令放最后）、**证据走人类入口**（视觉呈递物用相对路径内嵌渲染，关键报告行原文摘录，打开命令只作可选深挖）、**回复格式明确**（每项写清回"同意"还是选选项/列差异）、**术语即用即解**（内部黑话首现处给一行白话定义）。涉及拍板的分歧（接受披露 / 要求补测等）给出可勾选的选项。清单携带截图或选项项时，同目录再生成自包含交互版 `human-review-checklist.html`（无外部依赖）：逐步向导、每项点按钮作答、进度存浏览器 localStorage、末页生成可复制的审查结果——Markdown 为静态底稿，两者内容必须一致。清单是审查会话的呈现面，**不是第二事实源**：确认结果回填 PRD §9 与证据包，清单本身留作人工审查的留痕。

当交付流程包含 PR 时，PR 是默认人工审查入口，不能再要求审阅者回到本地清单完成第二次确认。PR 正文必须唯一关联该 PRD（PRD 已随 PR 归档到 `tasks/archive/`，横幅为 `🧍 待人工验收`），列出需要接受的决策，并明确声明“合并即接受这些决策与可见结果，并授权合并后回填验收记录”；稳定的 PR 证据评论必须呈递 §9.1、verifier/CI 结论、可复现命令、证据 hash、内嵌视觉证据或文本摘要，以及验证时的 head/tree 标识。原始证据不进入代码 diff，可由仓库证据发布器推到专用 orphan branch。Squash、merge commit、rebase merge 均可作为接受事件；合并后以最终 Git tree 与 verified tree 相等为回填验收记录的条件，SHA 不同但 tree 相同是正常的。合并后只写验收记录（勾选 `Human-Confirmed`、横幅改 `✅ 已验收`、追加 Change Log），不再移动 PRD。缺声明、缺证据、门禁未绿、未合并或最终 tree 不同，都不得自动勾选 `Human-Confirmed`；最终 tree 不同时已归档的 `PASS` 在重新验证前不再描述主线。完整协议以 `skills/prd/references/pr-evidence-and-merge-acceptance.md` 为准。

用户可见的前端改动还必须在同一条 PR 证据评论里成对展示目标原型图与真实实现截图。每个验收关键状态都要匹配状态、视口、主题、语言和代表数据，注明 prototype source、真实进入路径、实现截图的验证层级、具体对照点与已披露差异；原型只表达设计目标，不能充当真实运行证据。只有确认无任何视觉或交互变化的前端 plumbing 才可写具体 waiver。

`just prd review <prd-file>` 打开该清单（清单槽位内交互 HTML 优先于静态 Markdown）。证据目录解析与看板共用同一套规则（worktree 按 slug 匹配、分支副本优先）——执行发生在 worktree 里，未合并前证据不在主仓库，直接按主仓库路径找会扑空。没有清单时回退打开证据报告（其「人审导航」节是呈递物入口）；两者都没有时列出证据目录现状并退出 1，绝不静默成功。`--print` 只打印解析到的路径、不调用系统打开器，供测试与脚本消费。

## Platform Notes

- Windows 下优先使用 PowerShell 语法
- 文本文件读写显式指定 UTF-8

## Playwright Exception

`tests/playwright-e2e/` 是 Node/TypeScript 包：

- 使用 `pnpm`
- 不使用 `uv`
- 运行方式遵循该目录自己的 `README.md`

## Lint Modes

`just lint` 是默认开发反馈命令，等价于：

```bash
uv run pre-commit run --show-diff-on-failure
```

它使用同一份 `.pre-commit-config.yaml`，并按 pre-commit 默认 staged-files 语义运行；不会默认传入 `--all-files`，不会运行 manual 重复检测 hooks，也不会写入 `.last_linted_commit`。

完整模式：

- `just lint --full`：先把**未跟踪且未被 `.gitignore` 排除**的文件显式喂给 `uv run pre-commit run --files`，再运行 `uv run pre-commit run --all-files --show-diff-on-failure`，通过后写入 `.last_linted_commit`；manual 重复检测 hooks 不属于该模式。
    - 未跟踪那一趟不可省：`--all-files` 只覆盖 git 已知的文件，新建但尚未 `git add` 的文件对它完全不可见。漏掉这趟时，「新增文件后的首次提交」必然踩坑——全量 lint 放行 → test 标记写在未定型的内容上 → `git add -A` 后 `git commit` 的钩子才第一次看到这些文件并 autofix → 内容变了 → `check-test-flag` 判「标记已过期」，人和 agent runner 都只能回头重跑一遍 `just test`。
    - 因此首次引入新文件时，`just lint --full` 可能在未跟踪那一趟因 autofix 改写文件而失败一次；重跑即通过，这与仓库里其它 autofix 钩子的收敛方式一致。
- `just lint --reuse`：显式运行 manual 重复检测 hooks：`jscpd`、`pylint-duplicate-code`，并补跑 `check-architecture`、`check-guidelines-consistency`、`check-max-file-lines`。
- `just lint --repo`：完整仓库检查入口，串行执行 `just lint --full`、`just lint --reuse`、`just test`、`uv run mkdocs build --strict`，并在最后重新确认 full lint/test 标记。

推荐顺序：

1. 本地迭代和提交前频繁运行 `just lint`。
2. 修改复用边界、架构规则、AI 规范入口或疑似重复逻辑时运行 `just lint --reuse`。
3. 普通本地交付运行 `just test` 和相关专项验证。PRD 归档、合并前或明确要求完整仓库检查时运行 `just lint --repo`。

## AI Adapter Sync

Claude 和 Cursor 入口按 `AGENTS.md` 的路由表选择标准页。新增标准页时同步更新规范索引和这张表。

`docs/guides/ai-pr.md` 和 `docs/guides/agent-dataset.md` 是共享 PR 交付工具的配套指南，默认作为上游维护文件同步；其他项目文档仍由项目维护。

`just sync-template` 默认模式只同步上游维护的基础设施（`justfile.shared`、`scripts/shared/*`、`scripts/build/*`、`.pre-commit-config.yaml`、`hooks/shared/*`、E2E 基础设施等）。`pytest.ini` 与 `ruff.toml` 需要保留项目自己的 markers、addopts 和 lint 例外，因此归项目所有，默认不同步。默认模式也**不同步 AI 适配层文件**：

- AI 规范源：`docs/ai-standards/*`
- Copilot 入口：`.github/copilot-instructions.md`、`.github/instructions/*.md`
- Cursor 入口：`.cursor/commands/cursor.md`、`.cursor/rules/*`
- 跨工具入口摘要：`AGENTS.md`、`CLAUDE.md`

这些文件派生项目常会自定义（改入口指向、调整规范），默认覆盖会破坏项目定制，因此只在 `just sync-template --all` 模式才作为同步候选出现。实现见 `scripts/shared/template/sync_template.sh` 的 `_is_ai_adapter_file`。

当同步候选包含当前正在运行的 `sync_template.sh` 时，脚本会先在同目录临时目录准备新文件，再原子替换路径，避免 Bash 执行期间读到被原地截断的脚本。

模板包含 Skill 更新时，`just sync-template` 与 `just sync-local-skills` 遵守以下稳定契约：

- 显式配置的目标与当前检测到的工具适配器可以同时生效；同一批选中的 Skill 会同步到全部目标。
- 默认探测只认工具自己读取的 skills 目录（如 `~/.claude/skills`、`~/.codex/skills`），不写入需要二次转发的中间层目录：转发一旦停下，Skill 就只更新在中间层里、工具实际看不到。
- `AI_SKILLS_DIRS` 接受以冒号分隔的任意 skills 目录，供新增、临时或未内置适配的 Agent 使用。
- Skill 更新候选会忽略 `__pycache__/` 与 `*.pyc`；本地 Python 字节码缓存不会单独触发 `UPDATE`。
- 非交互的 `scripts/sync_template.sh --skill <name>` 只更新目标中**已存在**的同名 Skill，不会创建首次安装目录；没有可更新安装时明确失败。
- 首次安装仍走交互式 `just sync-local-skills`；未检测到目标时才展示当前内置适配器供选择。

内置适配器是随工具生命周期增删的便利清单，目前包含 Codex、Claude、Pi、Qoder、Kimi Code、CodeBuddy 与 KedaCode；它们不是永久支持承诺。交互安装与非交互更新必须共用 `scripts/shared/template/sync_template.sh` 中的同一份适配器注册表，守卫测试保护上述工具无关契约，不为单个适配器建立永久性断言。

## Pre-commit Configuration Sync

`.pre-commit-config.yaml` 由模板上游维护，已通过 `scripts/shared/template/sync_template.sh` 的 `_is_upstream_owned()` 纳入同步清单。派生项目**不要直接手改**该文件——本地修改会在下次 `sync_template` 时被覆盖。

同步方式：

```bash
./scripts/shared/template/sync_template.sh
```

在 TUI 中选中 `.pre-commit-config.yaml` 的更新项并应用即可。应用后建议验证：

```bash
uv run pre-commit validate-config
uv run pre-commit run --all-files
```

### 项目差异如何处理

如果某个 hook 在不同派生项目需要不同行为（例如 Alembic 迁移文件名使用 `-` 还是 `_` 作为分隔符），**不要把差异写进 `.pre-commit-config.yaml`**，而应让 hook 脚本自身支持自动探测或通用参数：

- 优先在 `hooks/shared/<hook>.py` 中增加自动探测逻辑
- 次选通过环境变量或命令行参数让脚本自适应
- 避免在 YAML 里硬编码项目特定值

这样 `.pre-commit-config.yaml` 在所有项目中保持一致，模板改动可以一键同步到所有下游仓库。

### 项目私有 hook 放哪里

如果某个项目确实需要独有的 pre-commit hook，不要塞进 `.pre-commit-config.yaml`，建议：

- 把检查逻辑做成独立脚本，放到项目私有的 `hooks/`（非 `hooks/shared/`）目录
- 在 CI 或 `justfile` 中调用，而不是 pre-commit 统一配置
- 若该 hook 具有通用价值，优先提交到上游模板，让所有派生项目受益

## Quality Check Flags

`just lint --full` 和 `just test` 会把通过状态写入 Git 目录下的本地标记文件：

- `.last_linted_commit`：绑定当前分支、HEAD 和 lint 有效 tree；未变更时，后续 `just lint --full` 走快速路径。
- `.last_tested_commit`：前 3 行绑定当前分支、HEAD 和 test 有效 tree（`check-test-flag` 只读前 3 行），第 4 行记录选集策略版本、第 5 行记录运行模式；`just test` 入口同时校验策略版本，防止旧核心档标记误命中新纯增量入口。
- 对于刚 `git init`、尚无首个 commit 的仓库，flag 会绑定当前分支、`no-commit` 和对应有效 tree，因此模板仓库复制后可在首次提交前正常运行 `just test` / `just lint --full` / `git commit` 流程。

`just test` 在入口处先读 `.last_tested_commit`：若分支、HEAD、test 有效 tree 和策略版本均未变化，则直接打印提示并退出，避免重复 pytest。如果 test 标记不命中，则进一步读 `.last_linted_commit`：命中时跳过 lint 前置直接进入 pytest，未命中时才执行 `SKIP=check-test-flag just lint --full`。这种"两级快路径"是 warm tree 上 `just test` 能稳定低于 30s 的关键。CI 环境（`CI` 非空）下会禁用这两条快路径，强制走完整 lint + pytest，避免跨 job/host 的 flag 文件泄漏掩盖回归。测试成功后会同时刷新 test 标记和 full lint 标记，避免刚跑完 `just test` 后再次执行完整 full lint。本地 pytest 默认使用 `-q`，CI 下回退到 `-v`。

### `just test` 的超时兜底

`just test` 通过 `uv run --no-sync python` 启动 `scripts/shared/just/with_timeout.py`，让依赖同步仍在 `just lint --full` 和 `uv run pytest` 的超时预算内。脚本在顶层命令超时或正常退出后都回收进程树。POSIX 上对独立进程组发送 SIGTERM，超时清理时在宽限期内轮询并回收已退出的直接子进程。进程组清空即可返回，仍有后代存活时继续等待，宽限期结束后用 SIGKILL。Windows 上在派生命令前加入 Job Object，关闭 Job 的最后一个句柄时由系统终止残留进程。

这么做是因为 `just test` 的真实死法不是跑得慢，而是**顶层进程退出后 lint / pytest 子树还活着**——曾出现手敲的三次 `just test` 在 14 小时后仍常驻内存，只杀顶层进程对这种情况完全无效。

| 环境变量 | 默认值 | 作用域 |
|---|---|---|
| `JUST_LINT_TIMEOUT_SECONDS` | `1800` | `just test` 内的 `just lint --full` 前置 |
| `JUST_TEST_TIMEOUT_SECONDS` | `3600` | `just test` 内的 `uv run pytest` |
| `WITH_TIMEOUT_GRACE` | `10` | POSIX 上 SIGTERM 到 SIGKILL 的宽限秒数 |

默认值只用来把"挂死"和"跑得慢"区分开，取值刻意宽松，健康的运行不可能碰到；测试套件特别慢的项目在自己的 `.env` 或 shell 里调高即可。**超时触发时 `just test` 以退出码 124 结束**（沿用 GNU `timeout` 约定），这表示被回收而非测试失败，排查时应先看是什么卡住了。

`killpg` 前必须排除 0 号组（语义是"调用者自身所在的组"）和 1 号组（init）——两者都不可能是子进程独立建出来的组（那个组 id 恒等于子进程 pid），而误伤它们会直接打死 runner 自己。这条不变量由 `tests/guards/shared/test_with_timeout.py` 守卫。

### `just test` 的 pytest 参数

各项目的测试策略差异很大，因此 `just test` 不硬编码 pytest 参数：

| 环境变量 | 默认值 | 作用域 |
|---|---|---|
| `JUST_FULL_TEST_FLAGS` | `-n auto` | `just test all` / `just test real` 附加的参数 |
| `JUST_LOCAL_TEST_FLAGS` | `--no-header -p no:cacheprovider`（模板根 `justfile` 覆盖为 `--no-header -p no:cacheprovider -n4`） | 本地 AST 增量批次附加的参数 |

两个 `*_FLAGS` 都可以设为空串表示不附加任何参数。

**两个默认值都不是对所有项目成立的**，用 `pytest-testmon` 做增量的项目两条都会踩：

- `-n auto` 走 pytest-xdist 并行，而 testmon 与 xdist 互斥、这类项目通常也不声明 `pytest-xdist`，于是 `just test all` 直接报错——而 `just test all` 往往是 agent runner 的 verification command，一旦报错整条验证链都会断。改设 `JUST_FULL_TEST_FLAGS="--no-testmon"`，顺带满足"全量档必须无视 `.testmondata` 强制全跑"。
- `-p no:cacheprovider` 用来省掉 `.pytest_cache` 写盘，但 testmon 在 configure 阶段会读 cacheprovider 提供的 `lf` 选项，禁用后直接 `INTERNALERROR ... KeyError: 'lf'`，本地增量批次根本跑不起来。改设 `JUST_LOCAL_TEST_FLAGS="--no-header"`。

`-q` / `-v` 不在这两个变量里：本地档默认 `-q`、CI 下自动回退 `-v`。

三个变量都用环境变量而非 just 变量：`import` 进来的 just 变量不允许被导入方重定义（just 1.53 报 `multiple definitions`）。派生项目可以在自己的 `justfile` 里用 `export JUST_FULL_TEST_FLAGS := "..."` 声明——项目私有的 `justfile` 不会被 `just sync-template` 覆盖。

`just lint --full` 的快速路径仍会执行轻量的 `check-test-flag`，除非调用方显式设置 `SKIP=check-test-flag`。如果 `SKIP` 跳过了除 `check-test-flag` 以外的 hook，本次 full lint 不会写入 `.last_linted_commit`。

当 Git index 中存在新增、复制或重命名进入 `tasks/archive/` 的 PRD 时，`just lint --full` 不使用快速路径，而是强制运行完整 `pre-commit`。这是因为 archive PRD 验收检查依赖 staged 状态，需要和提交阶段保持一致。

## Duplicate Detection Hooks

重复检测 hooks 被设置为 `manual` stage，不会在默认 `git commit`、`just lint` 或 `just lint --full` 中运行；需要通过 `just lint --reuse`、`just lint --repo` 或 CI/CD 的显式 reuse diagnostics 步骤运行：

- `jscpd`：跨 Python / TypeScript / JavaScript 的复制粘贴检测，版本由 `.pre-commit-config.yaml` 的 `additional_dependencies` 固定
- `pylint duplicate-code`：Python 结构级重复检测，版本由 `pyproject.toml` 与 `uv.lock` 固定

重复检测区分"候选文件"和"比较语料"：候选文件来自当前变更；`jscpd` 比较 `src/backend/`、`frontend/` 与 `frontend-public/`，`pylint duplicate-code` 比较 `src/backend/`。这样可以阻断新增重复，同时避免历史重复让干净工作区的 `just lint` 永久失败。

执行与性能约束：

- 两个重复检测 hook 均声明 `require_serial: true`。wrapper 每次调用都做一次全量语料扫描，若允许 pre-commit 按 CPU 分片并行传参，`--all-files` 会同时启动 N 份完全相同的全量扫描，内存与耗时放大 N 倍。
- `jscpd` 默认没有任何忽略规则、也不读取 `.gitignore`，wrapper 通过 `--ignore` 显式排除 `node_modules`、`dist`、`build`、`.next`、`coverage` 等依赖与构建产物目录，避免扫描产物导致单次扫描耗时数十分钟、内存数 GB。

常用调试命令：

| Command | Purpose |
|---|---|
| `just lint --reuse` | 运行所有复用、架构和规范一致性诊断 |
| `uv run pre-commit run jscpd --hook-stage manual --all-files` | 验证 jscpd hook 可执行 |
| `uv run pre-commit run pylint-duplicate-code --hook-stage manual --all-files` | 验证 pylint duplicate-code hook 可执行 |

若需要对干净工作区中的指定历史文件强制运行重复扫描，可临时设置 `DUPLICATION_CHECK_FORCE=1`。

误报处理优先级：

1. 复用已有函数或提取公共规则
2. 如果是合法相似 DTO / schema，缩小候选变更或在代码审查中说明
3. 不为绕过检测而复制逻辑或降低全局阈值

## Codex macOS 通知

macOS 用户可以把 Codex CLI 的 `notify` 事件转发到系统快捷指令：

```bash
just codex-notify install codex通知
just codex-notify test codex通知
```

该能力会把顶层 `notify` 写入 `~/.codex/config.toml`，并在 Codex 完成 `agent-turn-complete` 事件时调用 macOS 快捷指令，快捷指令输入中包含当前任务仓库名和当前 Git 分支。详细步骤见 `docs/guides/codex-notifications.md`。


## Local Dev Seed Data (`just seed-dev`)

- 带用户登录态的派生项目应提供幂等的 `scripts/dev/seed_dev_data.py`，用于在本地开发库中创建 1～2 个固定测试账号（例如普通测试用户），并在执行结束时打印账号与密码。
- `just seed-dev`（定义在 `justfile.shared`）统一负责加载 `.env` / `.env.local`、拦截 `APP_ENV=production` 防呆并执行 `scripts/dev/seed_dev_data.py`。
- **禁止**把本地开发测试账号/密码写进生产后端启动逻辑；新开 worktree 或 AI 进行浏览器验收前，直接运行 `just seed-dev` 即可获得可用测试账号。
- **不额外为 `scripts/dev/seed_dev_data.py` 增加专门的静态审查（守卫测试）**：`justfile.shared` 与脚本自身已具备多层运行时防护（拦截 `production` 环境、限制本机回环地址），且该脚本变更频率低、不进入生产构建与运行时主链路，常规规范已由 `just lint` 覆盖；单独维护守卫测试的 ROI 过低。仅当后续 `scripts/dev/` 下的初始化脚本增多需要统一约束，或出现过误删校验/误连远端库风险时，再考虑补充。
