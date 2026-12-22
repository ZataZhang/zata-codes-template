"""Exercise the installed-style PRD draft checker through its CLI."""

import importlib
import subprocess
import sys
from pathlib import Path

import pytest

CHECKER = Path(__file__).resolve().parents[1] / "skills/prd/scripts/check_prd_structure.py"
DRAFT = (
    """# PRD: Search
> ✅ **交付前置**：无，可立即开工。
> ⬜ **验收状态**：未开工。

## Feature Overview (功能一览)
**现在**　仅有列表
**改动**　提供搜索
**范围**　只读
- **搜索**（FR-1）

# Part A
## 1. Introduction & Goals
### Problem Statement
列表太长。
### Interpretation
| 验证方式 | 输入 / 操作 | 期望观察到的结果 |
|---|---|---|
| 👀 人审 + 自动验证 | 搜索 A | 找到 A |
| 🤖 自动验证 | 清空 | 恢复列表 |
| 🤖 自动验证 | 断网 | 提示失败 |

**我默默定了这些**
- 立即搜索
**我理解为不做**
- 修改记录
- 批量删除
- [ ] 我确认样例

### What The User Gets
搜索框
### Measurable Objectives
结果正确
## 2. Human Review Map
### 决策一
**请确认：** 默认立即搜索？
- [ ] 是
**验收：** 输入即筛选
## 3. Usage And Impact After Implementation
输入
## 4. Requirement Shape
搜索框
# Part B
## 5. Repository Context And Architecture Fit
复用列表
## 6. Recommendation
原位搜索
## 7. Implementation Guide
### 7.6 Realistic Validation Plan
```yaml
"""
    + "".join(
        f"""- id: rv-{number}
  behavior: "{action}"
  expected: {expected}
  reviewer: {reviewer}
  presentation: screenshot
  real_entry: search page
  mock_boundary: none
  tier: R1
  test_layer: e2e
  required_for_acceptance: true
  negative_control: invalid query
  expected_fail: missing result
"""
        for number, (action, expected, reviewer) in enumerate(
            [
                ("搜索 A", "找到 A", "human"),
                ("清空", "恢复列表", "verifier"),
                ("断网", "提示失败", "verifier"),
            ],
            1,
        )
    )
    + """```
## 8. Delivery Dependencies
- Depends on tasks/issues:
  - none
- Gate type: none
- Sequence: via-main
## 9. Acceptance Checklist
### Human-Confirmed
- [ ] 核对搜索
### Validation Acceptance
- [ ] 检查结果
## 10. Functional Requirements
- FR-1: 搜索
## 11. Non-Goals
写入
## 12. Risks And Follow-Ups
网络
## 13. Decision Log
复用
"""
)


@pytest.mark.parametrize(
    ("before", "after", "error"),
    [
        ("- [ ] 我确认样例", "- [x] 我确认样例", ""),
        ("**现在**　仅有列表", "", "Feature Overview"),
        ("（FR-1）", "（FR-2）", "missing FR-1"),
        ("## 11. Non-Goals", "## 11. Removed", "Non-Goals"),
        ("**我默默定了这些**", "", "我默默定了这些"),
        ("- 立即搜索", "", "list entries"),
        ("- [ ] 我确认样例", "", "confirmation checkbox"),
        ("- [ ] 是", "", "checkbox"),
        ("- [ ] 核对搜索", "", "Human-Confirmed"),
        ("| 断网 | 提示失败 |", "| 断网 | 无响应 |", "row 3"),
        ('behavior: "清空"', 'behavior: "取消"', "row 2"),
        ("reviewer: human", "reviewer: verifier", "row 1"),
        ("expected: 找到 A", "expected: [", "invalid YAML"),
        ("id: rv-3", "id: rv-2", "duplicate"),
        ("## 11. Non-Goals", "```md\n## 11. Non-Goals\n```", "Non-Goals"),
    ],
)
def test_draft_gate(before: str, after: str, error: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run the same validation logic without spawning a new interpreter per mutation."""
    monkeypatch.syspath_prepend(str(CHECKER.parent))
    checker = importlib.import_module("check_prd_structure")
    assert before in DRAFT
    issues = checker.validate(DRAFT.replace(before, after, 1))
    if error:
        assert any(error in message for _, message in issues), issues
    else:
        assert not issues


def test_draft_cli(tmp_path: Path) -> None:
    """Verify the actual CLI accepts open items without editing them."""
    draft = tmp_path / "pending PRD.md"
    draft.write_text(DRAFT, encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(CHECKER), str(draft)], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    assert draft.read_text(encoding="utf-8") == DRAFT
