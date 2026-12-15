"""Markdown 预览的兼容性回归，通过真实 HTTP 服务检查异常文档。"""

import sys
from pathlib import Path

_GUARD_FIXTURES_PATH = Path(__file__).parent / "guards" / "shared"
sys.path.insert(0, str(_GUARD_FIXTURES_PATH))
import test_view_server as view_fixtures  # noqa: E402

_repository_seed = view_fixtures._repository_seed
fixture_repository = view_fixtures.fixture_repository
running_view_server = view_fixtures.running_view_server


def test_frontmatter_and_malformed_table_remain_readable(
    running_view_server: view_fixtures.RunningViewServer,
) -> None:
    """复用同一真实服务覆盖元数据边界、错位表格与原行号写回，避免重复启动。"""
    metadata_scenarios = (
        ("description: Runner: workflow", "Failed to parse front matter"),
        ("date: 2026-99-99", "Failed to parse front matter"),
        ('description: "Runner: workflow"', '<details class="frontmatter">'),
        ("description: |\n  - [ ] metadata task", '<details class="frontmatter">'),
        ('title: "<script>alert(1)</script>"', "&lt;script&gt;"),
    )
    for metadata_source, expected_marker in metadata_scenarios:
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


def test_math_preserves_tex_and_ignores_code_and_prices(
    running_view_server: view_fixtures.RunningViewServer,
) -> None:
    """四种公式先于 Markdown 转义和强调解析，代码及普通价格保持原样。"""
    markdown_path = running_view_server.repository_root / "docs" / "guide.md"
    markdown_path.write_text(
        r"""\(f_\theta(x)_j\) 和 $x_i$，价格 $5 和 $10。

$$
h_C=f_\theta(x_C),\qquad y_j=g_\phi(x)_j
$$

\[a < b <script>\]

`$literal$`

```python
print(r"\(code\)")
```
""",
        encoding="utf-8",
    )
    status_code, preview_body = running_view_server.request("/api/markdown?path=docs/guide.md")
    assert status_code == 200
    preview_html = preview_body["html"]
    assert preview_html.count('class="math inline"') == 2
    assert preview_html.count('class="math block"') == 2
    assert r"f_\theta(x)_j" in preview_html
    assert r"h_C=f_\theta(x_C),\qquad y_j=g_\phi(x)_j" in preview_html
    assert "a &lt; b &lt;script&gt;" in preview_html
    assert "价格 $5 和 $10" in preview_html
    assert "<code>$literal$</code>" in preview_html
    assert r"\(code\)" in preview_html
