"""检查 PR 元数据，只补充缺失的类型标签，不改变交付状态。"""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

from scripts.build.build_whats_new_manifest import CONVENTIONAL_RE

_TYPE_LABELS = {"feat": "type/feature", "fix": "type/bug", "refactor": "type/refactor"}
_AGENT_TYPE = re.compile(r"^(?:\[Agent\]\s*)?\[(Bug|Feature|Refactor|Task)\]\s+\S", re.I)
_EVIDENCE = re.compile(
    r"验证|测试|检查结果|通过|\b(?:validation|verification|verified|tests?|testing|"
    r"checks|passed|pytest|measured)\b",
    re.I,
)
_REFERENCE = re.compile(r"(?:close[sd]?|fix(?:es|ed)?|resolve[sd]?)\s+#\d+\.?$", re.I)


def inspect_metadata(title: str, body: str, labels: set[str]) -> tuple[str | None, list[str]]:
    """从中英文 PR 文本提取建议，忽略模板注释和空章节。

    Args:
        title: PR 标题。
        body: 当前正文。
        labels: 已有标签名。

    Returns:
        可补充的类型标签和固定文案的提醒列表。
    """
    warnings = []
    match = CONVENTIONAL_RE.fullmatch(title)
    suggested = None
    if match and match["subject"].strip():
        suggested = _TYPE_LABELS.get(match["type"], "type/task")
    else:
        warnings.append("Use a Conventional Commit title, e.g. fix(api): handle empty input.")
        if legacy := _AGENT_TYPE.match(title):
            suggested = "type/" + legacy[1].lower()
    if len(title) > 72:
        warnings.append("Keep the PR title within 72 characters.")
    types = {name for name in labels if name.startswith("type/")}
    if types:
        if suggested and suggested not in types:
            warnings.append("Existing type label differs from the title. Please review it.")
        suggested = None

    visible = re.sub(r"<!--.*?(?:-->|$)", "", body, flags=re.S)
    section = ""
    summary = evidence = False
    for line in visible.splitlines():
        content = line.strip().lstrip("-* ").strip()
        if content.startswith("#"):
            section = content
            continue
        if not content or _REFERENCE.fullmatch(content) or content.startswith(("[ ]", "```")):
            continue
        if _EVIDENCE.search(section):
            evidence = True
        else:
            summary = True
            evidence |= bool(_EVIDENCE.search(content))
    if not summary:
        warnings.append("Describe what changed and why.")
    if not evidence:
        warnings.append("Include verification results or explain what could not be tested.")
    return suggested, warnings


def main() -> None:
    """读取受信任工作流的事件，仅对当前仓库内的 PR 追加类型标签。"""
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    number = int(event["number"])
    repository = os.environ["GITHUB_REPOSITORY"]
    endpoint = f"repos/{repository}"
    # 使用最新正文和标签，避免旧事件覆盖人工分流或 KedaCode 回填。
    current = json.loads(subprocess.check_output(["gh", "api", f"{endpoint}/pulls/{number}"]))
    if current["state"] != "open":
        return
    labels = {label["name"] for label in current["labels"]}
    suggested, warnings = inspect_metadata(current["title"], current["body"] or "", labels)
    # 只有同仓 KedaCode 分支可回退到来源 Issue，且仅允许复制一种已知类型。
    head = current["head"]
    source = re.fullmatch(rf"kc/{re.escape(repository)}/issue-([1-9][0-9]*)", head["ref"])
    if (
        not suggested
        and not any(name.startswith("type/") for name in labels)
        and source
        and (head["repo"] or {}).get("full_name") == repository
    ):
        try:
            issue = json.loads(
                subprocess.check_output(["gh", "api", f"{endpoint}/issues/{source[1]}"])
            )
        except subprocess.CalledProcessError:
            warnings.append("Could not read the source issue. No label added.")
        else:
            known = set(_TYPE_LABELS.values()) | {"type/task"}
            candidates = {label["name"] for label in issue["labels"]} & known
            if "pull_request" not in issue and len(candidates) == 1:
                suggested = candidates.pop()
    for warning in warnings:
        print(f"::warning::{warning}")
    if suggested:
        subprocess.run(
            [
                "gh",
                "api",
                "--silent",
                "-X",
                "POST",
                f"{endpoint}/issues/{number}/labels",
                "--input",
                "-",
            ],
            input=json.dumps({"labels": [suggested]}).encode("utf-8"),
            check=True,
        )
        print(f"Added {suggested} to PR #{number}.")
    with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as report:
        report.write(f"## PR #{number}\n\n")
        for note in warnings or ["Title and description checks passed."]:
            report.write(f"- {note}\n")
        if suggested:
            report.write(f"- Added `{suggested}`.\n")


if __name__ == "__main__":
    main()
