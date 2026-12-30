"""验证交互预览的命令行入口、静态文件范围与查看器生命周期。"""

import sys
import threading
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "shared" / "view"))
import launch  # noqa: E402
import server  # noqa: E402


@pytest.mark.parametrize(
    "arguments",
    [
        ["--fullscreen", "index.html"],
        ["--interactive"],
        ["--interactive", "--diff", "index.html"],
        ["--interactive", "a.html", "b.html"],
    ],
)
def test_invalid_preview_options(arguments):
    """交互入口只能指向单个工作区文件。"""
    with pytest.raises(SystemExit):
        launch._parse_arguments(["--global", *arguments])


def test_preview_isolation(tmp_path):
    """使用真实 HTTP 验证相对资源、静态预览、目录限制及关闭行为。"""
    root = tmp_path.resolve()
    folder = root / "demo"
    folder.mkdir()
    (folder / "首页 1.html").write_text("<script src='app.js'></script>", encoding="utf-8")
    (folder / "app.js").write_text("document.title='ready'", encoding="utf-8")
    (folder / ".secret.json").write_text("{}", encoding="utf-8")
    (folder / "notes.txt").write_text("private", encoding="utf-8")
    (root / "outside.js").write_text("outside", encoding="utf-8")
    (folder / "link.js").symlink_to(root / "outside.js")
    viewer = server.ViewerHTTPServer(
        server.ServerConfiguration(root, 0, 0, git_available=False), server.ViewerRequestHandler
    )
    threading.Thread(target=viewer.serve_forever, daemon=True).start()
    origin = f"http://127.0.0.1:{viewer.server_port}"
    try:
        with pytest.raises(HTTPError) as denied:
            urlopen(origin + "/api/interactive?path=demo/app.js")
        assert denied.value.code == 403
        assert viewer.preview_server is None
        with pytest.raises(launch.ViewerLaunchError):
            launch._preview_entry(viewer.server_port, "demo/app.js")
        request = launch._parse_arguments(["--interactive", "--fullscreen", "demo/首页 1.html"])
        entry = launch._build_viewer_url(port=viewer.server_port, launch_request=request)
        inline = launch._build_viewer_url(
            port=viewer.server_port, launch_request=request._replace(fullscreen=False)
        )
        assert inline.endswith("#interactive=" + entry)
        assert urlsplit(entry).port != viewer.server_port
        base, name = entry.rsplit("/", 1)
        with urlopen(origin + "/raw/demo/" + name) as static:
            assert "script-src 'none'" in static.headers["Content-Security-Policy"]
        with urlopen(entry) as page:
            policy = page.headers["Content-Security-Policy"]
            assert "sandbox allow-scripts" in policy and "allow-same-origin" not in policy
            assert "form-action 'none'" in policy and "default-src 'none'" in policy
            assert "connect-src " + base + "/" in policy
        with urlopen(base + "/app.js?v=1") as script:
            assert script.read() == (folder / "app.js").read_bytes()
        for path in ["link.js", "%2e%2e/outside.js", ".secret.json", "notes.txt"]:
            with pytest.raises(HTTPError) as refused:
                urlopen(base + "/" + path)
            assert refused.value.code == 403
        with pytest.raises(HTTPError) as missing:
            urlopen(entry.split("/preview/")[0] + "/api/info")
        assert missing.value.code == 404
        with pytest.raises(HTTPError) as unsupported:
            urlopen(Request(entry, method="POST"))
        assert unsupported.value.code == 501
    finally:
        viewer.shutdown()
        viewer.server_close()
    with pytest.raises(URLError):
        urlopen(entry, timeout=1)
