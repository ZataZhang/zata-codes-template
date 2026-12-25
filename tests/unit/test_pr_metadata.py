"""验证元数据检查与现有 KedaCode、人工模板及标签的兼容性。"""

import json
from pathlib import Path
from unittest.mock import patch

import pytest

SUMMARY = "Closes #42\n## Summary\nRestore the request.\n## Validation\nPassed."


@pytest.mark.parametrize(
    ("title", "label"),
    [
        ("fix(a): fix parsing", "type/bug"),
        ("feat!: change defaults", "type/feature"),
        ("refactor: move module", "type/refactor"),
        ("ci: update job", "type/task"),
    ],
)
def test_title_and_evidence(title: str, label: str) -> None:
    """复用发布记录的标题类型，支持中英文证据。"""
    from scripts.shared.github.pr_metadata import inspect_metadata

    for body in [SUMMARY, "修复附件预览。\n### 验证证据\n复现后重新上传正常。"]:
        assert inspect_metadata(title, body, set()) == (label, [])


def test_empty_template() -> None:
    """纯注释、空标题和关闭引用不算说明或验证。"""
    from scripts.shared.github.pr_metadata import inspect_metadata

    template = Path(__file__).resolve().parents[2] / ".github/pull_request_template.md"
    body = "Closes #42\n" + template.read_text(encoding="utf-8")
    assert len(inspect_metadata("fix: handle empty input", body, set())[1]) == 2
    assert len(inspect_metadata("fix: handle empty input", "Correct input.", set())[1]) == 1


def test_keda_title_and_labels() -> None:
    """旧版标题只提示，人工类型优先，避免更改自动化状态。"""
    from scripts.shared.github.pr_metadata import inspect_metadata

    labels = {"agent/review", "auto-merge", "validation/passed"}
    legacy, notes = inspect_metadata("[Agent] [Bug] Repair CI", SUMMARY, labels)
    assert legacy == "type/bug" and len(notes) == 1
    assert inspect_metadata("Repair CI", SUMMARY, labels)[0] is None
    assert inspect_metadata("fix: repair CI", SUMMARY, labels | {"type/feature"})[0] is None
    assert inspect_metadata("fix: repair CI", SUMMARY, labels | {legacy}) == (None, [])
    assert inspect_metadata("docs: " + "a" * 67, SUMMARY, labels)[1]


@pytest.mark.parametrize(
    ("branch", "title_expected"),
    [
        ("feature", ("fix: $(untrusted)", "type/bug")),
        ("kc/org/project/issue-200", ("Add batch grants", "type/feature")),
    ],
)
def test_workflow_entrypoint(tmp_path, monkeypatch, branch, title_expected) -> None:
    """只从可信事件取编号，读取实时状态，不把外部文本或指令写入命令。"""
    from scripts.shared.github.pr_metadata import main

    event = tmp_path / "event.json"
    report = tmp_path / "report.md"
    event.write_text('{"number": 42}', encoding="utf-8")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    monkeypatch.setenv("GITHUB_REPOSITORY", "org/project")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(report))
    title, expected = title_expected
    pr = {
        "state": "open",
        "title": title,
        "head": {"ref": branch, "repo": {"full_name": "org/project"}},
        "body": SUMMARY + "\n::error::untrusted",
        "labels": [{"name": "agent/review"}],
    }
    with patch("subprocess.check_output") as fetch, patch("subprocess.run") as post:
        source = {"labels": [{"name": expected}, {"name": "agent/ready"}, {"name": "auto-merge"}]}
        fetch.side_effect = [json.dumps(pr), json.dumps(source)]
        main()
        assert fetch.call_args_list[0].args[0][-1] == "repos/org/project/pulls/42"
        if branch.startswith("kc/"):
            assert fetch.call_args.args[0][-1] == "repos/org/project/issues/200"
        else:
            assert fetch.call_count == 1
        assert post.call_count == 1
        assert "repos/org/project/issues/42/labels" in post.call_args.args[0]
        assert json.loads(post.call_args.kwargs["input"]) == {"labels": [expected]}
        assert "untrusted" not in str(post.call_args) + report.read_text(encoding="utf-8")
        pr["state"] = "closed"
        fetch.side_effect = [json.dumps(pr)]
        main()
        assert post.call_count == 1
