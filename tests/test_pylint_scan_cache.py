"""用临时仓库验证手动重复检查的缓存和跨文件负控。"""

import os
import shutil
import subprocess
import sys
from pathlib import Path


def test_duplicate_scan_cache(tmp_path: Path) -> None:
    """同输入复用成功结果，修改比较文件后仍能查到新增的重复。"""
    hooks = Path("hooks/shared")
    script = hooks / "run_pylint_duplication_check.py"
    (tmp_path / hooks).mkdir(parents=True)
    for source in (script, hooks / "duplication_check_utils.py"):
        shutil.copyfile(Path(__file__).resolve().parents[1] / source, tmp_path / source)
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    backend = tmp_path / "src/backend"
    backend.mkdir(parents=True)
    for package in (backend.parent, backend):
        (package / "__init__.py").touch()
    candidate = backend / "candidate.py"
    other = backend / "other.py"
    block = "".join(f"field_{index} = {index}\n" for index in range(16))
    candidate.write_text(block, encoding="utf-8")
    other.write_text("unique_value = 1\n", encoding="utf-8")
    clean_env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("GIT_", "DUPLICATION_CHECK_")) and key != "CI"
    }
    clean_env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + clean_env["PATH"]

    def scan(path: Path = candidate, *, expected: int = 0, **environment: str) -> str:
        """调用生产入口并保留错误信息。"""
        completed = subprocess.run(
            [sys.executable, str(script), str(path.relative_to(tmp_path))],
            cwd=tmp_path,
            env=clean_env | environment,
            capture_output=True,
            encoding="utf-8",
            check=False,
        )
        assert completed.returncode == expected, completed.stdout + completed.stderr
        return completed.stdout

    assert "no candidate-touching" in scan()
    assert "cache hit" in scan()
    assert "cache hit" not in scan(CI="true")
    assert "cache hit" not in scan(DUPLICATION_CHECK_NO_CACHE="1")
    assert "cache hit" not in scan(DUPLICATION_CHECK_FORCE="1")
    assert "cache hit" not in scan(other)
    assert "cache hit" not in scan()
    (tmp_path / ".git/pylint-duplicate-code.ok").write_bytes(b"\xff")
    assert "cache hit" not in scan()
    (tmp_path / ".pylintrc").write_text(
        "[SIMILARITIES]\nmin-similarity-lines=5\n", encoding="utf-8"
    )
    assert "cache hit" not in scan()
    other.write_text(block, encoding="utf-8")
    for _ in range(2):
        report = scan(expected=1)
        assert "candidate.py" in report and "other.py" in report
