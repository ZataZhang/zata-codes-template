---
id: 'zata-codes-template-blocker-monitor-30m'
schedule: '30m'
repo_id: 'zata-codes-template'
managed_by: 'agent-daemon'
issue_type: 'bug'
agent: 'codex-nosandbox'
queue_ready: true
output: 'issue'
skip_when: 'needs_attention=0'
pre_command: 'target=ZataZhang/zata-codes-template; blocked=unknown; failed=unknown; state_read_error=none; for pair in blocked:agent/blocked failed:agent/failed; do state=${pair%%:*}; label=${pair#*:}; if count=$(gh issue list --repo "$target" --state open --label "$label" --limit 1000 --json number --jq length 2>&1); then case "$count" in ""|*[!0-9]*) state_read_error="invalid count for $state"; count=unknown;; esac; else state_read_error="$state: $count"; count=unknown; fi; if [ "$state" = blocked ]; then blocked=$count; else failed=$count; fi; done; case "$blocked:$failed" in *unknown*) needs_attention=unknown;; *) needs_attention=$((blocked + failed));; esac; printf ''blocked_count=%s\nfailed_count=%s\nneeds_attention=%s\n'' "$blocked" "$failed" "$needs_attention"; printf ''state_read_error=''; printf "%s" "$state_read_error" | tr "\r\n" "  " | cut -c 1-500'
labels:
  - 'direct-pr'
---

# 任务恢复巡检 — {{date}}

目标：`ZataZhang/zata-codes-template`（repo_id: `zata-codes-template`）。
触发时 `agent/blocked` 数量：{{blocked_count}}；
`agent/failed` 数量：{{failed_count}}；合计：{{needs_attention}}。
每类计数上限为 1000，达到上限时仍须分页读取全部目标。
查询诊断：{{state_read_error}}。

## 授权与处理范围

维护者通过显式注册本模板，授权诊断失败任务、修复范围明确且可验证的技术根因，
并在验证成功后恢复原任务。代码修改走仓库现有规范与 Draft PR 流程。
产品取舍、权限、密钥、受保护路径和外部审批需要人工决定，不能猜测或绕过。

1. 逐条 fresh read 当前 open 的 `agent/blocked` / `agent/failed` Issues；排除带
   `loop/zata-codes-template-blocker-monitor-30m` 的本巡检 Issue。按已安装 `kedacode-operator` Skill 的
   `references/duty.md` 取证和判断；若其确认目标已由人工接管，立即停止自动跟进，
   不恢复、不重开、不重复交接。其余目标仅按本配方原有授权处理。
2. 计数为 unknown 时，先复现并诊断 GitHub 访问故障，保留错误证据，不能据此重试任务。
3. 对失败任务分类：发布收尾使用 `kc recover --repo-id zata-codes-template --issue <N>`；
   执行失败须先修复根因并验证，再按恢复流程重新排队。禁止无依据地反复重试。
   恢复命令须在原任务对应 worktree 中执行，先核对 Issue 和分支，不能冒用本巡检的分支。
4. 技术阻塞修复并验证后，用 `kc blocked-continue --repo-id zata-codes-template --issue <N>`
   恢复原任务并读回状态。需要人工决定时，在原 Issue 留下证据和最小待决项，保留 blocked；
   本巡检 Issue 也进入 blocked，等待维护者处理，不重复造票。
5. 将处置摘要写进本巡检 Issue 正文：目标 Issue/PR、根因、修复、验证结果、最新状态及
   待决事项。先与上一轮摘要比较；相同输入且无新进展时复用原摘要，不新增重复交接。
   没有剩余工作时关闭本巡检 Issue；有修复 PR 时保留至交付。
   PR 使用 `Closes #<本巡检 Issue>`，未完成的目标仅用 `Addresses` / `Related to` 关联。

空队列由 pre_command 跳过，不创建 Issue、不调用 Agent。后台 `kc daemon` 停止时不调度；
上一轮巡检 Issue 未关闭时暂停后续轮次。停用使用 `kc loop cancel zata-codes-template-blocker-monitor-30m`。
