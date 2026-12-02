"""把 ``zview`` 安装为当前用户可从任意目录调用的命令。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

#: 路径保存在环境变量里，避免按调用者的代码页解析路径；参数在独立命令行中转发。
_WINDOWS_COMMAND_TEMPLATE = r"""@echo off
setlocal EnableExtensions DisableDelayedExpansion
{project_setting}
set "zview_python=%zview_project%\.venv\Scripts\python.exe"
set "zview_launch=%zview_project%\scripts\shared\view\launch.py"
if not exist "%zview_python%" goto uv
"%zview_python%" -X utf8 -S "%zview_launch%" --global %*
exit /b %errorlevel%
:uv
uv run --project "%zview_project%" --no-sync python -X utf8 "%zview_launch%" --global %*
exit /b %errorlevel%
"""


def main() -> int:
    """在用户 PATH 目录中安装指向模板查看器入口的 ``zview`` 命令。

    macOS 与 Linux 创建符号链接，Windows 生成 ``zview.cmd``。

    Returns:
        int: 安装成功或已安装时返回 0，目标路径冲突时返回 1。
    """
    user_bin_directory = Path.home() / ".local" / "bin"
    user_bin_directory.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        exit_code = _install_windows_command(user_bin_directory)
    else:
        exit_code = _install_symlink(user_bin_directory)
    if exit_code == 0 and str(user_bin_directory) not in os.environ.get("PATH", "").split(
        os.pathsep
    ):
        print(f"请将 {user_bin_directory} 加入 PATH 后再调用 zview。")
    return exit_code


def _install_windows_command(user_bin_directory: Path) -> int:
    """在 Windows 上生成转发到 ``launch.py`` 的 ``zview.cmd``。

    Args:
        user_bin_directory (Path): 用户级命令目录。

    Returns:
        int: 安装成功或已安装时返回 0，已有其他同名文件时返回 1。
    """
    project_directory = Path(__file__).resolve().parents[3]
    escaped_project_path = str(project_directory).replace("%", "%%")
    project_setting = f'set "zview_project={escaped_project_path}"'
    if not project_setting.isascii():
        # cmd.exe 逐行解码；只在读取非 ASCII 路径时用 UTF-8，启动查看器前恢复原代码页。
        project_setting = (
            'set "zview_codepage="\n'
            'for /f "tokens=2 delims=:" %%p in (\'chcp\') do set "zview_codepage=%%p"\n'
            "if not defined zview_codepage exit /b 1\n"
            "chcp 65001 >nul || exit /b 1\n"
            f"{project_setting}\n"
            "chcp %zview_codepage% >nul || exit /b 1"
        )
    command_text = _WINDOWS_COMMAND_TEMPLATE.format(project_setting=project_setting)
    command_file_bytes = command_text.replace("\n", "\r\n").encode("utf-8")
    installed_command_path = user_bin_directory / "zview.cmd"

    try:
        with installed_command_path.open("xb") as command_file:
            command_file.write(command_file_bytes)
    except (FileExistsError, PermissionError) as install_error:
        if (
            not installed_command_path.is_symlink()
            and installed_command_path.is_file()
            and installed_command_path.read_bytes() == command_file_bytes
        ):
            print(f"zview already installed: {installed_command_path}")
            return 0
        print(f"Cannot install zview: {install_error}", file=sys.stderr)
        return 1

    print(f"Installed zview: {installed_command_path}")
    return 0


def _install_symlink(user_bin_directory: Path) -> int:
    """在 macOS 与 Linux 上创建指向 ``zview`` 入口脚本的符号链接。

    Args:
        user_bin_directory (Path): 用户级命令目录。

    Returns:
        int: 安装成功或已安装时返回 0，目标路径冲突时返回 1。
    """
    viewer_script_path = Path(__file__).resolve().with_name("zview")
    installed_command_path = user_bin_directory / "zview"

    if installed_command_path.is_symlink():
        if installed_command_path.resolve() == viewer_script_path:
            print(f"zview 已安装：{installed_command_path}")
            return 0
        print(
            f"拒绝覆盖已有的 zview 符号链接：{installed_command_path}",
            file=sys.stderr,
        )
        return 1
    if installed_command_path.exists():
        print(f"拒绝覆盖已有文件：{installed_command_path}", file=sys.stderr)
        return 1

    installed_command_path.symlink_to(viewer_script_path)
    print(f"已安装 zview：{installed_command_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
