"""仅为显式选择的 HTML 提供独立回环来源，不挂载查看器路由。"""

from __future__ import annotations

import secrets
import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

import instance
import workspace
from workspace_read import resolve_repository_path


class PreviewServer(ThreadingHTTPServer):
    """每个查看器按需启动一个静态服务，每个目录使用独立的随机路径。"""

    def __init__(self, viewer_port: int, touch: Callable[[], None]) -> None:
        """绑定随机端口，并将资源读取计入查看器活动。"""
        super().__init__((instance.LOOPBACK_HOST, 0), _AssetHandler)
        self.origin = f"http://{instance.LOOPBACK_HOST}:{self.server_port}"
        self.viewer_origin = f"http://{instance.LOOPBACK_HOST}:{viewer_port}"
        self.touch = touch
        self.directories: dict[str, Path] = {}
        self._tokens: dict[Path, str] = {}
        threading.Thread(target=self.serve_forever, args=(0.1,), daemon=True).start()

    def entry(self, document: Path) -> str:
        """在查看器的预览锁内为已校验的文件生成入口。"""
        directory = document.parent
        if directory not in self._tokens:
            token = secrets.token_urlsafe(24)
            self._tokens[directory] = token
            self.directories[token] = directory
        return f"{self.origin}/preview/{self._tokens[directory]}/{quote(document.name)}"


class _AssetHandler(BaseHTTPRequestHandler):
    server: PreviewServer

    def log_message(self, format: str, *args: object) -> None:
        """不把随机访问路径写入常驻日志。"""

    def do_GET(self) -> None:  # noqa: N802
        """仅返回入口目录内已知类型的静态文件，拒绝隐藏路径及越界链接。"""
        path = urlsplit(self.path).path
        prefix, _, remainder = path.partition("/preview/")
        token, _, encoded_path = remainder.partition("/")
        directory = self.server.directories.get(token)
        if prefix or not directory or self.headers.get("Host") != self.server.origin[7:]:
            self.send_error(404)
            return
        relative_path = unquote(encoded_path)
        asset = resolve_repository_path(directory, relative_path)
        if (
            not asset
            or any(part.startswith(".") for part in Path(relative_path).parts)
            or any(part.startswith(".") for part in asset.relative_to(directory).parts)
            or workspace.resolve_raw_content_type(asset.name) == "application/octet-stream"
            or asset.suffix.lower() != Path(relative_path).suffix.lower()
        ):
            self.send_error(403)
            return
        try:
            payload = workspace.build_raw_file_payload(directory, relative_path)
        except OSError:
            self.send_error(404)
            return
        if isinstance(payload, workspace.WorkspacePayload):
            self.send_error(payload.status_code)
            return
        self.server.touch()
        source = f"{self.server.origin}/preview/{token}/"
        self.send_response(200)
        self.send_header("Content-Type", payload.content_type)
        self.send_header("Content-Length", str(len(payload.body_bytes)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        # 沙箱文档的来源为 null，本地模块、字体和 JSON 仍需跨来源读取。
        self.send_header("Access-Control-Allow-Origin", "null")
        self.send_header(
            "Content-Security-Policy",
            "sandbox allow-scripts allow-popups allow-forms; default-src 'none'; "
            f"script-src 'unsafe-inline' {source}; style-src 'unsafe-inline' {source}; "
            f"img-src data: blob: {source}; font-src data: {source}; connect-src {source}; "
            f"frame-ancestors {self.server.viewer_origin}; base-uri 'none'; form-action 'none'",
        )
        self.end_headers()
        self.wfile.write(payload.body_bytes)
