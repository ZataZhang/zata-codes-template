# GitHub 仓库初始化与 Issue 分流

## 初始化新仓库

`just copy` 创建本地项目。创建 GitHub 仓库并绑定远端后，在**新项目目录**运行以下命令。需要 GitHub CLI、仓库管理员权限，以及可管理 Actions 设置、仓库设置和标签的凭据。

```bash
gh auth status
just github-init
```

先核对输出中的 `owner/repo`、开关变化和缺失标签。GitHub CLI 的默认远端和 `GH_REPO` 都可能影响目标。确认目标与策略后运行 `just github-init --apply`，再用 `just github-init` 复查。已有项目如只想补标签，使用下方的独立命令。

| 功能 | 应用后的设置 | 使用场景 |
| --- | --- | --- |
| Issues 与基础标签 | 开启并补齐缺失标签 | 把明确的任务分给负责人 |
| Discussions | 开启 | 讨论需求和方案，确定执行范围后建立 Issue |
| Actions | 开启 | 运行现有工作流。只提交启用字段，不指定可用动作范围 |
| Squash merge | 允许 | 可将一个 PR 压成一次提交，保留其他合并方式 |
| 合并后自动删除源分支 | 开启 | 今后合并 PR 时由 GitHub 清理符合条件的远端源分支 |
| Wiki | 关闭 | 使用仓库内的 `docs/`。已有 Wiki 的项目先核对内容和访问需求 |
| Projects | 开启 | 在仓库中显示项目入口，跨仓库协作时可关联已有的组织项目 |
| Auto-merge | 保持原设置 | 自动合并按团队策略决定 |

例如，一个功能同时需要平台提供接口和业务端接入，可以在两个仓库各建一个 Issue，再把它们加入同一个 [GitHub Project](https://docs.github.com/en/issues/planning-and-tracking-with-projects/learning-about-projects/about-projects)。用表格维护负责人和目标日期，用看板跟踪进度，用路线图查看时间安排。初始化只开启仓库的 Projects 功能。需要共用看板时，分别[将同一个项目关联到各仓库](https://docs.github.com/en/issues/planning-and-tracking-with-projects/managing-your-project/adding-your-project-to-a-repository)。命令不会创建看板、改变仓库可见性或安装本地钩子。

命令按仓库设置、Actions、标签的顺序执行。遇到权限限制、超时或回读不符时会停止，已成功的步骤保留。核对组织策略和实际状态后重新预览，再执行即可补齐剩余差异。

## 初始化仓库标签

维护者先运行 `gh auth status` 和 `just github-labels`，核对输出的仓库及待创建列表。确认目标后运行 `just github-labels --apply`，补齐四个类型、一个待分流状态和三个优先级。已有标签的颜色和说明保持不变。若中途失败，检查权限后重新预览、补建即可。初始化只需每个仓库执行一次，不会配置 Agent 或自动合并。

## 选择模板

在仓库的 Issues → New issue 页面选择最接近问题的模板。标题写清模块和要解决的问题，例如 `[Bug] 切换项目后仍显示上一个项目的附件`。提交前删除截图或日志里的令牌、客户信息和业务原文。

| 场景 | 模板标签 | 最有用的信息 |
| --- | --- | --- |
| 已有行为出错 | `type/bug` | 复现步骤、实际与预期结果 |
| 需要新增或改变用户可见的行为 | `type/feature` | 使用场景和可验证的结果 |
| 内部结构调整 | `type/refactor` | 要保留的行为和回归验证方式 |
| 文档、配置或运维工作 | `type/task` | 交付物和完成条件 |

## 登记与执行

- 四个模板默认附带 `status/backlog`。提交后核对类型和状态标签，缺失时由有权限的成员补齐。模板不会指定负责人或优先级。分流时按项目现有约定选择 `priority/P0`、`priority/P1` 或 `priority/P2`。
- 已有正式 PRD 时先查找关联 Issue，避免重复建单。项目已接入 KedaCode 且需要按 PRD 执行时，沿用项目的 PRD 发布流程。正文中的链接只供参考，模板不会添加 `source/prd`。
- 登记需求不代表授权执行。仅已接入 KedaCode 的项目在明确同意入队后才添加 `agent/ready`。模板不会开启自动合并，也不会改变已有 Issue 的状态。
