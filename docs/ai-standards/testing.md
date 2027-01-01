# Testing Standards

## 自动验证与人工介入的边界

自动验证与自动修复应在请求人工审阅前完成。Agent 应主动完成适用的测试、证据收集、独立验证与 CI；需要人工决定时，呈递已有结果、具体阻塞及最小决策项。

人工明确接受、合并、关闭或接管任务后，按人工决定完成收尾；不得仅因历史验证失败、旧状态标签或证据清单未补齐而重新启动自动验证。人工作出的收尾决定优先于默认的验证重试与补验流程。自动阶段未完成的验证应如实保留为历史记录，不伪造通过结论，也不把它重新变成人工决定后的阻塞。

只有出现新改动、具体缺陷或用户明确要求时，才启动与其相关的验证。普通询问、进度查看或讨论不等于人工接受或接管；人工介入前仍应完成自动闭环。人工明确接管后，依照其指令协作，不擅自恢复自动验证循环。

## Validation Is Mandatory

完成实现前，必须运行与改动范围相匹配的验证。

优先策略：

- 小改动跑最相关的 targeted tests
- 文档或规范改动至少跑一致性检查和 `mkdocs build`
- 后端行为变更跑对应的 `pytest`
- 会改变 API、CLI、前端流程、后台任务、持久化、启动或部署行为时，补充最高可行保真度的真实入口验证

门禁失败时，先确认是不是本次改动引入的：在 `git archive HEAD | tar -x -C <临时目录>` 导出的干净副本里跑同一条命令，结果相同就是既有问题——交付说明里写明复现方式，另开任务处理，不混进当前改动。不要用 `git stash` 做这个对照：stash 栈在同一仓库的所有 worktree 之间共享，可能弹出别的会话的改动。

## Realistic Validation

测试分层应覆盖“逻辑正确”和“真实入口可用”两件事。

常见层级：

- unit：验证纯逻辑、边界条件和错误分支
- integration：验证模块组合、存储适配、配置解析和跨层契约
- real entry：通过项目实际入口验证行为，例如 HTTP API、CLI、应用启动、worker job、migration、service composition root
- user flow：通过 Playwright 或等价端到端流程验证用户可见行为
- sandbox/live：仅在外部服务行为无法用本地替身证明时使用，且必须显式 opt-in

规则：

- 不要求所有变更都上 live 外部服务，但必须说明最高可行保真度是什么。
- mock 可以用于慢速、昂贵或不稳定依赖；关键边界本身需要尽量保持真实，例如路由、配置加载、序列化、数据库迁移或启动装配。
- 需要凭据、沙箱账号或外部服务时，验证命令必须用环境变量显式开启，并记录无凭据时仍需通过的 fallback 验证。
- PRD 或 planning 任务必须写明真实入口、mock 边界、数据/环境需求、命令或人工沙箱流程，以及该验证是否阻塞验收。

## PostgreSQL / MySQL Validation

模板声明 PostgreSQL 与 MySQL 为受支持的持久层方言。涉及 ORM 查询、数据库类型、事务、
约束或 Alembic migration 的变更，必须考虑两种方言的行为差异。

- CI 对两种数据库分别运行迁移升级与迁移相关集成测试；只在 SQLite 上通过不构成这两种
  方言的兼容性证据。
- 新增/修改 migration 时，至少验证两种数据库上的 `upgrade head`、关键数据结果与可支持
  的 downgrade。数据库专属分支要由对应服务实际执行，不能只 mock dialect 名称。
- 某个方言的全套测试尚不能运行时，不得因此取消它的迁移 smoke test；报告清楚未覆盖的
  测试范围和阻塞原因。

## Test Double Boundaries

替身（fake server、stub、注入的 completion callable）可以替掉慢、贵或不稳定的依赖，但**不得替一个不受我们控制的外部系统凭空断言它的输出形状**。

区分两种替身：

- **替传输**：替掉网络、时延、计费和不确定性，数据形状仍由我们这侧的契约决定。合法。
- **发明契约**：替身手写出一份"外部系统应该长这样"的响应，而没有任何东西验证过生产代码真的能引出这个形状。这不是测试，是把假设固化成了绿灯。

规则：

1. 替身产出的数据若本应由外部系统（LLM、第三方 API、硬件）生成，则必须另有一道检查把**生产侧的指令或 schema**与**消费侧的解码器**绑在一起。这道检查的词汇表要从解码器常量派生，不要重抄一份——两份手写描述迟早漂移，那正是事故的形状。
2. 替身不得是某段生产代码的唯一执行者。只有替身路径会绕开的代码（提示词构造、schema 生成、请求组装）必须有自己的用例。
3. 缺凭据、缺配置或缺外部服务时，**停下来报告并交人补齐**，不得用替身顶上去再宣称完成了真实入口验证。此时正确的结论是"未验证 + 阻塞原因"，而不是"通过"。
4. 依赖"环境恰好没有某项配置"的跳过守卫等同于没有守卫。守卫里的环境变量名必须与配置层真实读取的名字一致；更好的做法是在用例内用 `monkeypatch` 显式构造出该状态，让用例在任何机器上都真的运行。

> 真实教训：模板 Agent 的 e2e fake server 手写了 `command_type` / `canonical_key` / `command_index` 的正确形状，而生产系统提示词从未告诉模型这些键名。e2e 长期全绿，真实 LLM 路径一次都没跑通过。同一测试文件里 14 条单测全部注入 `completion` 替身，`_system_prompt()` 因此零覆盖。同一次排查还发现一条跳过守卫查的是早已废弃的变量前缀，于是那条"无 API Key"用例其实一直依赖开发机恰好没配 key。

## Frontend Visual Validation Fidelity

前端截图或录屏必须标注验证层级。不得把组件预览、临时路由或手工注入状态称为真实入口验证。

验证层级：

- `component preview`：直接渲染组件、使用 Storybook、创建临时预览路由，或手工注入 props/state
- `production composition`：使用生产中的 Dialog、Portal、Provider、布局容器和响应式约束，但允许替换后端数据
- `real user flow`：从项目真实页面入口操作，通过真实路由和交互到达目标状态
- `live integration`：真实用户流程连接真实后端及必要外部服务

规则：

1. 前端视觉改动至少验证到 `production composition`。涉及弹窗、浮层、Portal、父级布局、滚动容器或响应式约束时，单独的 `component preview` 不得作为验收证据。
2. 改动用户流程、请求结果状态或跨组件交互时，应优先通过 Playwright 或等价方式从真实页面入口到达目标状态。无法完成时，必须记录阻塞条件、实际验证层级和未覆盖风险。
3. 后端依赖可以 mock，但与目标改动相关的生产布局边界不得 mock，包括实际父容器、Dialog/Portal、Provider、主题、字体、视口和响应式断点。
4. 临时预览页只能用于开发诊断，不得单独证明真实入口可用，且必须在交付前删除。
5. 视觉证据必须记录验证层级、进入目标状态的操作路径、mock 或手工注入边界、浏览器、视口、主题，以及截图对应的具体断言。
6. 未执行真实用户流程时，结论必须写成“组件预览通过”或“生产组合验证通过”，不得写“真实验证通过”“完整流程通过”或“E2E 通过”。
7. 涉及响应式布局或可变内容长度时，必须覆盖与风险对应的代表性边界。同一功能同时面向手机与 PC，
   或分别实现移动端与桌面端页面时，应覆盖手机竖屏和桌面横屏视口；其他情况按风险覆盖窄视口、
   长文本、多行内容或滚动状态。
   涉及支持中英文的界面文案时，应检查受影响界面的两种语言状态：中文界面可以保留英文，英文界面
   不得出现中文用户界面文案，除非当前需求明确要求该页面或状态使用中文演示。
8. 生成截图本身不等于视觉验收通过。Agent 必须检查最终渲染结果，并说明证据如何证明目标问题已经解决。
9. 用户可见的前端改动通过 PR 交付时，PR 证据必须把“目标原型图（design intent）”与“真实实现截图（按实际验证层级标注）”成对呈现。两者尽量使用相同状态、视口、主题、语言与代表数据，并写明要对照的具体差异；原型图不能冒充生产验证，真实截图也不能用重建 mock 替代。纯类型生成、API client 等无视觉/交互变化的前端改动可以写明具体 waiver，不得用笼统的“不适用”。

## Python Test Workflow

优先使用仓库现有命令：

- `just test`（本地 AST 纯增量测试，见下节「测试分层与本地纯增量」）
- `just test all`（本地手动全集 `-m ''`，含 slow / real_api / redis；通过后刷新提交标记）
- `just test-changed`（只跑与当前工作区改动相关的 AST 增量测试，不写提交标记）
- `uv run pytest ...`

若 `just test` 的 lint 步骤失败，错误信息会显示该步骤的退出码和最后 200 行输出。

手动运行架构和规范检查时，沿用 pre-commit 的 Python UTF-8 模式，确保中文 Windows 环境也能输出检查结果：

- `uv run python -X utf8 hooks/shared/check_architecture.py`
- `uv run python -X utf8 hooks/shared/check_guidelines_consistency.py`
- `uv run mkdocs build`

## 测试分层与本地纯增量

本地开发、PR 与 `main` 常规推送共享同一套 Python 测试选集规则：用 Python 标准库 `ast`
解析 `src/` 与 `tests/`（并含 `scripts/`、`hooks/` 模块索引）的静态 import 反向依赖图，
从工作区或基线差异出发做传递闭包，取代固定核心名单与词根猜测。日常验证只跑关联增量，
静态 import 难以捕捉的动态回归由「有提交才跑」的每日 Nightly 双库全量统一兜底（窗口 ≤ 24h）。

| 运行位置 / 档位 | 入口 / CI 步骤 | Python 测试范围 | 说明 |
|---|---|---|---|
| 本地默认增量 | `just test` / `just test-changed` | `not slow and not real_api and not redis` ∩ AST 关联测试 | 单次 pytest 批次，命中文件不设预算截断；`test-changed` 不写提交标记 |
| CI 增量档 | ci.yml `Run incremental test suite`（`mode == 'incremental'`） | 同上，按 PR `HEAD^1` 或 push `before..after` 计算 | PostgreSQL / MySQL matrix 各自单次启动 pytest，只跑选中文件 |
| CI 常规全量 | ci.yml `Run full test suite`（`mode == 'full'`） | `not slow and not real_api and not redis` 全集 + JUnit | 未知影响当次回退、按需 Nightly、手动 `run_full_suite=true` 触发，跑后执行成本棘轮 |
| 明确免测 | `mode == 'skip'` | 不启动 pytest | 本地 `just test` 在 lint 通过后写带原因提交标记；CI 保留文档/前端构建/E2E/冒烟 |
| 本地手动全集 | `just test all` | `-m ''`（含 slow / real_api / redis） | 本地全量验证入口；需要本地提前跑全量时手动执行，通过后刷新提交标记 |

**本机与 CI 的墙钟不可互比**：成本棘轮秒数上限只在 CI 强制（见「全量档成本棘轮」）。CI 增量档与
Nightly 全量档都由真实 PostgreSQL / MySQL 服务矩阵执行，双库全量与棘轮在每日有新提交的 Nightly
统一兜底，不再要求每次 push 到 `main` 都跑全量。

### 派生项目的本地快速档

模板默认沿用 AST 选测。需要缩短本地提交等待的派生项目可在项目 `justfile` 中导出
`JUST_LOCAL_TEST_MODULE`（Python 模块名）。仅在未设置 `CI` 的 `just test` 本地档调用
`python -m <模块名> --list`，标准输出每行一个测试文件，诊断写入标准错误。选测失败或空清单
不能写入通过标记。共享命令继续负责 lint、超时、pytest 与标记校验，标记绑定模块名及清单摘要。

共享实现 `scripts.shared.testing.local_core` 读取项目维护的 `tests/core_set.txt`，合并工作区内
仍存在的新增或改动的 `tests/**/test_*.py`。名单为空、路径无效或无法取得 Git 差异时退出。
只改源码时仍执行核心名单。使用前需核对项目核心用例并保留远程增量和全量兜底。

快速档可能漏掉间接调用方。需要本地扩大验证范围时使用 `just test-changed` 或 `just test all`。
PR、主干、Nightly、手动全量和 `just test real` 不使用项目快速档。

### 本地纯增量与 AST 反向依赖选测

唯一选集内核在 `scripts/shared/testing/test_tiers.py`（`classify_change_paths`），本地
`just test` / `just test-changed` 调用 `local-plan`，CI `Choose test tier` 调用 `ci-plan`，
二者只相差「差异从哪里来」：本地汇总工作区相对 `HEAD` 的暂存、未暂存与未跟踪差异；远程 PR
用合并提交第一父 `HEAD^1`，`main` push 用事件 `before` 到 `HEAD` 的范围（基线对象缺失时先
`git fetch origin <base>` 补拉，补拉失败判未知影响）。CI 收集使用 `--no-renames`，删除与
重命名的旧路径都保留。

AST 依赖图规则：

1. 扫描 `src/` 与 `tests/`（并含 `scripts/`、`hooks/` 便于脚本被直接 import 时建边），跳过
   `.venv`、`node_modules`、`__pycache__`、`playwright-e2e`；为每个文件建立规范模块名索引。
2. 用 `ast` 提取 `Import` 与 `ImportFrom`：`level > 0` 按所在包解析相对导入，记录包 `__init__.py`
   与 `from pkg import submod` 的子模块目标，建立 `目标模块 -> 导入方文件` 反向邻接表。
   对于 `src/pkg/leaf.py`，`pkg.leaf` 和 `src.pkg.leaf` 在删除前后都指向同一模块。
   仅为测试目录内唯一且不与标准库或顶层包冲突的模块建立裸名别名，避免把 `import types` 关联到业务包中的 `types.py`。
   仅在模块顶层连续导入区确认 `from typing import TYPE_CHECKING` 后，忽略紧随该导入区的
   `if TYPE_CHECKING:` 正分支中的直接导入。保留 `else`、函数内延迟导入以及绑定不明确的路径。
   如果变更源码只剩类型引用且没有可映射的测试，仍按未知影响兜底。
3. 从变更模块名做带 `visited` 集合的 BFS 传递闭包，收集所有可达且现存于磁盘的 `tests/**/test_*.py`。
   删除的模块不在磁盘上时仍按其历史模块名匹配现有 import 引用，命中仍引用它的测试。
4. 语法错误的文件不静默吞掉：变更文件语法错误判未知影响；非变更文件在 stderr 打诊断并跳过其边。

路径分类口径（按非免测路径逐一判定）：

- **明确免测 Python**：命中 `TEST_EXCLUDED_SUFFIX_PATTERN` 的文档/图片等后缀、`mkdocs.yml`
  经基线对比确认仅改已有顶层 `nav`（别名、缺 nav、重复 nav 或插件配置变化不算）、命中前端专项正则
  （`TEST_TIERS_FRONTEND_PATTERNS` 未设置时使用脚本内置模板默认范围，本地与 CI 一致）。
  仅当**全部**原始改动路径都明确免测（或差异为空）时返回 `skip`；免测路径与可映射路径混合时走增量。
- **可映射增量**：`tests/**/test_*.py` 直接入选；`src/` 与测试辅助 `.py` 走 AST 传递闭包；
  子目录 `tests/<subpkg>/conftest.py` 纳入该子目录（含嵌套）全部测试；`alembic/`、`alembic.ini`
  映射迁移相关守卫测试；工具链与工作流配置（`justfile`、`justfile.shared`、`.kedacode.toml`、
  `.github/workflows/`）映射到 `tests/guards/` 守卫测试；`hooks/`、`scripts/` 取 AST 关联测试与
  按脚本词干匹配的守卫测试并集，未命中具体守卫时回退 `tests/guards/` 全部守卫测试。
  只要任一非免测路径未映射到测试，整个计划判未知，不做部分增量放行。
- **未知影响（返回 `full`）**：全局 Python 运行时配置 `tests/conftest.py`（含根 `conftest.py`）、
  `pytest.ini`、`pyproject.toml`、`uv.lock`、`.pre-commit-config.yaml`；基线缺失/补拉或解析失败；
  变更文件语法错误；无映射命中的非免测路径（含完全无测试调用方的新模块）；以及非 `skip` 但选中测试集为空的兜底。

本地行为细则：

- `just test` 增量命中时只做一次 pytest 调用，显式传入全部选中的测试文件路径与
  `-m "not slow and not real_api and not redis"`，绝不把空参数交给 pytest（意外收集 0 条以退出码 5 失败处理）。
- `just test` 明确免测时跳过 pytest、打印免测原因，在 lint 通过后写入带原因的提交标记。
- `just test` 遇到未知影响时，不隐式回退固定核心名单，也不在本地强跑可能长达数分钟的全量：若仓库存在
  `tests/guards/` 守卫测试，打印提示并运行 `tests/guards/` 作为本地快速兜底，全量责任留给远程 CI，
  通过后写入标记（第 5 行记录 `guards-fallback`）；仅当仓库连守卫测试都不存在时退出 **2** 并提示执行
  `just test all`。需要本地提前跑全量时可随时手动执行 `just test all`。
- `just test-changed` 与 `just test` 共用同一次选集结果（无预算截断），免测时打印原因退出 0 且不写标记；
  遇到未知影响时明确提示影响面无法收窄并以退出码 **2** 退出。

### 提交门禁与本地标记语义

`check-test-flag` 校验 `.last_tested_commit` 的前三行（分支、HEAD、test 有效 tree），与旧版一致；
`just test` 自身额外校验第 4 行选集策略版本（当前 `ast-incremental-v3`）。第 5 行记录本次运行模式
（`incremental` / `skip` / `guards-fallback` / `full` / `real`），供人工核对，不参与同树快路径判定：

- 同树快路径要求分支、HEAD、有效 test tree 与策略版本全部匹配；旧核心档写入的无版本标记不会误命中新入口。
- 测试标记命中时跳过 pytest；`.last_linted_commit` 命中时跳过 lint 前置。本地 pytest 默认 `-q`，
  设了 `CI` 环境变量时 `-v` 且禁用两条快路径。`just test all` 全量通过后同样刷新标记与策略版本。
- 提交标记表示「本地关联增量测试（或 `just test all` 全量）已通过 / 明确免测已确认」，不再代表固定核心名单绿。
- testmon 预热快照（`testmon_seed.py publish`）只在 `just test all` 全量成功后发布，避免增量局部结果污染全量快照。

守卫分工：`tests/guards/test_local_core_tier_budget.py` 守护 justfile、conftest、CI workflow 与
成本棘轮接线及 `test-budget.json` 上限自洽；`tests/guards/shared/test_test_tiers.py` 覆盖 AST 导入解析、
闭包/循环/删除/子目录 conftest 行为、免测/未知分类、基线补拉失败回退与 Nightly 去重；
`tests/guards/shared/test_tier_recipes.py` 守护共享 recipe 参数与空选集行为。

### 原型静态资源选测

`docs/prototypes/` 直属 HTML 和 `prototype-registry.js` 仅免 Python 测试。
以下文件改动选中 `tests/guards/shared/test_prototype_assets.py`，与其他路径的测试取并集。

- 公共资源 `assets/prototype.js`、`assets/prototype.css` 和 `assets/prototype-*.js`、`assets/prototype-*.css`。
- 一级原型目录的 `index.html`，以及有此入口时同目录及其 `assets/` 直属的 JS、CSS。

守卫检查页面中相对引用的本地脚本和样式表是否存在、资源是否非空。它不执行脚本，不替代交互验收。
未覆盖的 JSX、构建脚本、资源删除和其他未知路径仍回退全量。混合改动不因包含原型而免测。

### 动态依赖与专项测试

根目录 `.gitignore` 的变更交给守卫测试，`tasks/evidence/<任务>/evidence.json` 关联证据守卫。
仅处理现存普通文件，其他未知 JSON 和未覆盖的删除仍回退全量。

项目可以在 `tests/ci-test-map.json` 中按组列出 `paths` 和 `tests` 两个非空数组。
两者都使用仓库相对完整路径，不接受通配匹配。示例为
`[{"paths":["src/forms/schema.json"],"tests":["tests/test_forms.py"]}]`。
所有命中组与 AST 关联测试取并集。修改映射本身、映射损坏、命中组缺少测试、
全局配置变化或存在未知影响时执行全量。新增脚本和资源需单独登记，不能直接豁免整个目录。

### CI：PR 与 main 常规推送纯增量

模板保留 PostgreSQL、MySQL 两个并行任务。每个任务只为当前数据库指定镜像，另一个服务的
[镜像表达式返回空字符串](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#jobsjob_idservicesservice_idimage)。
每个任务使用同一个 `matrix.database_url` 跑迁移和测试。迁移至自托管机器前，先核对
[并发隔离和数据卷保留策略](checks/engineering/self-hosted-runners.md)。

- `Choose test tier` 步骤只运行 `test_tiers.py ci-plan`（不在 workflow 里复制路径正则或选集逻辑）。
  它输出 `mode=incremental|skip|full` 到 `$GITHUB_OUTPUT`，写测试路径清单文件，并把选中文件
  与命中原因（直接改动的测试 / AST 直接依赖 / AST 间接依赖 N 跳 / 子目录 conftest / 专项规则）或
  跳过原因、未知回退原因写入 `$GITHUB_STEP_SUMMARY` 与日志。
- `mode == 'incremental'`：matrix（PostgreSQL / MySQL）各自读取清单数组，非空校验后
  单次 pytest 调用附加 `--junit-xml="$RUNNER_TEMP/ci-incremental.xml"`。随后
  `check_test_budget.py --incremental-plan "$RUNNER_TEMP/ci-test-plan.json" --junit-xml "$RUNNER_TEMP/ci-incremental.xml"`
  把计划选中的文件数、JUnit 实际条数（含跳过）、失败、错误、跳过和 pytest 墙钟秒数写入摘要。
  测试失败时仍尝试报告，缺少报告时不伪造结果。统计步骤不改变 pytest 退出状态，也不执行全量耗时门禁。
  占比的分母是同一数据库最近可用的主干全量用例数（`TEST_COUNT_CACHE`），按数据库隔离。
  基线无效时显示“暂无有效基线”。历史基线可能落后，比例可以超过 100%，不能据此推断代码覆盖率或节省的时间。
  增量只读缓存，无需再次收集全库。
- `mode == 'skip'`：跳过增量与全量 pytest 步骤，仍运行 lint / pre-commit、Alembic 迁移、MkDocs 严格构建、
  模板发布包构建冒烟、前端构建与 Playwright no-auth 浏览器测试。前端专项检查因此独立保留，纯前端 PR
  不再需要陪跑 Python 测试。
- `mode == 'full'`：当次运行常规全量 `Run full test suite`（产出 JUnit 并运行 `check_test_budget.py
  --enforce-seconds`）。未知影响不会导致 CI 失败，而是当次跑全量。
- `main` 推送（增量或全量）失败继续触发 `report-main-failure` 自动创建或追加「main CI 失败」Issue；
  按需 Nightly 与手动 `workflow_dispatch` 失败也走同一告警 job。该 job 使用 `always() && failure()`，
  避免 `nightly-precheck` 失败导致下游 skipped 时告警被一并跳过。PR 失败在 PR checks 中直接可见。

### 按需 Nightly 双库全量与手动全量

- `.github/workflows/ci.yml` 声明 `schedule`（`0 19 * * *` UTC，北京时间次日 03:00）与
  `workflow_dispatch` 布尔输入 `run_full_suite`（默认 `true`）。concurrency group 含
  `github.event_name`，避免 Nightly 与 `main` push 因共用 `refs/heads/main` 互相取消。
- `nightly-precheck` job 在每次运行最前面执行（仅标准库 `urllib` REST 查询，不依赖 `gh`，job
  `permissions` 声明 `actions: read`）：仅当事件为 `schedule` 时，查询同一 workflow（`ci.yml`）在
  默认分支上最近一次 `event=schedule`、`status=success` 运行的 `head_sha`，与当前 `github.sha` 比较：
  - **相同**：输出 `should_run=false`，`frontend-build`、`validate-template`、`e2e` 三个重 job 因 job 级
    `if` 全部跳过（不装依赖、不起数据库服务、不跑测试与构建），快速结束并在 summary 注明无新提交。
  - **不同 / 无历史 / API 失败**：保守输出 `should_run=true`，重 job 正常运行；`ci-plan` 识别到
    `schedule` 事件后给出 `mode=full`，执行双库常规全量、JUnit 产出与成本棘轮。
  - 非 `schedule` 事件：`nightly-precheck` 不发网络请求直接输出 `should_run=true`（避免下游 job
    因 `needs` 被跳过而触发 `success()` 短路陷阱）。
- 手动 `workflow_dispatch` 默认 `run_full_suite=true`：`ci-plan` 直接给 `mode=full`，跳过 `head_sha`
  判断强制执行双库常规全量与成本棘轮；手动指定 `run_full_suite=false` 时按 `HEAD^1` 差异走常规分类。
- 静态 import 图看不到的极少数动态反射 / 字符串加载回归，最迟在下一次有新提交的 Nightly 全量暴露；
  首次 Nightly 或历史记录缺失时会保守跑全量，不留空窗。

### 旧核心名单退役与下游兼容

- 默认选测**不再读取** `tests/core_set.txt` 或 `.test_durations.json`，`test-core-refresh` 与
  `test-tier-report` 共享命令已退役。仓库中保留的 `tests/core_set.txt` / `.test_durations.json`
  文件仅作 `just test-debt` 参考输入与 `just copy` 现有拷贝兼容，不再决定任何测试是否被执行。
- `tests/conftest.py` 保留 `--core-tier` 选项名作为**兼容过滤开关**：仅当项目自定义
  `JUST_LOCAL_TEST_FLAGS` 仍显式带 `--core-tier` 时，按同一份 `build_local_plan()` 的 AST 增量
  集合做收集前过滤（不并入名单、不并入 core 标记；未知影响退化为全量收集）。默认 `just test`
  不经过该开关，而是直接传显式文件路径。
- 下游使用 `pytest-testmon` 时可继续自定义 `JUST_LOCAL_TEST_FLAGS`（例如 `"--no-header -n0 --testmon"`，
  避免 `-p no:cacheprovider` 触发 testmon 读取 cache `lf` 选项失败）与 `JUST_FULL_TEST_FLAGS`
  （例如 `"--no-testmon"` 或 `-n0`）。

### 全量档成本棘轮

分层只决定**成本落在哪一次**，不会让成本消失：本地被压低的同时，CI 全量档仍随套件线性变长。
所以总成本也要一道上限，否则「积累」只是从每次提交挪到每次 PR。

- 用例条数（含跳过）只作统计，不参与判定。CI 显式传入 `--enforce-seconds`，仅在整档墙钟耗时超过 `test-budget.json` 的 `ceilings.seconds` 时触发预算失败。本地默认只出报告。测试失败仍由 pytest 阻断。CI 摘要展示相对最近一次可用主干全量基线的条数变化，仅主干推送或定时全量成功通过预算检查后更新缓存。缓存缺失时只显示总数。全量档口径为
  `pytest tests/ -m "not slow and not real_api and not redis"`，即 CI 的 `Run full test suite`，
  **不是** `just test all`。CI 有 PostgreSQL / MySQL 两个 matrix job，共用同一份上限，按较慢的
  一侧校准。
- CI 在全量档步骤产出 junit，随后由 `scripts/shared/testing/check_test_budget.py` 比对并**超限即红**，
  结果同时写进 step summary。该步骤放在 `validate-template` job 的**末尾**，这样超限不会遮住
  它前面的文档构建与发布冒烟。
- 本地自查：`just test-budget`（会跑全量档；墙钟只出报告，注明「仅供参考」）。
- 墙钟首次超限就按下节排查，保留原预算验证瘦身效果。

### 测试瘦身

1. **定位成本。** 对照本轮新增或改动的用例，运行 `just test-debt` 查看重复代码块和耗时基线。
   CI 全量步骤 `Run full test suite` 的 `--durations=10` 列出本次运行最慢的准备、执行和清理阶段。
2. **先瘦身。** 同一对象的前后状态可串成一次流程，保留每个回归断言。反复建仓或启动服务时，优先复用
   耗时的准备工作，保持用例间状态隔离。删除用例前确认其保护的行为已下线或仍由等价检查覆盖。
3. **按原预算复核。** 比较改动前后的收集条数及同口径实测耗时，在两个数据库的全量 CI 中分别核对耗时上限。
   只有在瘦身后仍需为新增能力保留额外测试成本时，才调整耗时上限。在同一 PR 记录已尝试的优化、仍需保留的
   覆盖及其成本。墙钟上调需有可归因于新增覆盖的 CI 耗时证据，单次慢运行不足以定出新上限。

### 派生项目如何接入

随 `just sync-template` 分发的（上游所有）：`justfile.shared` 中的测试命令与 `test` 配方、
`scripts/shared/testing/*`（AST 选集、棘轮、瘦身证据）、`tests/guards/shared/test_test_tiers.py`、
`test_check_test_budget.py` 和 `test_tier_recipes.py`。**项目只应通过下面这些项目自有的入口定制，
直接改共享脚本会在下次 sync 被覆盖：**

| 项目自有项 | 作用 |
|---|---|
| `TEST_TIERS_FRONTEND_PATTERNS`（环境变量，可选） | 每行一个 Python 正则，匹配完整仓库相对路径；未设置时默认使用 `test_tiers.py` 中的模板前端覆盖范围，本地与 CI 共用。无效正则保守回退全量 |
| 根 `justfile` 的 `export JUST_LOCAL_TEST_FLAGS` | 本地增量 pytest 附加参数，模板默认 `--no-header -p no:cacheprovider -n4`（不含 `--core-tier`） |
| `tests/conftest.py` 的兼容开关 `--core-tier` 与 `pytest_ignore_collect` | 仅下游旧自定义 flags 显式传入时按 AST 计划过滤收集；默认入口不依赖它 |
| `test-budget.json` | 全量档 `seconds` 上限按项目 CI 实测口径校准 |
| `.github/workflows/ci.yml` 的 `ci-plan`、增量/全量步骤、`nightly-precheck` 与棘轮步骤 | 若项目迁移自旧 workflow，按本页「CI：PR 与 main 常规推送纯增量」与「按需 Nightly」整段对齐，不要在 YAML 里另写路径映射 |

旧派生项目升级本版本时：移除根 `justfile` 中 `JUST_LOCAL_TEST_FLAGS` 里的 `--core-tier`，删除本地
覆盖的 `test-changed` / `test` 旧实现以使用 `justfile.shared`，并将 conftest 与 CI workflow 对照同步。
AST 反向依赖图按 import 关系匹配测试文件，不依赖固定的层目录名或文件名相同词根。

## 真实数据库测试（realdb）

部分 integration 测试（跨连接会话失效、两域物理隔离等）经
``TestClient(create_app())`` 或 ``SessionLocal`` 直接写入 ``DATABASE_URL``
指向的真实数据库，SQLite / 内存替身无法复现这些语义。这类测试必须打
``@pytest.mark.realdb``，并接受四层防线的约束：

1. **外部写者防呆**：``tests/conftest.py`` 的
   ``_guard_shared_database_external_writer`` 在选出 realdb 测试时先探测 ``just run`` 的
   后端端口监听（需与 run-state 记录的 ``DATABASE_NAME`` 同库），命中即 ``pytest.exit``
   （见下节「与 dev server 共用数据库」）。
2. **哨兵（sentinel）**：``tests/conftest.py`` 的 ``_realdb_residue_sentinel``
   autouse fixture 对 realdb 测试做前后主键快照对比（覆盖
   ``admin_user`` / ``public_user`` 两张表），任何净新增/净删除直接 fail
   并列出泄漏行。
3. **自动登记清理**：``tests/backend/conftest.py`` 的 ``build_client`` 对
   realdb 测试返回 ``TrackedTestClient``，自动登记 ``/auth/register`` 创建的
   用户 ID；``seed_admin`` 种入的管理员 ID 也自动登记。``entity_registry``
   fixture 在 teardown 按精确 ID 删除（见 ``tests/realdb_test_support.py``）。
4. **守卫测试**：
   - ``tests/guards/test_realdb_marker_required.py``：请求 ``build_client`` /
     ``seed_admin`` 的测试必须打 realdb 标记。
   - ``tests/guards/test_realdb_xdist_manifest.py``：静态声明的
     ``_REALDB_TEST_FILES`` 清单必须与实际的模块级 realdb 标记一致。

### 表结构只由迁移提供

测试库的 schema 只由 Alembic 迁移链建立。``tests/backend/conftest.py`` 的会话级
``_setup_backend_database`` 调 ``create_tables()``（内部即 ``alembic upgrade
head``，与 ``create_app()`` 走同一个迁移操作），不再用
``Base.metadata.create_all`` 从模型建表——这里只是把迁移提前到会话开始，不多做一步。

禁止在共享真实库上用 ``create_all`` 的原因：它对已存在的表一律跳过、只建缺失的
新表。当模型新增了表、而迁移尚未应用时，它会先建出新表、却补不上旧表的新列，
造出「新表已建、旧表缺列」的半成品 schema；紧随其后的 ``create_app()`` 迁移在
重建那张新表时就撞 ``DuplicateTable``，把库卡在迁移不完整的状态。建在一次性
SQLite 引擎（``sqlite://``）上的测试库不受此限，仍可用 ``create_all``。

### 判定 realdb 标记的陷阱

pytest 9 起 ``Mark.__eq__`` 不再与字符串相等、且 ``Mark`` 不可哈希，所以
``"realdb" in request.node.iter_markers()`` 恒为假。必须用
``tests.realdb_test_support.has_realdb_marker``（内部比较 ``mark.name``）。
哨兵、registry、build_client 都已统一走这个辅助函数。

### xdist 并行调度

pytest.ini 用 ``--dist=loadgroup``。xdist 自带的 ``LoadGroupScheduling`` 只按
nodeid 里的 ``@<组名>`` 后缀分组，不读 marker。realdb 测试写真实库，哨兵快照
在跨 worker 并行时会把其他 worker 的写入误判为残留。因此
``tests/conftest.py`` 的 ``pytest_xdist_make_scheduler`` 用自定义调度器把
``_REALDB_TEST_FILES`` 里的测试收进同一 scope（同一 worker 串行），其余测试
回退到文件级分组保住并行度。

新增写真实数据库的测试文件时，必须：打模块级 ``pytestmark = pytest.mark.realdb``
、经 ``build_client`` / ``seed_admin``（自动登记清理）、并同步更新
``tests/conftest.py`` 的 ``_REALDB_TEST_FILES``（否则 manifest 守卫测试会失败）。

### 与 dev server 共用数据库

``just run``（dev server）和 ``just test`` 都从 ``.env.local`` 读同一个 ``DATABASE_URL``，所以
「边开着前端边跑测试」会让两者同时写同一个库：dev server 的写入会落进正在跑的 realdb 用例的
前后快照窗口，被残留哨兵当成「该用例泄漏」；测试里的整库收敛操作也可能改坏你正在使用的数据。

因此 ``_guard_shared_database_external_writer`` 在选择到 realdb 测试时先探测外部写者，命中即
``pytest.exit`` 并打印可操作提示，而不是跑完再报一堆错。判据是**库身份**，不是端口：

- ``.env.run-state`` 里的 ``BACKEND_PORT`` 有监听者，**且** run-state 记录的 ``DATABASE_NAME``
  与本次测试要写的库名相同 → 拦截并打印库名。
- 端口上有监听者但库名不同 → 是别处进程（主仓 / 另一个 worktree）占了同名端口、与本库无关，
  **不拦**。这正是 worktree 里 ``just test`` 被主仓 dev server 误拦的根因。
- 旧格式 run-state 没有 ``DATABASE_NAME``（或库名解析不出）→ 无法证明不是同库，**保守拦截**。
- ``just run`` 保存端口时把 ``.env.local`` 指向的库名写进 run-state，两边必须成对存在；
  守卫测试 ``tests/guards/test_shared_database_guard.py``（真实本地监听 + 真实 run-state）与
  ``tests/guards/test_runtime_port_state.py`` 把这条契约钉住。

通用守卫只负责端口、库名与状态文件。「库里是否有仍在执行的运行」依赖业务表结构，由项目**可选**
提供：在 ``tests/realdb_test_support.py`` 定义 ``find_live_nonterminal_runs()``，返回
``(运行标识, 状态)`` 列表，守卫会把它作为额外的拦截信号。没有定义时该信号关闭，守卫仍按
端口 + 库名判据工作，不会崩溃也不会静默放行；钩子抛 SQLAlchemy 错误（库不可用、表未建立）时
同样交给测试自身暴露问题，守卫不越权。

正确姿势是跑 realdb 测试前停掉 ``just run`` 与前端活跃会话。确实需要共用同一个库（例如调试需要
保留开发数据）时，用 ``ALLOW_SHARED_DATABASE=1`` 显式跳过守卫，此时残留哨兵仍会因外部写入误报，
需自行判断。

## Guard Tests

`tests/guards/` 下的测试是**守卫测试**：它们断言仓库自身的约定、hook 行为、
构建脚本契约和公共 API 契约没被破坏，而不是验证业务功能逻辑。业务功能测试
放在 `tests/` 根目录或 `tests/backend/`。

### 失败时如何处理

**守卫测试失败，修复触发它的源代码、配置或脚本，不要修改守卫测试本身来让
测试通过。** 改测试让失败消失等于拆掉规则本身——失败本来就是在告诉你有人
破坏了约定。例如 `test_alembic_migration_naming.py` 失败，说明某个迁移文件
名违反了命名约定，正确做法是改那个迁移文件名，而不是放宽测试断言。

仅当**约定本身需要变更**时才修改守卫测试，且必须同步更新对应的约定文档。

### 为什么单独成目录

守卫测试和业务测试混在一起时，AI 编码代理无法区分二者：它的默认目标是"让
测试通过"，而改测试是最短路径。集中到 `tests/guards/` 并在每个文件头标注
guard test，是为了让代理第一眼识别"这是规则本身，不是被规则约束的对象"。
每个守卫测试的 module docstring 都以"守护 X 的守卫测试（guard test）"开头，
并指向本节。守卫测试清单见 `tests/guards/README.md`。

### 所有权划分：shared/ 与根目录

本仓库是会被分发（sync）到派生项目的模板源，因此 `tests/guards/` 按**被测
对象的所有权**划分子目录，与 `hooks/shared/`、`scripts/shared/` 的 shared
前缀约定同构：

- `tests/guards/shared/`：守护 upstream-owned 代码（`hooks/shared/*`、
  `scripts/shared/*`、`scripts/build/*` 等）的守卫测试，在
  `sync_template.sh` 的 `_is_upstream_owned()` 清单中，随 sync 一起分发，
  与被守护的 shared 代码走同一条分发生命周期。
- `tests/guards/` 根目录：守护项目自有对象（`src/`、`alembic/`、根目录
  compose/env 模板、`pyproject.toml`、`skills/` 等）的守卫测试，不进 sync
  分发面。

新增守卫测试时按被测对象归位；混合体（同一文件既测 upstream-owned hook 又
测项目自有配置）应拆开。两个目录的守卫测试同等生效，划分只影响 sync 分发
范围。

### 提交保护

修改 `tests/guards/**` 会触发 pre-commit hook `check-guard-test-modification`：
默认拒绝提交，提示确认这是有意的规则更新。确认后设置环境变量再提交：

```bash
GUARD_UPDATE_ACK=1 git commit ...
```

AI 代理默认不会设置该变量，因此会被 hook 拦下——这是"指令被忽略"时的最后一
道硬门禁。

## Playwright Boundary

`tests/playwright-e2e/` 是**独立的 TypeScript/Node.js 包**。

规则：

- 包管理器使用 `pnpm`
- 不要对该目录强加 Python SSA 命名规则
- 先看 `tests/playwright-e2e/README.md` 和 `docs/guides/e2e.md` 的适配说明

### 模板同步边界

E2E 基础设施（runner、配置、共享 fixtures/scripts、README）是上游模板维护的共享层，`just sync-template` 会自动提示同步。`support/` 与 `page-objects/` 会承载项目 API、环境解析与项目 UI 形态，和项目特定的 `tests/` 用例一样归项目维护，默认被 `config.toml` 的 `project_skip_paths` 排除，不会被模板覆盖。运行时产物（`.auth/`、`node_modules/`、`playwright-report/`、`test-results/`、`.env.e2e.local`）永远不会出现在同步列表中。

包内 `tests/playwright-e2e/.gitignore` 同样归上游维护，只覆盖包自身的通用产物。项目特有的忽略规则（自建 venv、自定义证据目录等）写在仓库根 `.gitignore` 里，用相对仓库根的路径声明——根 `.gitignore` 本就是项目所有，写在那里不会与 sync 争抢同一个文件。

### E2E 数据清理

E2E 默认跑在开发库上（`just worktree` 的专用库除外），`just e2e` 结束时只停服务、**不清数据**。用例自己创建的持久化数据（注册的用户、发布的文章、上传的文件、授权记录等）必须由用例自己清理，否则每跑一轮就在共享库里多一批测试数据，直接出现在公开列表和管理后台里。

- 优先在 `afterEach` / fixture teardown 里清理，保证用例失败时也会执行；复用 `support/cleanup.ts` 的 `CleanupRegistry`，按创建的逆序执行。
- 优先走产品自带的删除入口（带同源头的 Cookie 写接口、作者删除、管理端删除）。逻辑删除能让数据从用户可见的列表消失就够用；不要为了清理在 E2E 里直连数据库。
- 一次性数据用带时间戳或随机后缀的标识命名，便于事后按前缀定位和手动清理。
- 确实无法清理的数据（产品无删除入口、物理删除需要直连库等），在用例文件头注释写明会留下什么、以及如何手动清理。
- 自己写流程、不走 `session.fixture.ts` 的用例同样适用：fixture 自带清理，手写流程要自己接。

本节是规范，不是校验器：不新增检查前后行数的守卫。发现残留时，先判断是用例漏了清理，还是产品缺少删除入口，再决定补用例还是另开任务。

### AI Agent 常用命令

`just e2e` 是单命令入口，会自动启停 `backend + admin 前端 + public 前端`。服务已在运行时直接复用，跑完自动 `just down` 清理。

```bash
# 首次运行先安装依赖
just e2e-install

# 最稳妥：无需登录的测试，一行跑通
just e2e no-auth

# 跑单个文件 / 目录
just e2e tests/smoke/public-home.no-auth.spec.ts
just e2e tests/smoke

# 有头模式（弹出浏览器），--headed 可放在任意位置
just e2e tests/smoke/public-home.no-auth.spec.ts --headed
just e2e --headed tests/smoke/public-home.no-auth.spec.ts

# 全量测试（需要凭据，见下文）
just e2e

# smoke 测试
just e2e smoke

# 查看 HTML 报告
just e2e-report
```

### 凭据

`no-auth` 测试不需要凭据。

涉及登录的测试（`smoke` / `chromium` / `admin` project）默认从项目根目录 `.env.local` 读取种子凭据，后端启动时会自动创建对应用户：

```bash
# public 用户
APP_BOOTSTRAP_EMAIL=user@example.com
APP_BOOTSTRAP_PASSWORD=user123

# admin 用户
AUTH_ADMIN_BOOTSTRAP_USERNAME=admin
AUTH_ADMIN_BOOTSTRAP_PASSWORD=admin
```

如需覆盖，可在 `tests/playwright-e2e/.env.e2e.local` 中设置：

```bash
PLAYWRIGHT_IDENTIFIER=<public 邮箱>
PLAYWRIGHT_PASSWORD=<密码>
PLAYWRIGHT_ADMIN_IDENTIFIER=<admin 用户名>
PLAYWRIGHT_ADMIN_PASSWORD=<密码>
```

`.env.e2e.local` 优先级高于 `.env.local`。缺少凭据时，相关 setup 会失败，此时应改跑 `just e2e no-auth` 或先配置凭据。

### 测试结果

`just e2e` 会把视频、截图、trace、junit.xml 写入按运行时间戳命名的目录：

```text
tests/playwright-e2e/test-results/2026-07-02T11-31-08/
```

HTML 报告仍固定在 `tests/playwright-e2e/playwright-report/`，可用 `just e2e-report` 打开。

`just test`（本地档）会先读 `.last_tested_commit` 与 `.last_linted_commit` 两个本地通过标记：test 标记（含第 4 行策略版本）命中时直接跳过 pytest，lint 标记命中时跳过 lint 前置。当 `just test` 增量测试通过或明确免测跳过且 lint 通过后，会同时刷新 test 与 full lint 标记。本地调用默认使用 `pytest -q`，设置 `CI` 环境变量时回退 `-v` 并禁用两条快路径。提交门禁 `check-test-flag` 仍校验标记的分支、HEAD 与有效 tree（见「提交门禁与本地标记语义」）。本地默认运行 AST 纯增量测试，不再使用固定核心名单（见「测试分层与本地纯增量」）。

交付前建议：

- 日常迭代先跑 `just lint`，确认 staged 变更与真实 pre-commit hook 一致。
- 涉及复用边界、架构、AI 规范入口或重复风险时补跑 `just lint --reuse`。
- 普通本地交付运行 `just test` 和相关专项验证（文档、纯前端、仅导航改动本地自动免测 Python 测试）。文档受影响时运行 `uv run mkdocs build --strict`。PRD 归档、合并前或明确需要完整仓库检查时运行 `just lint --repo`。本地或 PR 上 `just test` 只跑 AST 关联增量；未知影响在本地会提示 `just test all`、在远程当次自动回退全量，日常双库全量与成本棘轮由有新提交的每日 Nightly 兜底（见「测试分层与本地纯增量」）。

## AI 实现后的验证证据

使用 `just ai implement` 实现 PRD 时，Agent 必须生成可审查的证据包，而不是直接勾选 Acceptance Checklist。

> **证据留存策略**：KedaCode 默认在 `tasks/evidence/<PRD 文件名去掉扩展名>/` 留存验证结果，无 PRD 时使用 `tasks/evidence/issue-<编号>/`。仅提交脱敏的 `*.verification-plan.md`、`*.evidence-report.md` 和 `*.verifier-report.md`。截图、录屏、日志及原始输出留在本地。自定义目录以 `.kedacode.toml` 和本机配置为准，发布前核查 Git 忽略规则。

流程：

1. **生成验证计划**：executor 在 `tasks/evidence/<prd-basename>/<prd-basename>.verification-plan.md` 中列出每条验收项对应的可执行验证命令或 e2e 用例。
2. **先写 oracle 再写实现**：验收项对应的测试必须在实现之前写好并跑红，那次红色运行就是最诚实的负控。测试留到最后写，失败的多半是脚手架（响应结构猜错、缺 fixture、collection marker、测试数据撞库），而那时修复最贵。跑红之后逐条核对失败原因，红得对才算负控；断言里若有「健康对照」（另一条本应照常工作的数据、服务或子进程），还要单独确认对照在当前环境真能跑通——对照自己起不来时，修复后照样会红，红绿都不再有判别力。
3. **收集证据**：executor 执行验证命令，把命令输出、测试日志、截图、录屏按 `rv-id` 命名保存到 `tasks/evidence/<prd-basename>/`。所有验证命令第一次跑就 `tee` 进证据目录——原始日志是跑命令的副产品，不是事后补的独立任务。
4. **写证据报告**：executor 在 `<prd-basename>.evidence-report.md` 中解释每条证据对应哪个验收项、证据显示了什么、为什么能证明验收项成立。
5. **提交前脱敏扫描**：`just ai implement` 在进入 verifier 之前运行 `scripts/shared/just/scan_evidence_secrets.sh`，命中即失败。凭据泄漏是机械可判的，绝不该消耗一整轮验证。一次性凭据（邀请链接、重置链接、token）不要截图，先关掉 reveal 再拍状态视图。
6. **独立 verifier 审查**：`just ai implement` 自动启动一个 verifier Agent，默认使用与 executor 不同的 AI 工具；verifier 只读审查证据与 PRD 验收项的匹配度，输出 `<prd-basename>.verifier-report.md`，结论为 `PASS` 或 `REJECT`。
7. **finding 分级**：verifier 的每条 finding 必须标 `BLOCKER` / `NON-BLOCKING` / `SECURITY`，判据只有一句——**这条补齐后，结论有可能从 PASS 翻成 FAIL 吗？** 只有 `BLOCKER` 才 REJECT。缺原始日志、命名不整齐、已通过测试的对称变体、没有验收项声明的额外覆盖，都是 `NON-BLOCKING`，记录后带走，不消耗轮次。多条 `NON-BLOCKING` 不能叠加成 `BLOCKER`。
8. **轮次上限**：最多 2 轮。第 2 轮 verifier 只复查第 1 轮的 `BLOCKER` 和证据变更带来的新 `BLOCKER`，不对已接受的证据开新的 `NON-BLOCKING` 战线。2 轮后仍有 `BLOCKER` 时流程停止，在证据报告里写 `Open Items For Human Review` 交人决定——没有第 3 轮。轮次计数落在 `<evidence-dir>/.verifier-round`。
9. **回填验收清单并归档**：独立 verifier 返回 `PASS` 后，executor 必须把证据充分支持的非人工验收项更新为 `[x]` 并标注证据；`Human-Confirmed` 项保持未勾选。随后完成 Final Reconciliation，按执行侧完成状态选择 `🧍 待人工验收` 或 `✅ 已验收` 并归档。若验证确实无法完成，不得代勾或改写未证明条目：只能使用 `⏸️ 验证阻塞`，保留执行侧空框并额外填写非空 `Validation blocker` 与 `Validation follow-up` 后归档；这不是待人工验收，后续须补新证据并回到正常门禁。归档只代表代码落地。人工确认可来自对话/审查清单，或符合既有 PR merge 验收契约的事件；`⏸️ 验证阻塞` 的 PR merge 不得回填人工验收。证据未映射、未获 verifier `PASS`、仍有相关 `BLOCKER`，或只是打开/批准未合并 PR 时，不得勾选。
10. **前端强制视觉证据**：如果 PRD 涉及 `frontend-admin/` 或 `frontend-public/` 的用户可见改动，证据目录必须同时包含目标原型图与至少一个真实实现 `.png` / `.jpg` / `.webm`，并按验收关键状态形成可对照配对；纯非视觉改动必须写具体 waiver。通过 PR 交付时，两类图片必须直接呈递在 PR 证据评论中。
11. **图必须就地嵌进报告**：证据目录里的每张静态图（`.png` / `.jpg`）都必须在 `<prd-basename>.evidence-report.md` 里用 `![<说明>](<相对路径>)` 嵌入——报告与图片同目录，本地 Markdown 预览直接渲染。图片被 `.gitignore` 排除、在 GitHub 上是坏图，所以嵌图旁要标注「本地图片」并附 `open "<绝对路径>"`；标注与命令是嵌图的补充，不是替代品。只写一行 `open` 命令、让人粘完命令才看得见截图，不算呈递。录屏无法内联渲染，免嵌图。
12. **最终校验**：verifier 通过后，`just ai implement` 运行 `scripts/shared/just/check_prd_evidence.sh`，确认静态图都已就地嵌入、且前端视觉证据存在，缺任一项都阻止流程结束。
13. **工具不可用**：verifier 默认工具不可用时，降级到与 executor 相同工具；相同工具也不可用时，流程暂停并提示人工，不自动回退到 executor 自检。

### 证据链完整性（按风险分层）

证据链是成本，要花在失败有爆炸半径的地方。每条 oracle 按所属变更点的 `R0`–`R3` 分级决定深度：

| tier | 必须记录 |
|---|---|
| `R0` / `R1` | 一条能真正区分**本次改动**失败的断言。不写证据链字段——通用 `build`/`lint` 不算判别力。 |
| `R2` | 追加关键值来源、必须穿过的真实边界、禁止的旁路、fresh-state 独立观察、证据对应的最终代码树。 |
| `R3` / 人审项 | 再追加负控与预期红色表现。 |

不写 `tier` 视为 `R3`，背全套——减免要靠明确声明风险来换。一份 PRD 超过 3 条 `R2`/`R3` 是范围信号，先回去看拆分。

`R2`/`R3` 的具体要求：

- UI 显示或复制的 URL、token、ID、命令、载荷必须从 UI 原样提取并用于后续动作，禁止重构等价值或硬编码替代路径。
- 写 API 返回成功后，必须用新的 browser/request/process/DB session 经消费者入口读取，证明事务提交与持久化已经完成。
- 前端流程必须断言浏览器实际请求的 canonical path、method 与 contract；已知 legacy/重复前缀需有负断言。
- 影响入口、关键值构造、代理/路由、事务、存储、消费者或断言的相关改动会使旧证据失效，必须在最终代码树重新收集。
- 真实运行或现场报告反驳已归档的 verifier `PASS` 时，旧验收立即失效；重开或创建关联回归 PRD，修复并重新独立验收后才能再次归档。人工验收时发现 PRD 自身的 oracle / 范围未达成同属此类：把 PRD 移回 `tasks/pending/` 重开（横幅 `⬜ 未开工`、Change Log 记录发现了什么）；交付与 PRD 一致但需求本身变了，则保留已归档 PRD 作交付记录、新开关联 PRD。归档后只允许写验收记录，不原地修补。

**禁止为了可测性修改生产代码。** 不得为了让负控能变红而往 `src/` 或前端 app 加故障注入开关、失败模式、test-only 配置项、计数器或观测钩子。合法来源依次是：实现之前先跑红的那次运行、测试边界打桩（`monkeypatch` / fixture / 依赖覆盖）、`tests/` 下的 fake 或子类。都不行就记 `negative_control: not feasible — <原因>`——"做不到"是被接受的结论，不构成为测试重塑产品的许可。红已必然（如实现前接口不存在）或同一改动里别的测试已带判别对照时，记 `negative_control: not needed — <原因>`。

人工终点审查时，按风险地图顺序查看证据包，重点抽查高风险 oracle 结果、前端截图/录屏和 verifier report。

## Change Recording

当任务带有 PRD 或 planning 记录时，记录实际执行的验证命令和结果。

## CI 前置检查与 PR 结果复用

PR 必须包含当前基线并通过 Alembic 单头检查，才会启动后续构建、测试与打包。基线落后时先更新分支再重跑。

派生项目按影响范围选择任务时，可用 `scripts.shared.testing.verified_pr.changed_paths(base_sha)` 检查第一父提交和完整路径。空集或读取异常时运行全量。路径白名单和用例清单由项目维护。主干从同一基线重新计算检查集合，再传给 `verified_run(required_jobs, skipped_jobs=..., matrix_pattern=...)`。成功项与预期跳过项必须各出现一次，互斥矩阵的其他分片不得出现。任务汇总成功不能替代分片证据。

main 推送时，`nightly-precheck` 核对同仓已合并 PR、推送前的第一父提交、PR 运行标题中的基线、PR 头与合并结果的 Git 文件树，并检查合并前最近一次匹配运行和工作流列出的必需任务均成功。全部匹配才复用，来源链接见任务摘要。直接推送、证据不全、接口异常或文件树不同都会执行原检查。PR、手动运行和定时全量不使用该快捷路径。变更任务名或矩阵时同步调整 `verified_pr.py` 的调用参数。复用时不写入新的全量用例数基线。
