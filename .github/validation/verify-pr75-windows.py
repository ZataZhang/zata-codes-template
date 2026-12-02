"""用 Windows 实际 CLI、TCP 监听 PID 和 HTTP 响应验证查看器。"""

import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen


def run(*arguments, cwd=None, expected=0):
    completed = subprocess.run(
        arguments, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        timeout=50, check=False,
    )
    output = completed.stdout.decode("utf-8", errors="replace")
    print(f"{arguments[0]} -> {completed.returncode}\n{output[-3000:]}", flush=True)
    assert completed.returncode == expected, (arguments[0], completed.returncode, output)
    return output


def zview(*arguments, cwd, expected=0):
    # 每次新开一个 PowerShell 并等它退出，后续请求可独立检验常驻实例。
    literals = ["'" + str(arg).replace("'", "''") + "'" for arg in arguments]
    statement = "zview " + " ".join(literals) + "; exit $LASTEXITCODE"
    encoded = base64.b64encode(statement.encode("utf-16le")).decode("ascii")
    return run("pwsh", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded,
               cwd=cwd, expected=expected)


def viewer_url(output):
    return re.search(r"http://127\.0\.0\.1:\d+/\?[^\s]+", output).group()


def http(port, route, body=None):
    payload = None if body is None else json.dumps(body).encode("utf-8")
    request = Request(f"http://127.0.0.1:{port}{route}", data=payload,
                      headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=20) as response:
        return json.load(response)


def listeners(port):
    netstat = subprocess.check_output(["netstat", "-ano", "-p", "TCP"], timeout=10)
    return {int(match.group(1)) for match in re.finditer(
        rb"(?m)^\s*TCP\s+127\.0\.0\.1:" + str(port).encode("ascii")
        + rb"\s+\S+\s+LISTENING\s+(\d+)\s*$", netstat)}


def check_instance(url, expected_root, records):
    port = urlsplit(url).port
    assert Path(http(port, "/api/info")["view_root_path"]) == expected_root
    for record_path in records:
        fields = dict(line.split("=", 1) for line in
                      record_path.read_text(encoding="utf-8").splitlines() if "=" in line)
        if Path(fields["VIEW_REPO_ROOT"]) == expected_root:
            pid = int(fields["VIEW_PID"])
            assert int(fields["VIEW_PORT"]) == port and listeners(port) == {pid}, fields
            print(f"Verified {expected_root}, server PID {pid}, port {port}.", flush=True)
            return port, record_path
    raise AssertionError(f"Missing registry for {expected_root}")


def assert_stopped(port, record_path):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        if not record_path.exists() and not listeners(port):
            return
        time.sleep(0.25)
    raise AssertionError(f"Server still listening on {port} or registry remains at {record_path}")


assert sys.platform == "win32"
root = Path.cwd().resolve()
scratch = Path(tempfile.mkdtemp(prefix="zview-smoke-", dir=os.environ["RUNNER_TEMP"]))
cache = scratch / "cache"
os.environ["XDG_CACHE_HOME"] = str(cache)
os.environ["PATH"] += os.pathsep + str(Path(os.environ["ProgramFiles"]) / "Git" / "bin")
tool_dir = Path.home() / ".local" / "bin"
wrapper = tool_dir / "zview.cmd"
assert not wrapper.exists()
os.environ["PATH"] = str(tool_dir) + os.pathsep + os.environ["PATH"]
run("uv", "venv", "--python", sys.executable, ".venv")
run("just", "view-install")
installed = wrapper.read_bytes()
run("just", "view-install")
assert wrapper.read_bytes() == installed
wrapper.write_bytes(b"@echo protected\r\n")
run("just", "view-install", expected=1)
assert wrapper.read_bytes() == b"@echo protected\r\n"
wrapper.write_bytes(installed)

first = scratch / "案例 A"
second = scratch / "案例 B"
run("git", "init", "-q", first)
for name in ("中文 one.md", "two (files)!.txt"):
    (first / name).write_text(name, encoding="utf-8")
run("git", "add", ".", cwd=first)
run("git", "-c", "user.name=CI", "-c", "user.email=ci@example.invalid",
    "commit", "-qm", "fixture", cwd=first)
run("git", "worktree", "add", "-q", "--detach", second, "HEAD", cwd=first)

# 用必定失败的 uv 证明安装入口走项目 venv，避免两个分支都回退到 uv 仍显示成功。
original_path = os.environ["PATH"]
shim = scratch / "guard"
shim.mkdir()
(shim / "uv.cmd").write_bytes(b"@exit /b 95\r\n")
os.environ["PATH"] = str(shim) + os.pathsep + original_path
common = ["--no-open", "--no-fetch"]
output = zview(*common, "中文 one.md", "two (files)!.txt", cwd=first)
url = viewer_url(output)
assert parse_qs(urlsplit(url).query)["path"] == ["中文 one.md", "two (files)!.txt"]
def records():
    return cache.glob("zview/*/.env.view-state")


port, record = check_instance(url, first, records())
before = record.read_bytes()
assert urlsplit(viewer_url(zview(*common, cwd=first))).port == port
assert record.read_bytes() == before
http(port, "/api/tree")
http(port, "/api/changes")
assert len(list(records())) == 1
options = http(port, "/api/worktrees")["worktrees"]
other, = [option for option in options if not option["current"]]
opened = http(port, "/api/open", {"worktree_id": other["id"], "view": "files"})
other_port, other_record = check_instance(opened["url"], second, records())
assert other_port != port
zview("--stop", cwd=second)
assert_stopped(other_port, other_record)
check_instance(url, first, records())
zview("--stop", cwd=first)
assert_stopped(port, record)
zview("--stop", cwd=first)
os.environ["PATH"] = original_path

# 移出项目 venv 后由真实 uv 启动第二个项目并复用第一个项目刚释放的端口。
(root / ".venv").rename(root / ".venv-saved")
assert not (root / ".venv" / "Scripts" / "python.exe").exists()
plain = scratch / "独立项目"
plain.mkdir()
url = viewer_url(zview(*common, "--port", str(port), cwd=plain))
fallback_port, other_record = check_instance(url, plain, records())
project_roots = {Path(entry["root"]) for entry in http(port, "/api/projects")["projects"]}
assert project_roots == {plain}, project_roots
assert fallback_port == port
zview("--stop", cwd=plain)
assert_stopped(port, other_record)
if not (root / ".venv").exists():
    (root / ".venv-saved").rename(root / ".venv")

project_url = viewer_url(run("just", "view", *common, "--idle-timeout", "4"))
project_port, project_record = check_instance(project_url, root, [root / ".env.view-state"])
assert_stopped(project_port, project_record)
print("PASS: Windows install, both command paths, reuse, worktree switch, stop and idle cleanup.")
