"""按模板双数据库 CI 结果合并 PR。"""

import argparse
import json
import subprocess
import sys
import time

_REQUIRED = {
    "Frontend Build",
    "Validate Template (PostgreSQL)",
    "Validate Template (MySQL)",
    "Playwright E2E (no-auth)",
}
_ALWAYS = {"Alembic heads", "Nightly head_sha precheck"}
_FIELDS = "state,isDraft,baseRefName,headRefOid,mergeable,reviewDecision,statusCheckRollup"


def _gh(*arguments: str) -> str:
    return subprocess.check_output(["gh", *arguments], encoding="utf-8", timeout=60)


def _pending_checks(checks: list[dict]) -> list[str]:
    """只接受本项目 CI 的最新结果，无法识别的状态一律中止。"""
    required = _REQUIRED | _ALWAYS
    seen = set()
    pending = []
    for check in checks:
        name = check.get("name")
        if check.get("workflowName") != "CI" or name not in required:
            continue
        if name in seen:
            raise SystemExit(f"Ambiguous CI check: {name}")
        seen.add(name)
        status = check["status"]
        if status == "COMPLETED" and check["conclusion"] == "SUCCESS":
            continue
        if status in {"QUEUED", "IN_PROGRESS", "PENDING", "WAITING", "REQUESTED"}:
            pending.append(name)
        else:
            raise SystemExit(f"CI blocked: {name} ({check.get('conclusion') or status})")
    if missing := required - seen:
        raise SystemExit(f"Missing CI checks: {', '.join(sorted(missing))}")
    return pending


def main() -> None:
    """校验当前身份和 PR 快照，并将合并限定到首次检查的提交。"""
    parser = argparse.ArgumentParser(prog="just pr-merge", allow_abbrev=False)
    parser.add_argument("number", type=int)
    parser.add_argument("--no-wait", action="store_true", help="Allow pending CI (admins only)")
    parser.add_argument("--dry-run", action="store_true", help="Check once without merging")
    args = parser.parse_args()
    if args.number <= 0:
        parser.error("Expected a positive PR number")
    repo = json.loads(_gh("repo", "view", "--json", "nameWithOwner,viewerPermission"))
    if args.no_wait and repo["viewerPermission"] != "ADMIN":
        raise SystemExit("--no-wait requires repository admin permission.")
    target = (str(args.number), "--repo", repo["nameWithOwner"])
    initial_sha = None
    deadline = time.monotonic() + 3600
    while True:
        pr = json.loads(_gh("pr", "view", *target, "--json", _FIELDS))
        if pr["state"] != "OPEN" or pr["isDraft"] or pr["baseRefName"] != "main":
            raise SystemExit("Expected an open, non-draft PR targeting main.")
        if pr["mergeable"] != "MERGEABLE" or pr["reviewDecision"] not in {"", "APPROVED"}:
            raise SystemExit("Check merge conflicts, mergeability and reviews before retrying.")
        initial_sha = initial_sha or pr["headRefOid"]
        if not initial_sha or initial_sha != pr["headRefOid"]:
            raise SystemExit("PR head changed or missing. Review the latest commit and retry.")
        pending = _pending_checks(pr["statusCheckRollup"])
        if not pending:
            break
        print(f"Pending CI: {', '.join(pending)}", flush=True)
        if args.no_wait and not set(pending) & _ALWAYS:
            print("Admin override: proceeding with pending CI.")
            break
        if args.dry_run or time.monotonic() >= deadline:
            raise SystemExit("CI still pending. No merge performed.")
        time.sleep(30)
    comparison = f"repos/{repo['nameWithOwner']}/compare/main...{initial_sha}"
    if _gh("api", comparison, "--jq", ".behind_by").strip() != "0":
        raise SystemExit("Update the PR branch with the latest main and rerun CI.")
    if args.dry_run:
        print(f"Dry run: would squash #{args.number} at {initial_sha}.")
        return
    print(_gh("pr", "merge", *target, "--squash", "--match-head-commit", initial_sha))


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as error:
        sys.exit(f"Cannot verify or complete merge: {error}")
