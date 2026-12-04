"""把当前 Git 工作区的默认远程地址转换为可打开的网页链接。"""

import subprocess
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit


def read_default_remote_web_url(repository_root: Path) -> str:
    """读取当前分支使用的远程仓库网页地址；无法安全转换时返回空串。"""
    remote_names_result = subprocess.run(
        ["git", "remote"],
        cwd=repository_root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if remote_names_result.returncode != 0:
        return ""
    remote_names = remote_names_result.stdout.splitlines()
    branch_result = subprocess.run(
        ["git", "symbolic-ref", "--quiet", "--short", "HEAD"],
        cwd=repository_root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    tracking_remote_name = ""
    if branch_result.returncode == 0:
        tracking_remote_result = subprocess.run(
            ["git", "config", "--get", f"branch.{branch_result.stdout.strip()}.remote"],
            cwd=repository_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        if tracking_remote_result.returncode == 0:
            tracking_remote_name = tracking_remote_result.stdout.strip()
    push_remote_result = subprocess.run(
        ["git", "config", "--get", "remote.pushDefault"],
        cwd=repository_root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    push_remote_name = (
        push_remote_result.stdout.strip() if push_remote_result.returncode == 0 else ""
    )
    if tracking_remote_name in remote_names:
        remote_name = tracking_remote_name
    elif push_remote_name in remote_names:
        remote_name = push_remote_name
    elif "origin" in remote_names:
        remote_name = "origin"
    elif len(remote_names) == 1:
        remote_name = remote_names[0]
    else:
        return ""

    remote_url_result = subprocess.run(
        ["git", "remote", "get-url", remote_name],
        cwd=repository_root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if remote_url_result.returncode != 0:
        return ""
    remote_url = remote_url_result.stdout.strip()
    if remote_url.startswith("git@") and ":" in remote_url:
        host_name, repository_path = remote_url[4:].split(":", 1)
        remote_url = f"https://{host_name}/{repository_path}"
    elif remote_url.startswith("ssh://git@"):
        try:
            ssh_url = urlsplit(remote_url)
            if ssh_url.port is not None:
                return ""
        except ValueError:
            return ""
        remote_url = "https://" + remote_url.removeprefix("ssh://git@")

    try:
        parsed_url = urlsplit(remote_url)
    except ValueError:
        return ""
    if (
        parsed_url.scheme not in {"http", "https"}
        or not parsed_url.hostname
        or parsed_url.username
        or parsed_url.password
        or parsed_url.query
        or parsed_url.fragment
        or not parsed_url.path.strip("/")
    ):
        return ""
    repository_path = parsed_url.path.removesuffix(".git").rstrip("/")
    return urlunsplit((parsed_url.scheme, parsed_url.netloc, repository_path, "", ""))
