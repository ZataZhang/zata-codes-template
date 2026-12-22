#!/usr/bin/env python3
"""Check deliverable PRD checklists and validation-evidence oracle integrity.

归档门禁（Machine Contract §8）：执行侧欠的活做完即可归档——``Human-Confirmed``
组内的空框是留给人的待答项，不拦归档；它们的去向由验收状态横幅承接，横幅必须与
§9 对得上，否则一条"已归档但仍欠人一个确认"的 PRD 会从所有待办视图里消失。
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path
from typing import Iterable, Iterator

# PRD 格式的解析实现收在兄弟模块 prd_contract.py（Machine Contract 的唯一实现），
# 本脚本只负责"交付物 PRD 是否合规"的裁决。两个文件必须同目录安装。
_SIBLING_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SIBLING_SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SIBLING_SCRIPT_DIR)

from prd_contract import (  # noqa: E402  (兄弟模块，运行时按脚本所在目录解析)
    ACCEPTANCE_CHECKLIST_HEADING_RE,
    ACCEPTANCE_STATUS_ACCEPTED,
    ACCEPTANCE_STATUS_AWAITING_HUMAN,
    ACCEPTANCE_STATUS_NOT_STARTED,
    ACCEPTANCE_STATUS_VALIDATION_BLOCKED,
    TOP_LEVEL_HEADING_RE,
    find_acceptance_banner,
    parse_checklist,
    parse_final_reconciliation,
)

ACTIVE_PRD_PATH_RE = re.compile(r"^tasks/([^/]+-prd-[^/]+|P[0-3]-[A-Z]+-\d{8}-\d{6}-[^/]+)\.md$")
ARCHIVED_PRD_PATH_RE = re.compile(
    r"^tasks/archive/([^/]+-prd-[^/]+|P[0-3]-[A-Z]+-\d{8}-\d{6}-[^/]+)\.md$"
)
REALISTIC_VALIDATION_HEADING_RE = re.compile(r"^###\s+(?:7\.6\s+)?Realistic Validation Plan\b")
THIRD_LEVEL_HEADING_RE = re.compile(r"^###\s+")
YAML_FENCE_START_RE = re.compile(r"^\s*```ya?ml\s*$", re.IGNORECASE)
YAML_FENCE_END_RE = re.compile(r"^\s*```\s*$")
ORACLE_ENTRY_RE = re.compile(r"^\s*-\s+id:\s*(?P<value>.*)$")
ORACLE_FIELD_RE = re.compile(r"^\s+(?P<key>[a-z_]+):\s*(?P<value>.*)$")
PART_A_HEADING_RE = re.compile(r"^#\s+Part A\b")
DELIVERY_DEPENDENCIES_HEADING_RE = re.compile(
    r"^#{2,4}\s+(?:\d+\.\s+)?Delivery Dependencies\s*$", re.IGNORECASE
)
DELIVERY_SCALAR_FIELD_RE = re.compile(
    r"^-\s*(?P<key>Gate type|Sequence)\s*:\s*(?P<value>.*)$", re.IGNORECASE
)
PART_B_HEADING_RE = re.compile(r"^#\s+Part B\b")
PART_A_EXECUTOR_METADATA_RE = re.compile(
    r"\brv-\d+\b|critical_value_source:|must_cross:|forbidden_bypasses:|"
    r"fresh_state_probe:|final_tree_evidence:"
)
FUNCTIONAL_REQUIREMENT_HEADING_RE = re.compile(r"^##\s+(?:10\.\s+)?Functional Requirements\b")
FUNCTIONAL_REQUIREMENT_RE = re.compile(r"^\s*[-*+]\s+(?:\*\*)?FR-(?P<number>\d+)(?:\*\*)?\s*[:：]")
NO_EXECUTABLE_BEHAVIOR_MARKER = (
    "No executable behavior changes; realistic validation is limited to "
    "documentation/build checks."
)
INTERPRETATION_HEADING_RE = re.compile(r"^###\s+Interpretation\b")
MARKDOWN_TABLE_ROW_RE = re.compile(r"^\s*\|.*\|\s*$")
MARKDOWN_TABLE_SEPARATOR_RE = re.compile(r"^\s*\|[\s:|-]+\|\s*$")
INTERPRETATION_REQUIRED_BLOCKS = ("我默默定了这些", "我理解为不做")
MINIMUM_BEHAVIOR_EXAMPLE_ROWS = 3
BASE_ORACLE_FIELDS = (
    "behavior",
    "reviewer",
    "real_entry",
    "expected",
    "mock_boundary",
    "tier",
    "test_layer",
    "required_for_acceptance",
)
# Every oracle declares its audience: human (user-perceivable outcome, needs a
# presentation artifact for the Section 9.1 Human Review Surface) or verifier
# (machine-checked, reaches the human only on failure).
VALID_ORACLE_REVIEWERS = ("human", "verifier")
HUMAN_REVIEWER_ORACLE_FIELDS = ("presentation",)
# Evidence-chain provenance is only worth its authoring and collection cost where
# failure has real blast radius. R0/R1 entries need a discriminating assertion,
# not a five-field provenance chain.
DEEP_CHAIN_ORACLE_FIELDS = (
    "critical_value_source",
    "must_cross",
    "forbidden_bypasses",
    "fresh_state_probe",
    "final_tree_evidence",
)
NEGATIVE_CONTROL_ORACLE_FIELDS = ("negative_control", "expected_fail")
VALID_ORACLE_TIERS = ("R0", "R1", "R2", "R3")
DEEP_CHAIN_TIERS = frozenset({"R2", "R3"})
NEGATIVE_CONTROL_TIERS = frozenset({"R3"})
# An oracle that omits its tier is treated as R3, so an unclassified entry keeps
# the full burden and the reduction has to be earned by declaring low risk.
DEFAULT_ORACLE_TIER = "R3"
# Two recorded outcomes replace a negative control and make expected_fail meaningless:
# "not feasible" (no legitimate route to red) and "not needed" (the assertion cannot be
# vacuous, e.g. the entry point simply does not exist before the change).
NEGATIVE_CONTROL_WAIVER_PREFIXES = ("not feasible", "not needed")
REQUIRED_RECONCILIATION_FIELDS = (
    "Interpretation",
    "Public behavior and contracts",
    "Related PRD status",
    "Requirements and risks",
)
VALIDATION_BLOCKED_RECONCILIATION_FIELDS = (
    "Validation blocker",
    "Validation follow-up",
)
REQUIRED_SECTION_PATTERNS = (
    ("Introduction & Goals", re.compile(r"^##\s+(?:1\.\s+)?Introduction & Goals\s*$")),
    ("Human Review Map", re.compile(r"^##\s+(?:2\.\s+)?Human Review Map\b")),
    (
        "Usage And Impact After Implementation",
        re.compile(r"^##\s+(?:3\.\s+)?Usage And Impact After Implementation\s*$"),
    ),
    ("Requirement Shape", re.compile(r"^##\s+(?:4\.\s+)?Requirement Shape\s*$")),
    (
        "Repository Context And Architecture Fit",
        re.compile(r"^##\s+(?:5\.\s+)?Repository Context And Architecture Fit\s*$"),
    ),
    ("Recommendation", re.compile(r"^##\s+(?:6\.\s+)?Recommendation\s*$")),
    (
        "Implementation Guide",
        re.compile(r"^##\s+(?:7\.\s+)?Implementation Guide\s*$"),
    ),
    (
        "Delivery Dependencies",
        re.compile(r"^##\s+(?:8\.\s+)?Delivery Dependencies\s*$"),
    ),
    ("Acceptance Checklist", ACCEPTANCE_CHECKLIST_HEADING_RE),
    (
        "Functional Requirements",
        re.compile(r"^##\s+(?:10\.\s+)?Functional Requirements\s*$"),
    ),
    ("Non-Goals", re.compile(r"^##\s+(?:11\.\s+)?Non-Goals\s*$")),
    (
        "Risks And Follow-Ups",
        re.compile(r"^##\s+(?:12\.\s+)?Risks And Follow-Ups\s*$"),
    ),
    ("Decision Log", re.compile(r"^##\s+(?:13\.\s+)?Decision Log\s*$")),
)


def _repo_root(start_path: Path | None = None) -> Path:
    """Return the repository root inferred from cwd or a provided path."""

    start_path = Path.cwd() if start_path is None else start_path
    git_process = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=start_path,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if git_process.returncode == 0:
        return Path(git_process.stdout.strip()).resolve()
    return start_path.resolve()


def _relative_path(path: Path, repo_root: Path) -> Path | None:
    """Return a repository-relative path when the file is inside the repo."""

    try:
        return path.resolve().relative_to(repo_root.resolve())
    except ValueError:
        return None


def _is_active_prd_path(path: Path, repo_root: Path) -> bool:
    """Return whether a path is an active root-level PRD markdown file."""

    relative_path = _relative_path(path, repo_root)
    if relative_path is None:
        return False

    if relative_path.parent != Path("tasks"):
        return False
    return bool(ACTIVE_PRD_PATH_RE.match(relative_path.as_posix()))


def _is_archived_prd_path(path: Path, repo_root: Path) -> bool:
    """Return whether a path is an archived PRD markdown file."""

    relative_path = _relative_path(path, repo_root)
    if relative_path is None:
        return False

    return bool(ARCHIVED_PRD_PATH_RE.match(relative_path.as_posix()))


def _staged_archive_prd_paths(repo_root: Path) -> set[Path]:
    """Return PRDs newly added, copied, or renamed into the archive in git index."""

    git_diff_process = subprocess.run(
        [
            "git",
            "diff",
            "--cached",
            "--name-status",
            "--diff-filter=ACR",
            "--",
            "tasks/archive",
        ],
        cwd=repo_root,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if git_diff_process.returncode != 0:
        return set()

    staged_archive_paths: set[Path] = set()
    for raw_status_line in git_diff_process.stdout.splitlines():
        status_parts = raw_status_line.split("\t")
        if not status_parts:
            continue

        staged_relative_path_text = status_parts[-1].strip()
        if not staged_relative_path_text:
            continue

        staged_relative_path = Path(staged_relative_path_text)
        if ARCHIVED_PRD_PATH_RE.match(staged_relative_path.as_posix()):
            staged_archive_paths.add(staged_relative_path)

    return staged_archive_paths


def _candidate_prd_paths(
    repo_root: Path,
    provided_paths: Iterable[Path],
    staged_archive_prd_paths: set[Path] | None = None,
) -> list[Path]:
    """Return deliverable PRD paths selected by the lifecycle filter."""

    staged_archive_prd_paths = (
        _staged_archive_prd_paths(repo_root)
        if staged_archive_prd_paths is None
        else staged_archive_prd_paths
    )
    provided_paths_list = list(provided_paths)
    if provided_paths_list:
        candidate_paths: list[Path] = []
        for path in provided_paths_list:
            absolute_path = path if path.is_absolute() else repo_root / path
            relative_path = _relative_path(absolute_path, repo_root)
            if relative_path is None:
                continue
            if _is_active_prd_path(absolute_path, repo_root):
                candidate_paths.append(absolute_path)
                continue
            if (
                _is_archived_prd_path(absolute_path, repo_root)
                and relative_path in staged_archive_prd_paths
            ):
                candidate_paths.append(absolute_path)
        return candidate_paths

    tasks_dir = repo_root / "tasks"
    if not tasks_dir.exists():
        return []

    discovered_paths: list[Path] = []
    for prd_path in sorted(tasks_dir.glob("*.md")):
        if _is_active_prd_path(prd_path, repo_root):
            discovered_paths.append(prd_path)
    for archived_prd_path in sorted(staged_archive_prd_paths):
        discovered_paths.append(repo_root / archived_prd_path)
    return discovered_paths


def _required_section_issues(file_content: str) -> list[tuple[int, str]]:
    """Return missing or out-of-order required PRD section issues."""

    lines = file_content.splitlines()
    section_positions: list[tuple[str, int]] = []
    issues: list[tuple[int, str]] = []

    for section_name, section_pattern in REQUIRED_SECTION_PATTERNS:
        matching_indexes = [
            line_index for line_index, line in enumerate(lines) if section_pattern.match(line)
        ]
        if not matching_indexes:
            issues.append((-1, f"Missing required PRD section: {section_name}"))
            continue
        section_positions.append((section_name, matching_indexes[0]))

    for index, current_section in enumerate(section_positions[1:]):
        previous_section = section_positions[index]
        previous_name, previous_index = previous_section
        current_name, current_index = current_section
        if current_index < previous_index:
            issues.append(
                (
                    current_index + 1,
                    f"Section {current_name!r} must appear after {previous_name!r}",
                )
            )

    return issues


def _part_a_metadata_issues(file_content: str) -> list[tuple[int, str]]:
    """Return executor-only metadata found inside the human review layer."""

    lines = file_content.splitlines()
    part_a_index = next(
        (line_index for line_index, line in enumerate(lines) if PART_A_HEADING_RE.match(line)),
        None,
    )
    part_b_index = next(
        (line_index for line_index, line in enumerate(lines) if PART_B_HEADING_RE.match(line)),
        None,
    )
    if part_a_index is None:
        return [(-1, "Missing Part A review-layer heading")]
    if part_b_index is None:
        return [(-1, "Missing Part B build-layer heading")]
    if part_b_index <= part_a_index:
        return [(part_b_index + 1, "Part B must appear after Part A")]

    issues: list[tuple[int, str]] = []
    for line_index in range(part_a_index + 1, part_b_index):
        metadata_match = PART_A_EXECUTOR_METADATA_RE.search(lines[line_index])
        if metadata_match:
            issues.append(
                (
                    line_index + 1,
                    f"Part A contains executor-only metadata: {metadata_match.group(0)!r}",
                )
            )
    return issues


def _functional_requirement_issues(file_content: str) -> list[tuple[int, str]]:
    """Return missing, duplicate, skipped, or out-of-order FR identifiers."""

    lines = file_content.splitlines()
    heading_index = next(
        (
            line_index
            for line_index, line in enumerate(lines)
            if FUNCTIONAL_REQUIREMENT_HEADING_RE.match(line)
        ),
        None,
    )
    if heading_index is None:
        return [(-1, "Missing Functional Requirements section")]

    end_index = next(
        (
            line_index
            for line_index in range(heading_index + 1, len(lines))
            if TOP_LEVEL_HEADING_RE.match(lines[line_index])
        ),
        len(lines),
    )
    requirement_entries = [
        (line_index + 1, int(requirement_match.group("number")))
        for line_index in range(heading_index + 1, end_index)
        if (requirement_match := FUNCTIONAL_REQUIREMENT_RE.match(lines[line_index]))
    ]
    if not requirement_entries:
        return [(heading_index + 1, "Functional Requirements must contain FR-1, FR-2, … items")]

    actual_numbers = [requirement_number for _, requirement_number in requirement_entries]
    expected_numbers = list(range(1, len(actual_numbers) + 1))
    if actual_numbers == expected_numbers:
        return []
    return [
        (
            requirement_entries[0][0],
            "Functional Requirement IDs must be unique, sequential, and ordered from FR-1; "
            f"found {actual_numbers}",
        )
    ]


def _archive_reconciliation_issues(
    file_content: str, *, validation_blocked: bool = False
) -> list[tuple[int, str]]:
    """Return missing or incomplete final narrative reconciliation issues."""

    final_reconciliation = parse_final_reconciliation(file_content)
    if final_reconciliation.heading_line == 0:
        return [(-1, "Missing Final Reconciliation section required for archive readiness")]

    required_fields = REQUIRED_RECONCILIATION_FIELDS
    if validation_blocked:
        required_fields += VALIDATION_BLOCKED_RECONCILIATION_FIELDS

    issues: list[tuple[int, str]] = []
    for field_name in required_fields:
        field_entry = final_reconciliation.fields.get(field_name)
        if field_entry is None:
            issues.append(
                (
                    final_reconciliation.heading_line,
                    f"Final Reconciliation missing field: {field_name}",
                )
            )
            continue
        line_number, field_value = field_entry.line, field_entry.value
        normalized_value = field_value.lower().replace(" ", "")
        if (
            not field_value
            or ("[" in field_value and "]" in field_value)
            or normalized_value in {"confirmed/corrected", "confirmed/corrected—summary"}
        ):
            issues.append((line_number, f"Final Reconciliation field {field_name!r} is incomplete"))
    return issues


def _unchecked_items_in_acceptance_section(file_content: str) -> list[tuple[int, str]]:
    """Return executor-owned unchecked items unless validation is explicitly blocked."""

    checklist = parse_checklist(file_content)
    if not checklist.section_found:
        return [(-1, "Missing Acceptance Checklist section")]
    banner = find_acceptance_banner(file_content)
    if banner is not None and banner.status == ACCEPTANCE_STATUS_VALIDATION_BLOCKED:
        return []
    return [(item.line, item.text) for item in checklist.execution_unchecked_items]


def _acceptance_banner_issues(file_content: str) -> list[tuple[int, str]]:
    """Return issues where the Acceptance Status Banner disagrees with §9 at archive."""

    checklist = parse_checklist(file_content)
    if not checklist.section_found:
        return []

    banner = find_acceptance_banner(file_content)
    if banner is None:
        return [
            (
                1,
                "Missing Acceptance Status Banner under the title: use ⏸️ 验证阻塞 when "
                "executor-owned validation remains open, 🧍 待人工验收 when only "
                "Human-Confirmed items remain open, or ✅ 已验收 when none remain open.",
            )
        ]
    if not banner.status:
        return [
            (
                banner.line,
                "Acceptance Status Banner state is not recognised: use exactly one of "
                "⬜ 未开工 / ⏸️ 验证阻塞 / 🧍 待人工验收 / ✅ 已验收.",
            )
        ]
    if banner.status == ACCEPTANCE_STATUS_NOT_STARTED:
        return [
            (
                banner.line,
                "Acceptance Status Banner still says ⬜ 未开工 but the PRD is being archived.",
            )
        ]

    open_execution_count = len(checklist.execution_unchecked_items)
    open_human_count = len(checklist.human_unchecked_items)
    if banner.status == ACCEPTANCE_STATUS_VALIDATION_BLOCKED:
        if open_execution_count:
            return []
        expected_status = (
            ACCEPTANCE_STATUS_AWAITING_HUMAN if open_human_count else ACCEPTANCE_STATUS_ACCEPTED
        )
        return [
            (
                banner.line,
                "Acceptance Status Banner says ⏸️ 验证阻塞 but §9 has no open executor-owned "
                f"item: use {expected_status} instead.",
            )
        ]
    if open_execution_count:
        # 非阻塞状态的执行侧空框已由 _unchecked_items_in_acceptance_section 报告。
        return []
    if banner.status == ACCEPTANCE_STATUS_AWAITING_HUMAN and open_human_count == 0:
        return [
            (
                banner.line,
                "Acceptance Status Banner says 🧍 待人工验收 but §9 has no open Human-Confirmed "
                "item: flip it to ✅ 已验收.",
            )
        ]
    if banner.status == ACCEPTANCE_STATUS_ACCEPTED and open_human_count:
        return [
            (
                banner.line,
                f"Acceptance Status Banner says ✅ 已验收 but {open_human_count} Human-Confirmed "
                "item(s) in §9 are still unchecked: set 🧍 待人工验收 (only the human may tick "
                "them).",
            )
        ]
    return []


def _interpretation_echo_issues(file_content: str) -> list[tuple[int, str]]:
    """Return a correctable-interpretation issue list for the Section 1 echo.

    The interpretation echo is the only gate that can catch a wrong reading of
    the request: the oracles and the implementation are both derived from that
    reading, so when it is wrong they agree with each other and every downstream
    check passes on the wrong behavior. Prose is not correctable by a skimming
    reviewer, so the echo must carry a concrete behavior-example table plus the
    silently-resolved decisions and the scope read as excluded.
    """

    lines = file_content.splitlines()
    heading_index = next(
        (
            line_index
            for line_index, line in enumerate(lines)
            if INTERPRETATION_HEADING_RE.match(line)
        ),
        None,
    )
    if heading_index is None:
        return [(-1, "Missing Section 1 'Interpretation (解读回显)' subsection")]

    end_index = next(
        (
            line_index
            for line_index in range(heading_index + 1, len(lines))
            if THIRD_LEVEL_HEADING_RE.match(lines[line_index])
            or TOP_LEVEL_HEADING_RE.match(lines[line_index])
        ),
        len(lines),
    )
    section_lines = lines[heading_index + 1 : end_index]

    example_row_count = 0
    for offset, line in enumerate(section_lines):
        if not MARKDOWN_TABLE_SEPARATOR_RE.match(line):
            continue
        row_count = 0
        for row_line in section_lines[offset + 1 :]:
            if not MARKDOWN_TABLE_ROW_RE.match(row_line):
                break
            row_count += 1
        example_row_count = max(example_row_count, row_count)

    issues: list[tuple[int, str]] = []
    if example_row_count < MINIMUM_BEHAVIOR_EXAMPLE_ROWS:
        issues.append(
            (
                heading_index + 1,
                "Interpretation echo needs a behavior-example table with at least "
                f"{MINIMUM_BEHAVIOR_EXAMPLE_ROWS} rows; found {example_row_count}",
            )
        )

    section_text = "\n".join(section_lines)
    issues.extend(
        (heading_index + 1, f"Interpretation echo missing block: {block_marker}")
        for block_marker in INTERPRETATION_REQUIRED_BLOCKS
        if block_marker not in section_text
    )
    return issues


def _meaningful_yaml_value(raw_value: str) -> str:
    """Return a scalar YAML value with simple comments and quotes removed."""

    value_without_comment = raw_value.partition("#")[0].strip()
    return value_without_comment.strip("\"'").strip()


def _oracle_block_top_level_shape_issues(
    fence_lines: list[str], fence_start_line: int
) -> list[tuple[int, str]]:
    """Return issues when the RV fence is not a top-level ``- id:`` sequence.

    The oracle block is consumed by a deterministic extractor that parses the
    fence and requires a **top-level sequence** of entries. A wrapping key
    (``realistic_validation:``) turns the block into a mapping, and downstream
    tooling then drops the whole PRD instead of reporting a field-level
    problem — so the wrapper must be rejected here, where it can be fixed.
    Global notes therefore belong *beneath* the fence, outside the block.

    Args:
        fence_lines: Raw lines inside the first ``yaml`` fence of Section 7.6.
        fence_start_line: 1-based line number of that fence, for reporting.

    Returns:
        A single-item list describing the violation, or an empty list when the
        block start satiesfied the top-level-sequence shape.
    """

    first_content_line = ""
    for fence_line in fence_lines:
        stripped_line = fence_line.strip()
        if stripped_line and not stripped_line.startswith("#"):
            first_content_line = stripped_line
            break
    if first_content_line.startswith("- "):
        return []
    return [
        (
            fence_start_line,
            "Realistic Validation Plan oracle block must be a top-level sequence "
            f"starting with `- id:` (got {first_content_line!r}); drop the wrapping "
            "key and move any global note such as a `failure_triage:` reminder "
            "*beneath* the block, outside the fence",
        )
    ]


def _oracle_schema_issues(file_content: str) -> list[tuple[int, str]]:
    """Return missing or incomplete validation-oracle schema issues."""

    lines = file_content.splitlines()
    validation_heading_indexes = [
        line_index
        for line_index, line in enumerate(lines)
        if REALISTIC_VALIDATION_HEADING_RE.match(line)
    ]
    if not validation_heading_indexes:
        return [(-1, "Missing Realistic Validation Plan section")]

    start_index = validation_heading_indexes[0] + 1
    end_index = next(
        (
            line_index
            for line_index in range(start_index, len(lines))
            if THIRD_LEVEL_HEADING_RE.match(lines[line_index])
        ),
        len(lines),
    )
    section_lines = lines[start_index:end_index]
    if any(NO_EXECUTABLE_BEHAVIOR_MARKER in line for line in section_lines):
        return []

    oracle_entries: list[tuple[str, int, dict[str, str]]] = []
    current_oracle_id = ""
    current_oracle_line_number = -1
    current_oracle_fields: dict[str, str] = {}
    in_yaml_block = False
    first_fence_lines: list[str] = []
    first_fence_start_line = -1
    collecting_first_fence = False

    for section_offset, line in enumerate(section_lines):
        absolute_line_number = start_index + section_offset + 1
        if not in_yaml_block and YAML_FENCE_START_RE.match(line):
            in_yaml_block = True
            if first_fence_start_line < 0:
                first_fence_start_line = absolute_line_number
                collecting_first_fence = True
            continue
        if in_yaml_block and YAML_FENCE_END_RE.match(line):
            collecting_first_fence = False
            if current_oracle_id:
                oracle_entries.append(
                    (current_oracle_id, current_oracle_line_number, current_oracle_fields)
                )
            current_oracle_id = ""
            current_oracle_fields = {}
            in_yaml_block = False
            continue
        if not in_yaml_block:
            continue
        if collecting_first_fence:
            first_fence_lines.append(line)

        entry_match = ORACLE_ENTRY_RE.match(line)
        if entry_match:
            if current_oracle_id:
                oracle_entries.append(
                    (current_oracle_id, current_oracle_line_number, current_oracle_fields)
                )
            current_oracle_id = _meaningful_yaml_value(entry_match.group("value"))
            current_oracle_line_number = absolute_line_number
            current_oracle_fields = {}
            continue

        field_match = ORACLE_FIELD_RE.match(line)
        if field_match and current_oracle_id:
            current_oracle_fields[field_match.group("key")] = _meaningful_yaml_value(
                field_match.group("value")
            )

    if current_oracle_id:
        oracle_entries.append(
            (current_oracle_id, current_oracle_line_number, current_oracle_fields)
        )

    # Shape before content: a wrapped block still exposes every field to the
    # line scanners below, so it would otherwise sail through as valid.
    shape_issues = _oracle_block_top_level_shape_issues(first_fence_lines, first_fence_start_line)
    if shape_issues:
        return shape_issues

    if not oracle_entries:
        return [
            (
                start_index,
                "Realistic Validation Plan must contain a structured YAML oracle block",
            )
        ]

    schema_issues: list[tuple[int, str]] = []
    for oracle_id, oracle_line_number, oracle_fields in oracle_entries:
        declared_tier = oracle_fields.get("tier", "").upper()
        if declared_tier and declared_tier not in VALID_ORACLE_TIERS:
            schema_issues.append(
                (
                    oracle_line_number,
                    f"Oracle {oracle_id!r} has invalid tier {declared_tier!r}; "
                    f"expected one of {', '.join(VALID_ORACLE_TIERS)}",
                )
            )
            continue

        declared_reviewer = oracle_fields.get("reviewer", "").lower()
        if declared_reviewer and declared_reviewer not in VALID_ORACLE_REVIEWERS:
            schema_issues.append(
                (
                    oracle_line_number,
                    f"Oracle {oracle_id!r} has invalid reviewer {declared_reviewer!r}; "
                    f"expected one of {', '.join(VALID_ORACLE_REVIEWERS)}",
                )
            )
            continue

        effective_tier = declared_tier or DEFAULT_ORACLE_TIER
        required_fields = list(BASE_ORACLE_FIELDS)
        if declared_reviewer == "human":
            required_fields += HUMAN_REVIEWER_ORACLE_FIELDS
        if effective_tier in DEEP_CHAIN_TIERS:
            required_fields += DEEP_CHAIN_ORACLE_FIELDS
        if effective_tier in NEGATIVE_CONTROL_TIERS:
            required_fields += NEGATIVE_CONTROL_ORACLE_FIELDS

        # A documented "not feasible" / "not needed" negative control is an accepted
        # outcome and makes expected_fail meaningless; requiring it would push authors
        # toward inventing a failure mode instead of recording the real situation.
        negative_control_value = oracle_fields.get("negative_control", "").lower()
        if negative_control_value.startswith(NEGATIVE_CONTROL_WAIVER_PREFIXES):
            required_fields = [name for name in required_fields if name != "expected_fail"]

        missing_fields = [
            field_name
            for field_name in dict.fromkeys(required_fields)
            if not oracle_fields.get(field_name)
        ]
        if missing_fields:
            tier_note = "" if declared_tier else f" (untiered, treated as {DEFAULT_ORACLE_TIER})"
            schema_issues.append(
                (
                    oracle_line_number,
                    f"Oracle {oracle_id!r}{tier_note} missing non-empty field(s): "
                    + ", ".join(missing_fields),
                )
            )

    return schema_issues


DELIVERY_GATE_BANNER_RE = re.compile(r"^>\s*.*?(?:交付前置|Delivery Gate)", re.IGNORECASE)
DELIVERY_NO_DEPENDENCY_TOKENS = ("无", "none", "no upstream")

#: Closed vocabularies for the Section 8 scalar fields. These are declared by
#: this skill (see "Required PRD Structure → 8. Delivery Dependencies"), so the
#: checker owns them: a repository-side parser that meets an unknown value is
#: free to drop the whole PRD, which makes a typo silently delete work rather
#: than fail loudly.
DELIVERY_SCALAR_VOCABULARIES: dict[str, frozenset[str]] = {
    "gate type": frozenset({"none", "soft", "hard"}),
    "sequence": frozenset({"via-main", "stack"}),
}


def _delivery_section_lines(file_content: str) -> Iterator[tuple[int, str]]:
    """Yield ``(line_number, stripped_line)`` for lines inside Section 8.

    The canonical shape nests a ``### Delivery Dependencies`` subheading under
    ``## 8. Delivery Dependencies`` (see SKILL.md's "Use this shape"), so the
    section ends at the next heading of the same or higher level rather than at
    the first ``#`` line.
    """

    lines = file_content.splitlines()
    section_start = next(
        (index for index, line in enumerate(lines) if DELIVERY_DEPENDENCIES_HEADING_RE.match(line)),
        None,
    )
    if section_start is None:
        return

    section_heading_level = _heading_level(lines[section_start])
    for index in range(section_start + 1, len(lines)):
        line = lines[index]
        if line.startswith("#"):
            if _heading_level(line) <= section_heading_level:
                return
            continue
        stripped = line.strip()
        if stripped:
            yield index + 1, stripped


def _delivery_field_value_issues(file_content: str) -> list[tuple[int, str]]:
    """Return issues where a Section 8 scalar field uses an unknown value.

    Only closed vocabularies are checked; ``Notes`` is free prose and
    ``Depends on tasks/issues`` holds references, so neither is constrained.
    """

    issues: list[tuple[int, str]] = []
    for line_number, stripped in _delivery_section_lines(file_content):
        field_match = DELIVERY_SCALAR_FIELD_RE.match(stripped)
        if field_match is None:
            continue
        written_name = field_match.group("key").strip()
        vocabulary = DELIVERY_SCALAR_VOCABULARIES.get(written_name.lower())
        if vocabulary is None:
            continue
        value = field_match.group("value").strip()
        # An empty value means the field was declared but left blank; the
        # contract says omitted fields fall back to a documented default, so
        # there is nothing to validate.
        if not value or value.lower() in vocabulary:
            continue
        issues.append(
            (
                line_number,
                f"Invalid '{written_name}' value in Section 8: {value!r}. "
                f"Expected one of: {', '.join(sorted(vocabulary))}. "
                "See '8. Delivery Dependencies' in the PRD skill.",
            )
        )
    return issues


def _delivery_gate_banner_issues(file_content: str) -> list[tuple[int, str]]:
    """Return issues where the top banner is missing or contradicts Section 8.

    The banner is a projection of the Delivery Dependencies block, so the only
    thing worth checking is that it exists, sits above Part A, and agrees with
    the block on the one bit that matters: blocked or not, and by what.
    """

    lines = file_content.splitlines()
    part_a_index = next(
        (index for index, line in enumerate(lines) if PART_A_HEADING_RE.match(line)),
        None,
    )
    if part_a_index is None:
        # Missing Part A is already reported by the Part A metadata check.
        return []

    banner_indexes = [
        index for index in range(part_a_index) if DELIVERY_GATE_BANNER_RE.match(lines[index])
    ]
    if not banner_indexes:
        return [
            (
                1,
                "Missing Delivery Gate Banner under the title: every PRD must state "
                "上游依赖 up front, including when there is none. See 'Delivery Gate "
                "Banner' in the PRD skill.",
            )
        ]

    banner_index = banner_indexes[0]
    # The banner may wrap across consecutive blockquote lines.
    banner_end = banner_index
    while banner_end + 1 < part_a_index and lines[banner_end + 1].lstrip().startswith(">"):
        banner_end += 1
    banner_text = " ".join(lines[banner_index : banner_end + 1])

    declared_refs = _declared_delivery_dependency_refs(file_content)
    if not declared_refs:
        if not any(
            token in banner_text.lower() or token in banner_text
            for token in DELIVERY_NO_DEPENDENCY_TOKENS
        ):
            return [
                (
                    banner_index + 1,
                    "Delivery Gate Banner must say there is no dependency (e.g. 无 / none) "
                    "because Section 8 declares none.",
                )
            ]
        return []

    missing_refs = [ref for ref in declared_refs if ref not in banner_text]
    if missing_refs:
        return [
            (
                banner_index + 1,
                "Delivery Gate Banner does not name every upstream declared in Section 8: "
                f"missing {', '.join(sorted(missing_refs))}. Section 8 is the source of "
                "truth; update the banner to match it.",
            )
        ]
    return []


def _heading_level(line: str) -> int:
    """Return the ATX heading level (count of leading ``#``); 0 if not a heading."""

    return len(line) - len(line.lstrip("#"))


def _declared_delivery_dependency_refs(file_content: str) -> set[str]:
    """Return upstream refs declared under Section 8 'Depends on tasks/issues'.

    Only the reference tokens are extracted; the ``Gate type`` / ``Sequence``
    vocabularies are checked separately by
    :func:`_delivery_field_value_issues`. ``none`` placeholders yield an empty
    set.
    """

    lines = file_content.splitlines()
    section_start = next(
        (index for index, line in enumerate(lines) if DELIVERY_DEPENDENCIES_HEADING_RE.match(line)),
        None,
    )
    if section_start is None:
        return set()

    # 规范形状在 ``## 8. Delivery Dependencies`` 之下还会再套一层
    # ``### Delivery Dependencies`` 子标题（见 SKILL.md 的 "Use this shape"）。以匹配到的
    # 那级标题为基准判定节边界：只在遇到同级或更高级标题时停止，否则那层子标题会被当成
    # 下一节而提前 break，依赖字段全部读不到、被误判成「无依赖」，横幅校验随之要求填「无」。
    section_heading_level = _heading_level(lines[section_start])

    refs: set[str] = set()
    inside_depends_field = False
    for line in lines[section_start + 1 :]:
        if line.startswith("#"):
            if _heading_level(line) <= section_heading_level:
                break
            continue
        stripped = line.strip()
        if re.match(r"^-\s*Depends on tasks/issues\s*:", stripped, re.IGNORECASE):
            inside_depends_field = True
            inline_value = stripped.split(":", 1)[1].strip()
            if inline_value:
                refs.update(_delivery_ref_tokens(inline_value))
            continue
        if re.match(r"^-\s*\w", stripped) and not stripped.startswith("- "):
            inside_depends_field = False
        elif re.match(r"^-\s*(Gate type|Sequence|Notes)\s*:", stripped, re.IGNORECASE):
            inside_depends_field = False
        elif inside_depends_field and stripped.startswith("-"):
            refs.update(_delivery_ref_tokens(stripped.lstrip("- ").strip()))
    return refs


def _delivery_ref_tokens(raw_value: str) -> set[str]:
    """Return meaningful upstream reference tokens from one declaration value."""

    value = raw_value.strip().strip("`").strip()
    # Authors commonly write ``none`` followed by a parenthetical rationale
    # (`none（本 PRD 是善后，无未完成上游）`). The leading token is what declares
    # the dependency; the rest is prose. Splitting on `-` is deliberately
    # avoided — PRD slugs like `P1-FEAT-...` contain it.
    leading_token = re.split(r"[（(,，;；\s]", value, maxsplit=1)[0].strip().strip("`")
    if not leading_token or leading_token.lower() in ("none", "n/a", "无"):
        return set()
    # Use the filename stem so the banner may cite a path or a bare slug.
    return {Path(value).name}


def structure_issues(file_content: str) -> list[tuple[int, str]]:
    """Check shared PRD requirements without enforcing archive readiness."""
    return (
        _required_section_issues(file_content)
        + _part_a_metadata_issues(file_content)
        + _interpretation_echo_issues(file_content)
        + _functional_requirement_issues(file_content)
        + _oracle_schema_issues(file_content)
        + _delivery_field_value_issues(file_content)
        + _delivery_gate_banner_issues(file_content)
    )


def _validate_file(
    path: Path, *, require_archive_reconciliation: bool = False
) -> list[tuple[int, str]]:
    """Read a PRD file and return checklist or oracle-integrity issues."""

    file_content = path.read_text(encoding="utf-8")
    issues = structure_issues(file_content) + _unchecked_items_in_acceptance_section(file_content)
    if require_archive_reconciliation:
        acceptance_banner = find_acceptance_banner(file_content)
        validation_blocked = (
            acceptance_banner is not None
            and acceptance_banner.status == ACCEPTANCE_STATUS_VALIDATION_BLOCKED
        )
        issues += _archive_reconciliation_issues(
            file_content, validation_blocked=validation_blocked
        )
        issues += _acceptance_banner_issues(file_content)
    return issues


def _build_parser() -> argparse.ArgumentParser:
    """Create the CLI parser."""

    parser = argparse.ArgumentParser(
        description=(
            "Check deliverable PRD structure, Acceptance Checklist completion, "
            "validation-evidence oracles, and archive reconciliation."
        )
    )
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=None,
        help="Repository root to validate. Defaults to git root from cwd.",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Discover active task PRDs instead of relying only on provided paths.",
    )
    parser.add_argument(
        "--check-provided",
        action="store_true",
        help=(
            "Validate explicitly provided paths even if they are pending PRDs "
            "or otherwise outside the default deliverable lifecycle filter."
        ),
    )
    parser.add_argument(
        "--archive-ready",
        action="store_true",
        help=(
            "Require Final Reconciliation and a consistent Acceptance Status Banner "
            "for explicitly provided PRDs that are being prepared for archive. "
            "Human-Confirmed items may stay open. Requires --check-provided."
        ),
    )
    parser.add_argument("paths", nargs="*", type=Path, help="PRD files to validate.")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the acceptance checklist validation."""

    parser = _build_parser()
    args = parser.parse_args(argv)

    repo_root = _repo_root(args.repo_root)
    if args.archive_ready and not args.check_provided:
        parser.error("--archive-ready requires --check-provided")
    if args.check_provided:
        if not args.paths:
            parser.error("--check-provided requires at least one PRD path")
        candidate_paths = [path if path.is_absolute() else repo_root / path for path in args.paths]
        missing_paths = [path for path in candidate_paths if not path.exists()]
        if missing_paths:
            print("Missing PRD path(s):")
            for missing_path in missing_paths:
                print(f"   - {missing_path}")
            return 1
    else:
        provided_paths = [] if args.all else args.paths
        candidate_paths = _candidate_prd_paths(repo_root, provided_paths)

    if not candidate_paths:
        return 0

    has_errors = False
    print("Checking PRD acceptance checklists and validation oracles...\n")

    for prd_path in candidate_paths:
        relative_path = prd_path.resolve().relative_to(repo_root.resolve())
        issues = _validate_file(
            prd_path,
            require_archive_reconciliation=(
                args.archive_ready or _is_archived_prd_path(prd_path, repo_root)
            ),
        )
        if not issues:
            print(f"PASS {relative_path.as_posix()}")
            continue

        has_errors = True
        print(f"FAIL {relative_path.as_posix()}")
        for line_number, issue_text in issues:
            if line_number < 0:
                print(f"   - {issue_text}")
            else:
                print(f"   - L{line_number}: {issue_text}")
        print()

    if has_errors:
        print("One or more deliverable PRDs have structural or delivery-readiness issues.")
        return 1

    print("\nAll deliverable PRD acceptance checklists and validation oracles are complete.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
