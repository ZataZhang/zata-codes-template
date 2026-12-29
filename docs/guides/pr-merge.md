# GitHub 推送与 PR 合并

新项目先按 [GitHub 仓库初始化](github-issues.md) 预览并应用协作设置和标签。已有项目通过 `just sync-template` 一起选取共享命令、钩子、GitHub 脚本、模板、工作流和测试。旧同步器若看不到新条目，先同步 `scripts/shared/template/sync_template.sh` 再运行一次。项目自有的 CI 和 MkDocs 导航需单独核对。已定义同名命令的项目会优先使用自己的版本。

## 防止误推 main

每份新克隆执行一次 `just install-push-guard`。命令将 `hooks/shared/pre-push` 复制到 Git 钩子目录，同一克隆的所有 worktree 共享。重复安装相同版本是安全的。若已有不同的钩子或配置了 `core.hooksPath`，命令会停止，请手动整合并确保检查能读取完整的标准输入。

钩子检查所有远端的目标分支。直接推送、强推、删除 main 或将其他分支推到 main 都会被拒绝。一次推送包含多个目标时，只要其中有 main 分支，整批都会停止。名为 main 的标签不受影响。

请推送功能分支并创建 PR。管理员也遵守这条本地规则，`just pr-merge` 通过 GitHub 合并，不受影响。未安装钩子、绕过 Git 钩子或通过网页操作时，这项保护不生效。

## 合并 PR

本命令用于已有 PR，完整的对话式交付继续使用 [just ai pr](ai-pr.md)。先用 `gh auth status` 确认当前账号。在本仓库执行下列命令，将 215 换为实际 PR 编号。

| 命令 | 行为 |
| --- | --- |
| `just pr-merge 215 --dry-run` | 只检查一次，未就绪时返回非零状态，不合并 |
| `just pr-merge 215` | 每 30 秒检查一次，最多等待约一小时，适用的检查成功后 Squash 合并 |
| `just pr-merge 215 --no-wait` | 仅仓库管理员可提前合并，允许 CI 排队或运行中，合并后由 main 接管验证 |

管理员也默认等待。仅在管理员明确同意本次提前合并时使用 `--no-wait`，可叠加 `--dry-run` 预览。提前合并后需跟进 main 的 Actions 结果。此命令只约束使用它的调用者，有写权限的人仍可从网页或其他客户端合并。

命令检查目标为 main 的开放、非草稿 PR。合并状态不明、有冲突、审核要求修改或仍需审批时停止。等待期间 PR 更新后需重新检查并执行命令。最终合并绑定首次检查的提交 SHA。

默认匹配模板 `CI` 工作流的六项检查。预检 `Nightly head_sha precheck` 和 `Alembic heads` 必须成功。其余四项为 `Frontend Build`、`Validate Template (PostgreSQL)`、`Validate Template (MySQL)` 和 `Playwright E2E (no-auth)`，仅管理员提前合并时可仍在排队或运行。缺项、重复、跳过或失败都停止合并，任务尚未生成时稍后重试。最后检查分支是否已包含最新 main。自定义 CI 的项目应在项目私有 justfile 中保留适配命令。

## PR 标题、说明与类型标签

PR 模板包含变更目的、主要改动、验证证据、风险与回滚。只在合并后应该关闭 Issue 时写 `Closes #编号`。面向 main 的 PR 在新建、重新打开、编辑或转为待审时运行 `PR metadata`。打开 Actions 的相应运行查看摘要和警告。只推送新提交不会重复检查未修改的正文。

- 标题沿用发布记录的 Conventional Commits 类型，建议英文、72 字符以内，例如 `fix(api): handle empty input`。格式或长度问题只提醒，不改变适用的合并检查。
- 正文写明改动和验证结果，未验证时说明限制。支持中文和英文的验证说明，也识别 KedaCode 常用的 Summary、Validation、Verification。检查只判断文本线索，不能证明测试已经通过。
- `feat`、`fix`、`refactor` 分别对应 `type/feature`、`type/bug`、`type/refactor`，其余已识别的类型对应 `type/task`。兼容带可选 `[Agent]` 前缀的 `[Bug]`、`[Feature]`、`[Refactor]`、`[Task]`。标题无法分类时，仅对同仓库的 `kc/<组织>/<仓库>/issue-<编号>` 分支读取对应 Issue。只有一个已知类型时才复制该类型，其余标签不复制。
- 只在 PR 没有类型标签时追加一个。标题改动后若与已有类型冲突，会提示人工核对。不会改写正文、关联 Issue、验证状态或自动合并授权。

工作流使用 GitHub 托管的 Linux Runner，消耗组织 Actions 额度。它在 `pull_request_target` 下只检出可信默认分支的脚本，使用 GitHub API 读取当前 PR，不运行 PR 分支代码。维护时不得改为检出 PR head，也不要将标题或正文插入命令。
