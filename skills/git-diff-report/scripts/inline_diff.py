"""为同一变更块中的相似增删行标注行内差异。"""

import html
import re
from difflib import SequenceMatcher
from itertools import groupby
from typing import Sequence

# 英文标识符按词比较，中文逐字比较，标点和空白保留在原位。
_TOKEN = re.compile(r"[a-zA-Z0-9_]+|[^\S\n]+|.", re.DOTALL)
_MAX_LINE_LENGTH = 2000
_MAX_PAIR_COMPARISONS = 64
_MIN_SIMILARITY = 0.6


def highlight_changed_lines(lines: Sequence[str]) -> dict[int, str]:
    """返回有行内变化的行索引及其已转义的 HTML。"""
    highlighted_rows: dict[int, str] = {}
    # 缺少换行符的元信息可能夹在对应的删行与增行之间。
    for changed, indexed_rows in groupby(
        enumerate(lines), key=lambda row: row[1].startswith(("-", "+", "\\"))
    ):
        if not changed:
            continue
        old_rows = []
        new_rows = []
        for row_index, line in indexed_rows:
            if (
                line.startswith(("-", "+"))
                and len(line) <= _MAX_LINE_LENGTH + 1
                and line[1:].strip()
            ):
                rows = old_rows if line.startswith("-") else new_rows
                rows.append((row_index, _TOKEN.findall(line[1:])))
        if not old_rows or not new_rows or len(old_rows) * len(new_rows) > _MAX_PAIR_COMPARISONS:
            continue

        next_new_index = 0
        for old_row_index, old_tokens in old_rows:
            best_score = _MIN_SIMILARITY
            best_match = None
            for new_index in range(next_new_index, len(new_rows)):
                new_row_index, new_tokens = new_rows[new_index]
                matcher = SequenceMatcher(None, old_tokens, new_tokens, autojunk=False)
                if matcher.quick_ratio() < best_score:
                    continue
                score = matcher.ratio()
                if score > best_score:
                    best_score = score
                    best_match = (new_index, new_row_index, new_tokens, matcher)
            if best_match is None:
                continue
            new_index, new_row_index, new_tokens, matcher = best_match
            next_new_index = new_index + 1
            if best_score == 1:
                continue
            opcodes = matcher.get_opcodes()
            highlighted_rows[old_row_index] = _highlight_tokens(
                old_tokens, [(tag, start, end) for tag, start, end, _, _ in opcodes]
            )
            highlighted_rows[new_row_index] = _highlight_tokens(
                new_tokens, [(tag, start, end) for tag, _, _, start, end in opcodes]
            )
    return highlighted_rows


def _highlight_tokens(tokens: Sequence[str], ranges: Sequence[tuple[str, int, int]]) -> str:
    """保留原文和空白，转义后再包裹有变化的片段。"""
    fragments = []
    for tag, start, end in ranges:
        if start == end:
            continue
        fragment = html.escape("".join(tokens[start:end]))
        if tag != "equal":
            fragment = f'<span class="inline-change">{fragment}</span>'
        fragments.append(fragment)
    return "".join(fragments)
