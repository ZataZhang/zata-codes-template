#!/usr/bin/env bash
# 在合并前重新读取目标分支，防止沿用旧基线上的成功检查。
set -euo pipefail
repo="$1"
number="$2"
head="$3"
base="$(gh pr view "$number" --repo "$repo" --json headRefOid,baseRefName,statusCheckRollup --jq '
    select(.headRefOid == "'"${head}"'") |
    select([.statusCheckRollup[] | select(.workflowName == "CI" and .name == "Alembic heads") |
        .conclusion] == ["SUCCESS"]) | .baseRefName')"
if [[ -z "$base" ]]; then
    echo "Expected a successful Alembic heads check on the current PR commit." >&2
    exit 1
fi
if [[ "$(gh api "repos/$repo/compare/$base...$head" --jq .behind_by)" != 0 ]]; then
    echo "Update the PR branch with the latest $base and rerun CI." >&2
    exit 1
fi
