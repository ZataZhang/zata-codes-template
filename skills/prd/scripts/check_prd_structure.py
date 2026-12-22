"""Validate a newly written PRD without requiring acceptance or editing decisions."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import check_prd_acceptance_checklist as checks

try:
    import yaml
except ImportError:
    sys.exit("PyYAML required. Run: uv run --with pyyaml python " + " ".join(sys.argv))

CHOICE = re.compile(r"^[-*+] +\[[ xX]\] +\S", re.M)
BULLET = re.compile(r"^[-*+] +(.+)", re.M)
REVIEWERS = {"👀 人审 + 自动验证": "human", "🤖 自动验证": "verifier"}
OVERVIEW = (
    "现在|背景|当前异常|当前问题",
    "改动|新增能力|预期行为|调整目标",
    "范围|影响范围|兼容边界",
)
Issue = tuple[int, str]


def _visible(text: str) -> str:
    """Mask fenced snippets and comments while preserving original line numbers."""
    lines = text.splitlines()
    closing = None
    for index, line in enumerate(lines):
        if closing:
            if closing.fullmatch(line):
                closing = None
        elif match := re.match(r"^ {0,3}(`{3,}|~{3,})", line):
            fence = match[1]
            closing = re.compile(rf" {{0,3}}{fence[0]}{{{len(fence)},}}\s*")
        else:
            continue
        lines[index] = ""
    return re.sub(r"<!--.*?-->", lambda m: "\n" * m[0].count("\n"), "\n".join(lines), flags=re.S)


def _overview_issues(overview: str, requirements: str) -> list[str]:
    messages = []
    cursor = 0
    for labels in OVERVIEW:
        label = re.search(
            rf"^\*\*(?:{labels})[：:]?\*\*[ \t　:：]*[^\s:：]", overview[cursor:], re.M
        )
        if label is None:
            messages.append(f"Feature Overview needs a nonempty paragraph in order: {labels}")
        else:
            cursor += label.end()
    defined = {
        f"FR-{match['number']}"
        for line in requirements.splitlines()
        if (match := checks.FUNCTIONAL_REQUIREMENT_RE.match(line))
    }
    linked = set()
    for bullet in BULLET.findall(overview):
        refs = set(re.findall(r"\bFR-\d+\b", bullet))
        if not refs and not re.search(r"§\d+", bullet):
            messages.append(f"Missing FR or section link: {bullet[:45]}")
        linked.update(refs)
    for ref in sorted(defined - linked):
        messages.append(f"Feature Overview missing {ref}")
    for ref in sorted(linked - defined):
        messages.append(f"Feature Overview references undefined {ref}")
    return messages


def _review_issues(review: str, checklist: str) -> list[str]:
    messages = []
    decisions = [
        part
        for part in re.split(r"(?m)(?=^### )", review)
        if re.match(r"### (?:决策|Decision\b)", part) or "请确认" in part
    ]
    human = any(entry.in_human_group for entry in checks.parse_checklist(checklist).items)
    if not decisions and (
        human
        or not re.search(
            r"无需人工确认|无需人审|no (?:human|manual) (?:confirmation|review)", review, re.I
        )
    ):
        messages.append("§2 needs a decision or an explicit 无需人工确认 statement")
    for decision in decisions:
        if not (
            CHOICE.search(decision)
            and re.search(r"请确认[^\n]*[?？]", decision)
            and re.search(r"\*\*验收[：:]?\*\*[^\S\n]*\S", decision)
        ):
            messages.append(f"{decision.splitlines()[0]} needs 请确认 question, checkbox and 验收")
    if decisions and not human:
        messages.append("§9 needs Human-Confirmed checkboxes for §2 decisions")
    return messages


def _examples(interpretation: str) -> tuple[list[tuple[str, str, str]], list[str]]:
    rows = []
    messages = []
    lines = interpretation.splitlines()
    for index, line in enumerate(lines):
        if not checks.MARKDOWN_TABLE_SEPARATOR_RE.match(line):
            continue
        for row in lines[index + 1 :]:
            if not checks.MARKDOWN_TABLE_ROW_RE.match(row):
                break
            cells = [
                cell.strip().replace(r"\|", "|")
                for cell in re.split(r"(?<!\\)\|", row.strip()[1:-1])
            ]
            if len(cells) != 3 or cells[0] not in REVIEWERS or not all(cells):
                messages.append(f"§1 invalid verification marker or behavior row: {row[:60]}")
            else:
                rows.append((cells[1], cells[2], REVIEWERS[cells[0]]))
        break
    if not 3 <= len(rows) <= 7:
        messages.append("§1 needs 3–7 marked behavior examples")
    if not CHOICE.search(interpretation.partition(checks.INTERPRETATION_REQUIRED_BLOCKS[-1])[2]):
        messages.append("§1 Interpretation needs a confirmation checkbox")
    for marker in checks.INTERPRETATION_REQUIRED_BLOCKS:
        after = interpretation.partition(marker)[2].partition("\n")[2]
        if not BULLET.search(re.split(r"(?m)^\*\*|^[-*+] +\[", after)[0]):
            messages.append(f"§1 needs list entries under {marker}")
    return rows, messages


def _compare(rows: list[tuple[str, str, str]], plan: str) -> list[str]:
    if checks.NO_EXECUTABLE_BEHAVIOR_MARKER in plan and not re.search(r"(?m)^```ya?ml", plan):
        return []
    blocks = re.findall(r"(?ims)^[ \t]*```ya?ml[ \t]*\n(.*?)^[ \t]*```[ \t]*$", plan)
    if not blocks:
        return ["§7.6 missing YAML oracle list"]
    entries = []
    for block in blocks:
        try:
            parsed = yaml.safe_load(block)
        except yaml.YAMLError as exc:
            return [f"§7.6 invalid YAML: {exc}"]
        if not isinstance(parsed, list) or not all(isinstance(entry, dict) for entry in parsed):
            return ["§7.6 expected a YAML list of oracle mappings"]
        entries.extend(parsed)
    messages = []
    ids = [str(entry.get("id", "")) for entry in entries]
    if any(not re.fullmatch(r"rv-[1-9]\d*", key) for key in ids):
        messages.append("§7.6 expected rv-<number> identifiers")
    if len(set(ids)) != len(ids):
        messages.append("§7.6 duplicate oracle id")
    for index, row in enumerate(rows, 1):
        for entry in entries:
            if row == (entry.get("behavior"), entry.get("expected"), entry.get("reviewer")):
                entries.remove(entry)
                break
        else:
            messages.append(
                f"§1 row {index} has no exact §7.6 behavior / expected / reviewer match"
            )
    return messages


def validate(text: str) -> list[Issue]:
    """Check structure and cross-references, keeping all human selections untouched."""
    visible = _visible(text)
    lines = visible.splitlines()
    positions = {}
    issues: list[Issue] = []
    patterns = (
        ("Title", re.compile(r"^# PRD: +\S")),
        ("Overview", re.compile(r"^## Feature Overview\b")),
        ("A", checks.PART_A_HEADING_RE),
        *checks.REQUIRED_SECTION_PATTERNS[:4],
        ("B", checks.PART_B_HEADING_RE),
        *checks.REQUIRED_SECTION_PATTERNS[4:],
    )
    for name, pattern in patterns:
        hits = [i for i, line in enumerate(lines) if pattern.match(line)]
        if len(hits) != 1:
            issues.append((-1, f"Expected one {name} heading, found {len(hits)}"))
        else:
            positions[name] = hits[0]
    if issues:
        return issues
    starts = list(positions.values())
    if starts != sorted(starts):
        return [(-1, "PRD headings out of order")]
    ends = starts[1:] + [len(lines)]
    content = {
        name: "\n".join(lines[start : ends[index]])
        for index, (name, start) in enumerate(positions.items())
    }
    intro = content["Introduction & Goals"]
    checklist = content["Acceptance Checklist"]
    title = content["Title"]
    guide_start = positions["Implementation Guide"]
    guide_end = positions["Delivery Dependencies"]
    if not text.lstrip().startswith("# PRD: "):
        issues.append((1, "Start with # PRD:"))
    if not checks.find_acceptance_banner(title):
        issues.append((1, "Missing acceptance status banner"))
    if not checks.parse_checklist(checklist).items:
        issues.append((-1, "§9 needs acceptance checkboxes"))
    original = text.splitlines()
    for index, name in enumerate(positions):
        if name not in {"Title", "A", "B"} and not any(
            line.strip() for line in original[positions[name] + 1 : ends[index]]
        ):
            issues.append((positions[name] + 1, f"Empty section: {name}"))
    headings = re.findall(r"(?m)^### (.+)$", intro)
    required = [
        "Problem Statement",
        "Interpretation",
        "What The User Gets",
        "Measurable Objectives",
    ]
    if [key for heading in headings for key in required if heading.startswith(key)] != required:
        issues.append((-1, "§1 missing or unordered subsections: " + ", ".join(required)))
    interpretation = re.search(r"(?ms)^### Interpretation\b.*?(?=^### |\Z)", intro)
    examples, messages = _examples(interpretation[0] if interpretation else "")
    if any(row[2] == "human" for row in examples) and not any(
        entry.in_human_group for entry in checks.parse_checklist(checklist).items
    ):
        messages.append("§1 human examples need §9 Human-Confirmed items")
    messages += _overview_issues(content["Overview"], content["Functional Requirements"])
    messages += _review_issues(content["Human Review Map"], checklist)
    plan_start = next(
        (
            i
            for i, line in enumerate(lines)
            if guide_start < i < guide_end and checks.REALISTIC_VALIDATION_HEADING_RE.match(line)
        ),
        None,
    )
    if plan_start is None:
        messages.append("§7.6 Realistic Validation Plan missing in §7")
    else:
        end = next(
            (i for i in range(plan_start + 1, guide_end) if lines[i].startswith("### ")), guide_end
        )
        plan = "\n".join(text.splitlines()[plan_start:end])
        messages.extend(_compare(examples, plan))
        lines[plan_start:end] = plan.splitlines()
    issues.extend(checks.structure_issues("\n".join(lines)))
    return issues + [(-1, message) for message in messages]


def main() -> int:
    """Report all draft issues and return a nonzero status on failure."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prd", type=Path)
    path = parser.parse_args().prd
    try:
        issues = validate(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError) as exc:
        print(f"{path}: {exc}", file=sys.stderr)
        return 2
    for number, message in issues:
        print(f"{path}:{number if number>0 else '-'}: {message}", file=sys.stderr)
    if not issues:
        print(f"{path}: PRD structure OK (not acceptance)")
    return int(bool(issues))


if __name__ == "__main__":
    raise SystemExit(main())
