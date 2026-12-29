"""预览或补齐 GitHub 基础标签，保留仓库已有的颜色和说明。"""

import argparse
import json
import subprocess
import sys

LABELS = {
    "type/bug": "d73a4a",
    "type/feature": "a2eeef",
    "type/refactor": "5319e7",
    "type/task": "0075ca",
    "status/backlog": "ededed",
    "priority/P0": "b60205",
    "priority/P1": "fbca04",
    "priority/P2": "0e8a16",
}


def current_repository() -> str:
    """获取 GitHub CLI 当前选定的仓库全名。"""
    return subprocess.check_output(
        ["gh", "repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner"],
        encoding="utf-8",
        timeout=30,
    ).strip()


def sync_labels(repository: str, *, apply: bool) -> None:
    """按名称忽略大小写，预览或补齐仓库标签。

    Args:
        repository: 含所有者的仓库名。
        apply: 是否创建缺失的标签。
    """
    endpoint = f"repos/{repository}/labels"
    pages = json.loads(
        subprocess.check_output(
            ["gh", "api", "--paginate", "--slurp", f"{endpoint}?per_page=100"],
            encoding="utf-8",
            timeout=60,
        )
    )
    existing = {label["name"].casefold() for page in pages for label in page}
    missing = [name for name in LABELS if name.casefold() not in existing]
    print(f"{repository}: {len(missing)} missing labels", flush=True)
    for name in missing:
        if apply:
            subprocess.run(
                [
                    "gh",
                    "api",
                    "--silent",
                    "-X",
                    "POST",
                    endpoint,
                    "-f",
                    f"name={name}",
                    "-f",
                    f"color={LABELS[name]}",
                ],
                check=True,
                timeout=30,
            )
        print("Created" if apply else "Would create", name, flush=True)


def main() -> None:
    """锁定当前仓库并按名称忽略大小写，只创建缺失的标签。"""
    parser = argparse.ArgumentParser(prog="just github-labels", allow_abbrev=False)
    parser.add_argument("--apply", action="store_true", help="Create missing labels")
    options = parser.parse_args()
    sync_labels(current_repository(), apply=options.apply)


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as error:
        sys.exit(f"Label setup stopped. Check repository access and rerun: {error}")
