"""Markdown 预览的兼容性回归，通过真实 HTTP 服务检查异常文档。"""

import sys
from pathlib import Path

import pytest

_GUARD_FIXTURES_PATH = Path(__file__).parent / "guards" / "shared"
sys.path.insert(0, str(_GUARD_FIXTURES_PATH))
import test_view_server as view_fixtures  # noqa: E402

_repository_seed = view_fixtures._repository_seed
fixture_repository = view_fixtures.fixture_repository
running_view_server = view_fixtures.running_view_server


@pytest.mark.parametrize(
    ("metadata_source", "expected_marker"),
    [
        ("description: Runner: workflow", "Failed to parse front matter"),
        ("date: 2026-99-99", "Failed to parse front matter"),
        ('description: "Runner: workflow"', '<details class="frontmatter">'),
        ("description: |\n  - [ ] metadata task", '<details class="frontmatter">'),
        ('title: "<script>alert(1)</script>"', "&lt;script&gt;"),
    ],
)
def test_frontmatter_and_malformed_table_remain_readable(
    running_view_server: view_fixtures.RunningViewServer, metadata_source: str, expected_marker: str
) -> None:
    """元数据错误局部展示，错位表头局部成表，任务仍按原行号写回。"""
    source_text = (
        f"---\n{metadata_source}\n---\n\n# Operator\n\n"
        "| Route | Read first |\n| Workflow | workflow.md |\n|---|---|\n"
        "| Browser | browser.md |\n\n- [ ] real task\n\n"
        "```mermaid\ngraph LR\nA-->B\n```\n\n[Guide](other.md)\n"
    )
    markdown_path = running_view_server.repository_root / "docs" / "guide.md"
    markdown_path.write_text(source_text, encoding="utf-8")
    status_code, preview_body = running_view_server.request("/api/markdown?path=docs/guide.md")
    assert status_code == 200
    preview_html = preview_body["html"]
    assert expected_marker in preview_html
    assert "<h1>Operator</h1>" in preview_html
    assert "<th>Workflow</th>" in preview_html
    assert "<td>Browser</td>" in preview_html
    assert "| Route | Read first |" in preview_html
    assert '<pre class="mermaid">' in preview_html
    assert "path=docs%2Fother.md" in preview_html
    assert 'data-zview-task-index="0"' in preview_html
    assert "<script>alert(1)</script>" not in preview_html
    toggle_status, _ = running_view_server.request(
        "/api/file/toggle-task",
        method="POST",
        json_body={
            "path": "docs/guide.md",
            "revision": preview_body["revision"],
            "checkbox_index": 0,
            "checked": True,
        },
    )
    assert toggle_status == 200
    assert markdown_path.read_text(encoding="utf-8") == source_text.replace(
        "- [ ] real task", "- [x] real task"
    )
