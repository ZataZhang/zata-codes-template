"""``just view`` 与全局 ``zview`` 的客户端入口：复用实例，或起一个再打开。

``just view`` 默认落在**改动视图**；``zview`` 默认查看当前目录，Git 子目录也显示其改动。
文件视图由
``--files`` 显式选择。生命周期逻辑只有这一份实现，``just diff`` 只是转发到同一入口
的薄别名。项目内登记保存在仓库根的 ``.env.view-state``；全局登记和日志保存在用户缓存：

- **打开路径**：读登记 → 三项新鲜度校验（进程存活 / 端口可连 / 仓库一致）→ 命中就
  拼 URL 直接打开并立刻返回，不重启进程；任一校验失败即判定陈旧，清理登记后转入
  启动路径。
- **启动路径**：选端口（显式 ``--port`` → 登记值 → 8791 → 系统空闲端口）→ 以新会话
  拉起服务并把日志写进项目 ``logs/`` 或用户缓存 → 轮询首个健康接口直到成功
  （不使用固定 ``sleep``）→ 写登记 → 打开浏览器。
- **回收路径**：``--stop`` 读登记 → 终止进程 → 清理登记。结束实例走进程信号，不新增
  任何 HTTP 写路由——只读是硬边界，不为运维便利开第一个写口子。
"""

from __future__ import annotations

import argparse
import hashlib
import os
import signal
import socket
import sys
import time
from pathlib import Path
from typing import NamedTuple, TextIO
from urllib.parse import urlencode

import instance

#: 没有登记值也没有显式 ``--port`` 时优先尝试的端口；与后端 8000 / 管理前端 5173 /
#: 前台 3000 三个默认端口不重叠，被占用则继续退让。
DEFAULT_VIEWER_PORT = 8791

#: 服务日志落在被 gitignore 覆盖的 ``logs/`` 下，排障入口之一。
SERVICE_LOG_RELATIVE_PATH = Path("logs") / "view-viewer.log"

#: 界面视图取值，与静态页读取的 ``view`` 查询参数一致。默认进改动视图：``just view``
#: 的日常用法就是「看一眼改了什么」，文件视图由 ``--files`` 显式选择。
FILES_VIEW = "files"
DIFF_VIEW = "diff"

_READY_TIMEOUT_SECONDS = 5.0
_READY_POLL_INTERVAL_SECONDS = 0.02
_REQUEST_TIMEOUT_SECONDS = 1.0
_STOP_TIMEOUT_SECONDS = 5.0
_STOP_POLL_INTERVAL_SECONDS = 0.05


class ViewerLaunchError(RuntimeError):
    """客户端入口无法完成本次调用。"""


class LaunchRequest(NamedTuple):
    """一次 ``just view`` 调用的解析结果。

    与 :class:`instance.ViewInstanceRecord` 同理，用 ``NamedTuple`` 而不是 dataclass：
    本模块每次 ``just view`` 都要在 150ms 的复用命中预算里被 import 一次。

    Attributes:
        requested_paths (tuple[str, ...]): ``just view`` 的直达路径，或 ``zview`` 要直接打开的
            文件路径；全局目录模式下为空。
        view (str): 初始视图，``files`` 或 ``diff``；默认 ``diff``。
        requested_port (int | None): 显式 ``--port``；未给时为 ``None``。
        idle_timeout_seconds (float): 空闲回收时限；非正数表示关闭自动回收。
        no_reuse (bool): 强制新起实例，不复用既有实例。
        no_open (bool): 只打印 URL，不打开浏览器。
        stop (bool): 回收本次查看目标的常驻实例。
        global_mode (bool): 是否按全局目录查看模式解析路径。
        git_available (bool): 目标目录是否位于 Git 仓库中。
        git_prefix (str): 目标目录在所属 Git 仓库中的相对路径前缀。
        no_fetch (bool): 是否跳过启动时的后台远端引用同步。
        commit (str | None): 只读查看的提交哈希，启动前展开为完整哈希。
        interactive (bool): 是否显式启用 HTML 交互预览。
        fullscreen (bool): 是否直接打开独立预览地址。
        explicit_diff (bool): 是否显式指定了改动视图。
    """

    requested_paths: tuple[str, ...]
    view: str
    requested_port: int | None
    idle_timeout_seconds: float
    no_reuse: bool
    no_open: bool
    stop: bool = False
    global_mode: bool = False
    git_available: bool = True
    git_prefix: str = ""
    no_fetch: bool = False
    explicit_diff: bool = False
    commit: str | None = None
    interactive: bool = False
    fullscreen: bool = False


def main(argv: list[str] | None = None) -> int:
    """执行一次 ``just view`` 调用。

    Args:
        argv (list[str] | None): 命令行参数；``None`` 时取 ``sys.argv[1:]``。

    Returns:
        int: 进程退出码。
    """
    try:
        return _run_launch_request(_parse_arguments(argv))
    except ViewerLaunchError as launch_error:
        print(f"错误：{launch_error}", file=sys.stderr)
        return 1


def _run_launch_request(launch_request: LaunchRequest) -> int:
    """按解析结果走打开、启动或回收路径。

    Args:
        launch_request (LaunchRequest): 本次调用的解析结果。

    Returns:
        int: 进程退出码。
    """
    if launch_request.global_mode:
        repository_root, launch_request = _resolve_global_target(launch_request)
    else:
        os.environ.pop(instance.GIT_PREFIX_ENVIRONMENT_VARIABLE, None)
        os.environ.pop(instance.RUNTIME_DIRECTORY_ENVIRONMENT_VARIABLE, None)
        repository_root = instance.resolve_repository_root()
    if launch_request.interactive:
        if not launch_request.requested_paths:
            raise ViewerLaunchError("--interactive 需要一个 HTML 文件。")
        document = repository_root / launch_request.requested_paths[0]
        if document.suffix.lower() not in {".html", ".htm"} or not document.is_file():
            raise ViewerLaunchError("--interactive 需要一个现有的 HTML 文件。")
        launch_request = launch_request._replace(view=FILES_VIEW)
    if launch_request.commit is not None:
        if (
            launch_request.stop
            or launch_request.requested_paths
            or not launch_request.git_available
        ):
            raise ViewerLaunchError("--commit 仅适用于 Git 目录，不能与文件路径或 --stop 同用。")
        import revisions

        commit_hash = revisions.resolve_commit_hash(repository_root, launch_request.commit)
        if not commit_hash:
            raise ViewerLaunchError("无法定位提交，请提供本地唯一的短哈希或完整提交哈希。")
        launch_request = launch_request._replace(commit=commit_hash)
    if launch_request.stop:
        return _stop_resident_instance(repository_root)

    if launch_request.git_available and not launch_request.no_fetch:
        import remote_sync

        if not remote_sync.start_background_remote_fetch(repository_root):
            print(
                "⚠️ 无法启动远端引用同步，Git Log 将使用本地已有引用。",
                file=sys.stderr,
            )

    remembered_instance = instance.read_instance_record(repository_root)
    if remembered_instance is not None and not launch_request.no_reuse:
        if _is_instance_reusable(
            remembered_instance,
            repository_root,
            git_available=launch_request.git_available,
        ):
            return _open_resident_instance(remembered_instance, launch_request)
        print(
            f"登记项已陈旧（pid {remembered_instance.process_id}，"
            f"端口 {remembered_instance.port}），重新起服务。"
        )
        instance.clear_instance_record(
            repository_root, expected_process_id=remembered_instance.process_id
        )

    return _start_new_instance(
        repository_root,
        launch_request,
        remembered_port=remembered_instance.port if remembered_instance else None,
    )


def _parse_arguments(argv: list[str] | None) -> LaunchRequest:
    """解析命令行参数。

    Args:
        argv (list[str] | None): 命令行参数。

    Returns:
        LaunchRequest: 解析结果。
    """
    argument_values = sys.argv[1:] if argv is None else argv
    argument_parser = argparse.ArgumentParser(
        prog="zview" if "--global" in argument_values else "just view",
        description="打开本机文件与改动查看器。",
    )
    argument_parser.add_argument(
        "--global",
        dest="global_mode",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    argument_parser.add_argument(
        "paths",
        nargs="*",
        metavar="路径",
        help="zview 的目标目录或要直接打开的文件；just view 最多接受一个路径",
    )
    view_selection_group = argument_parser.add_mutually_exclusive_group()
    view_selection_group.add_argument(
        "--files",
        action="store_true",
        help="进入文件视图（默认进入改动视图）",
    )
    view_selection_group.add_argument(
        "--commit", metavar="SHA", help="直接查看指定提交的只读改动（短哈希或完整哈希）"
    )
    view_selection_group.add_argument(
        "--diff",
        action="store_true",
        help="进入改动视图（默认视图）",
    )
    argument_parser.add_argument("--port", type=int, default=None, help="指定监听端口")
    argument_parser.add_argument(
        "--idle-timeout",
        type=float,
        default=None,
        help="空闲回收时限（秒），0 表示关闭自动回收",
    )
    argument_parser.add_argument(
        "--no-reuse",
        action="store_true",
        help="强制新起一个实例，不复用既有实例",
    )
    argument_parser.add_argument(
        "--no-open",
        action="store_true",
        help="只打印 URL，不打开浏览器",
    )
    argument_parser.add_argument(
        "--no-fetch",
        action="store_true",
        help="跳过启动时的后台远端引用同步",
    )
    argument_parser.add_argument(
        "--stop",
        action="store_true",
        help="回收当前查看目标的常驻查看器实例，不打开界面",
    )
    argument_parser.add_argument(
        "--interactive", action="store_true", help="隔离运行可信 HTML 的脚本"
    )
    argument_parser.add_argument(
        "--fullscreen", action="store_true", help="独立打开交互页面，隐藏查看器"
    )
    parsed_arguments = argument_parser.parse_args(argument_values)
    if parsed_arguments.fullscreen and not parsed_arguments.interactive:
        argument_parser.error("--fullscreen 需要 --interactive")
    if parsed_arguments.interactive and (
        len(parsed_arguments.paths) != 1
        or parsed_arguments.stop
        or parsed_arguments.diff
        or parsed_arguments.commit is not None
    ):
        argument_parser.error(
            "--interactive 只接受一个 HTML 文件，不能与 --stop、--diff、--commit 同用"
        )
    if parsed_arguments.stop and len(parsed_arguments.paths) > 1:
        argument_parser.error("--stop 最多接受一个目录")
    if not parsed_arguments.global_mode and len(parsed_arguments.paths) > 1:
        argument_parser.error("just view 最多接受一个路径")

    return LaunchRequest(
        requested_paths=tuple(parsed_arguments.paths),
        view=FILES_VIEW if parsed_arguments.files else DIFF_VIEW,
        requested_port=parsed_arguments.port,
        idle_timeout_seconds=(
            instance.DEFAULT_IDLE_TIMEOUT_SECONDS
            if parsed_arguments.idle_timeout is None
            else parsed_arguments.idle_timeout
        ),
        no_reuse=parsed_arguments.no_reuse,
        no_open=parsed_arguments.no_open,
        no_fetch=parsed_arguments.no_fetch,
        stop=parsed_arguments.stop,
        global_mode=parsed_arguments.global_mode,
        explicit_diff=parsed_arguments.diff,
        commit=parsed_arguments.commit,
        interactive=parsed_arguments.interactive,
        fullscreen=parsed_arguments.fullscreen,
    )


def _resolve_global_target(launch_request: LaunchRequest) -> tuple[Path, LaunchRequest]:
    """解析 `zview` 的目标目录或直达文件，并确定 Git 子目录前缀与用户缓存位置。

    Args:
        launch_request (LaunchRequest): 命令行解析结果。

    Returns:
        tuple[Path, LaunchRequest]: 作为查看根目录的目标路径及补齐 Git 状态后的请求。

    Raises:
        ViewerLaunchError: 目标路径不存在、参数混用目录与文件或无法解析。
    """
    requested_paths = tuple(
        Path(requested_path).expanduser() for requested_path in launch_request.requested_paths
    )
    absolute_requested_paths = tuple(
        requested_path if requested_path.is_absolute() else Path.cwd() / requested_path
        for requested_path in requested_paths
    )
    try:
        resolved_requested_paths = tuple(
            dict.fromkeys(
                requested_path.resolve(strict=True) for requested_path in absolute_requested_paths
            )
        )
    except (OSError, RuntimeError) as path_error:
        inaccessible_path = getattr(path_error, "filename", None) or path_error
        raise ViewerLaunchError(f"目标路径无法访问：{inaccessible_path}") from path_error

    if (
        launch_request.stop
        and resolved_requested_paths
        and not (len(resolved_requested_paths) == 1 and resolved_requested_paths[0].is_dir())
    ):
        raise ViewerLaunchError("--stop 的目标必须是一个目录。")

    if not resolved_requested_paths:
        target_directory = Path.cwd().resolve()
        direct_file_paths: tuple[str, ...] = ()
    elif len(resolved_requested_paths) == 1 and resolved_requested_paths[0].is_dir():
        target_directory = resolved_requested_paths[0]
        direct_file_paths = ()
    elif all(requested_path.is_file() for requested_path in resolved_requested_paths):
        if launch_request.explicit_diff:
            raise ViewerLaunchError("直接打开文件时不能使用 --diff，请移除 --diff。")
        parent_directories = tuple(
            requested_path.parent for requested_path in resolved_requested_paths
        )
        try:
            target_directory = Path(os.path.commonpath(parent_directories)).resolve(strict=True)
        except (OSError, RuntimeError, ValueError) as path_error:
            raise ViewerLaunchError("这些文件没有共同的可访问目录。") from path_error
        direct_file_paths = tuple(
            requested_path.relative_to(target_directory).as_posix()
            for requested_path in resolved_requested_paths
        )
    else:
        raise ViewerLaunchError("请提供一个目录，或一个/多个现有文件；不能混合目录与文件。")

    if not target_directory.is_dir():
        raise ViewerLaunchError(f"目标路径不是文件夹：{target_directory}")

    try:
        git_repository_root = instance.resolve_repository_root(target_directory)
    except (OSError, RuntimeError):
        git_repository_root = None
    if git_repository_root is not None:
        try:
            target_directory.relative_to((git_repository_root / ".git").resolve())
        except ValueError:
            pass
        else:
            git_repository_root = None
    if git_repository_root is not None:
        try:
            git_prefix = target_directory.relative_to(git_repository_root).as_posix()
        except ValueError:
            git_repository_root = None
            git_prefix = ""
    else:
        git_prefix = ""
    git_available = git_repository_root is not None
    if git_prefix == ".":
        git_prefix = ""

    cache_root_text = os.environ.get("XDG_CACHE_HOME")
    cache_root = (
        Path(cache_root_text).expanduser().resolve() if cache_root_text else Path.home() / ".cache"
    )
    target_hash = hashlib.sha256(os.fsencode(target_directory)).hexdigest()
    runtime_directory = cache_root / "zview" / target_hash
    try:
        runtime_directory.mkdir(parents=True, exist_ok=True)
    except OSError as cache_error:
        raise ViewerLaunchError(f"无法创建查看器缓存目录：{runtime_directory}") from cache_error
    os.environ[instance.RUNTIME_DIRECTORY_ENVIRONMENT_VARIABLE] = str(runtime_directory)
    if git_prefix:
        os.environ[instance.GIT_PREFIX_ENVIRONMENT_VARIABLE] = f"{git_prefix.rstrip('/')}/"
    else:
        os.environ.pop(instance.GIT_PREFIX_ENVIRONMENT_VARIABLE, None)

    selected_view = FILES_VIEW if direct_file_paths or not git_available else launch_request.view
    return target_directory, launch_request._replace(
        requested_paths=direct_file_paths,
        view=selected_view,
        git_available=git_available,
        git_prefix=git_prefix,
    )


def _is_instance_reusable(
    instance_record: instance.ViewInstanceRecord | None,
    repository_root: Path,
    *,
    git_available: bool,
) -> bool:
    """四项新鲜度校验：目标一致、Git 模式一致、进程存活、端口可连。

    四项缺一不可——单看进程存活会撞上进程号复用，单看端口可连会撞上端口被别的进程
    占用；目标与 Git 模式检查让不同目录和文件系统模式互不串台。

    Args:
        instance_record (instance.ViewInstanceRecord | None): 登记记录。
        repository_root (Path): 本次调用的仓库根。

    Returns:
        bool: 登记项是否指向一个可用于复用的活实例。
    """
    if instance_record is None:
        return False
    if instance_record.repository_root != repository_root:
        return False
    if instance_record.git_available != git_available:
        return False
    if not _is_process_alive(instance_record.process_id):
        return False
    return _is_port_connectable(instance_record.port)


def _is_process_alive(process_id: int) -> bool:
    """判断进程号是否仍存活。

    Args:
        process_id (int): 待探测的进程号。

    Returns:
        bool: 进程存活且属于当前用户时为 ``True``。
    """
    try:
        if sys.platform == "win32":
            return instance.is_windows_process_alive(process_id)
        os.kill(process_id, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        # 进程存在但不属于当前用户：不可能是我们起出来的服务，按不新鲜处理。
        return False
    return True


def _is_port_connectable(port: int) -> bool:
    """判断回环地址上的端口是否可连接。

    Args:
        port (int): 端口号。

    Returns:
        bool: 能建立 TCP 连接时为 ``True``。
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe_socket:
        probe_socket.settimeout(_REQUEST_TIMEOUT_SECONDS)
        return probe_socket.connect_ex((instance.LOOPBACK_HOST, port)) == 0


def _is_port_available(port: int) -> bool:
    """判断端口能否被本机回环绑定。

    与服务的绑定口径保持一致（都得能独占绑定），因此端口被本实例或任何别的进程占着
    都判为不可用。

    Args:
        port (int): 端口号。

    Returns:
        bool: 能独占绑定时为 ``True``。
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe_socket:
        try:
            probe_socket.bind((instance.LOOPBACK_HOST, port))
        except OSError:
            return False
    return True


def _select_port(*, requested_port: int | None, remembered_port: int | None) -> int:
    """按「显式端口 → 登记值 → 默认端口 → 系统空闲端口」选一个可用端口。

    Args:
        requested_port (int | None): 显式 ``--port``。
        remembered_port (int | None): 陈旧登记里记下的端口。

    Returns:
        int: 可用的端口号。

    Raises:
        ViewerLaunchError: 显式指定的端口已被占用。
    """
    if requested_port is not None:
        if not _is_port_available(requested_port):
            raise ViewerLaunchError(f"端口 {requested_port} 已被占用，请换一个或省略 --port。")
        return requested_port

    for candidate_port in (remembered_port, DEFAULT_VIEWER_PORT):
        if candidate_port is not None and _is_port_available(candidate_port):
            return candidate_port

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as reservation_socket:
        reservation_socket.bind((instance.LOOPBACK_HOST, 0))
        return int(reservation_socket.getsockname()[1])


def _start_new_instance(
    repository_root: Path,
    launch_request: LaunchRequest,
    *,
    remembered_port: int | None,
) -> int:
    """拉起一个新实例、登记它，并打开界面。

    Args:
        repository_root (Path): 仓库根绝对路径。
        launch_request (LaunchRequest): 本次调用的解析结果。
        remembered_port (int | None): 陈旧登记里记下的端口，作为端口选择的首选。

    Returns:
        int: 进程退出码。
    """
    selected_port = _select_port(
        requested_port=launch_request.requested_port,
        remembered_port=remembered_port,
    )
    service_log_path = _resolve_service_log_path(repository_root)
    service_log_handle = _open_service_log(repository_root)
    try:
        service_process_id = _spawn_server_process(
            repository_root=repository_root,
            port=selected_port,
            service_log_handle=service_log_handle,
            launch_request=launch_request,
        )
        is_ready = _wait_until_ready(port=selected_port, service_process_id=service_process_id)
    finally:
        service_log_handle.close()

    if not is_ready:
        # 起不来的实例不能留成孤儿：超过时限仍未就绪时主动收掉这一次拉起的进程。
        if _is_process_alive(service_process_id):
            os.kill(service_process_id, signal.SIGTERM)
        raise ViewerLaunchError(
            f"查看器服务在 {_READY_TIMEOUT_SECONDS:.0f} 秒内未就绪"
            f"（pid {service_process_id}，端口 {selected_port}）。"
            f"服务日志：{service_log_path}"
        )

    instance.write_instance_record(
        instance.ViewInstanceRecord(
            process_id=service_process_id,
            port=selected_port,
            repository_root=repository_root,
            started_at_iso=time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            git_available=launch_request.git_available,
        )
    )
    return _open_viewer_in_browser(
        _build_viewer_url(port=selected_port, launch_request=launch_request),
        report=f"已启动查看器实例（pid {service_process_id}，端口 {selected_port}）",
        no_open=launch_request.no_open,
    )


def _open_resident_instance(
    instance_record: instance.ViewInstanceRecord,
    launch_request: LaunchRequest,
) -> int:
    """复用既有实例：拼 URL 直接打开，不重启进程。

    Args:
        instance_record (instance.ViewInstanceRecord): 命中的登记记录。
        launch_request (LaunchRequest): 本次调用的解析结果。

    Returns:
        int: 进程退出码。
    """
    return _open_viewer_in_browser(
        _build_viewer_url(port=instance_record.port, launch_request=launch_request),
        report=f"复用既有实例（pid {instance_record.process_id}，端口 {instance_record.port}）",
        no_open=launch_request.no_open,
    )


def _stop_resident_instance(repository_root: Path) -> int:
    """回收本仓库的常驻实例：读登记 → 终止进程 → 清理登记。

    回收不经过任何 HTTP 写路由——服务端保持严格只读。

    Args:
        repository_root (Path): 仓库根绝对路径。

    Returns:
        int: 进程退出码，回收本身始终视为成功。
    """
    instance_record = instance.read_instance_record(repository_root)
    if instance_record is None:
        print("没有登记在案的查看器实例，无需回收。")
        return 0

    if _is_process_alive(instance_record.process_id):
        os.kill(instance_record.process_id, signal.SIGTERM)
        is_port_closed = _wait_until_port_is_closed(instance_record.port)
        print(
            f"已停止查看器实例（pid {instance_record.process_id}，端口 {instance_record.port}）。"
        )
        if not is_port_closed:
            print(
                f"警告：端口 {instance_record.port} 仍在监听，请手工检查该进程。",
                file=sys.stderr,
            )
    else:
        print(f"登记项已陈旧（pid {instance_record.process_id} 已退出），只清理登记。")

    instance.clear_instance_record(repository_root, expected_process_id=instance_record.process_id)
    return 0


def _wait_until_port_is_closed(port: int) -> bool:
    """等待端口停止监听。

    Args:
        port (int): 端口号。

    Returns:
        bool: 在超时前不再被监听时为 ``True``。
    """
    deadline_monotonic = time.monotonic() + _STOP_TIMEOUT_SECONDS
    while time.monotonic() < deadline_monotonic:
        if not _is_port_connectable(port):
            return True
        time.sleep(_STOP_POLL_INTERVAL_SECONDS)
    return False


def _open_service_log(repository_root: Path) -> TextIO:
    """以追加方式打开服务日志，交给子进程当标准输出与标准错误。

    Args:
        repository_root (Path): 仓库根绝对路径。

    Returns:
        TextIO: 已打开且可写文本的日志句柄，调用方负责关闭。
    """
    service_log_path = _resolve_service_log_path(repository_root)
    service_log_path.parent.mkdir(parents=True, exist_ok=True)
    return service_log_path.open("a", encoding="utf-8")


def _resolve_service_log_path(repository_root: Path) -> Path:
    """给出日志路径；全局调用写到用户缓存，项目内调用沿用仓库 `logs/`。

    Args:
        repository_root (Path): 查看器根目录。

    Returns:
        Path: 日志文件路径。
    """
    runtime_directory = os.environ.get(instance.RUNTIME_DIRECTORY_ENVIRONMENT_VARIABLE)
    if runtime_directory:
        return Path(runtime_directory) / "logs" / SERVICE_LOG_RELATIVE_PATH.name
    return repository_root / SERVICE_LOG_RELATIVE_PATH


def _spawn_server_process(
    *,
    repository_root: Path,
    port: int,
    service_log_handle: TextIO,
    launch_request: LaunchRequest,
) -> int:
    """以新会话拉起服务进程。

    新会话让服务脱离当前终端的进程组：关掉终端或按下 Ctrl-C 都不会顺手带走常驻实例，
    回收只走空闲时限或 ``--stop`` 这两条明确路径。Windows 为服务分配独立进程组和
    无窗口的控制台，后续 Git 命令可以继承该控制台。

    Args:
        repository_root (Path): 仓库根绝对路径。
        port (int): 监听端口。
        service_log_handle (TextIO): 子进程标准输出与标准错误的目标。
        launch_request (LaunchRequest): 本次调用的空闲时限与 Git 范围。

    Returns:
        int: 服务进程号。
    """
    import subprocess

    server_script_path = Path(__file__).resolve().parent / "server.py"
    server_arguments = [
        sys.executable,
        str(server_script_path),
        "--repo-root",
        str(repository_root),
        "--port",
        str(port),
        "--idle-timeout",
        str(launch_request.idle_timeout_seconds),
    ]
    if not launch_request.git_available:
        server_arguments.append("--files-only")
    server_environment = os.environ.copy()
    server_environment.pop(instance.GIT_PREFIX_ENVIRONMENT_VARIABLE, None)
    if launch_request.git_prefix:
        server_environment[instance.GIT_PREFIX_ENVIRONMENT_VARIABLE] = (
            f"{launch_request.git_prefix.rstrip('/')}/"
        )
    windows_creation_flags = 0
    if sys.platform == "win32":
        windows_creation_flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
        # 与 CPython multiprocessing.popen_spawn_win32 相同：直接启动解释器，
        # 使登记 PID 与服务端清理登记时的 os.getpid() 一致，同时保留虚拟环境。
        if os.path.normcase(sys.executable) != os.path.normcase(sys._base_executable):
            server_arguments[0] = sys._base_executable
            server_environment["__PYVENV_LAUNCHER__"] = sys.executable
    service_process = subprocess.Popen(
        server_arguments,
        stdin=subprocess.DEVNULL,
        stdout=service_log_handle,
        stderr=service_log_handle,
        start_new_session=sys.platform != "win32",
        creationflags=windows_creation_flags,
        close_fds=True,
        env=server_environment,
    )
    return service_process.pid


def _wait_until_ready(*, port: int, service_process_id: int) -> bool:
    """轮询首个健康读取接口直到成功，不使用固定 ``sleep``。

    Args:
        port (int): 服务端口。
        service_process_id (int): 服务进程号。

    Returns:
        bool: 在超时前拿到成功应答时为 ``True``。
    """
    deadline_monotonic = time.monotonic() + _READY_TIMEOUT_SECONDS
    while time.monotonic() < deadline_monotonic:
        if not _is_process_alive(service_process_id):
            return False
        if _probe_info_endpoint(port):
            return True
        time.sleep(_READY_POLL_INTERVAL_SECONDS)
    return False


def _probe_info_endpoint(port: int) -> bool:
    """请求一次 ``/api/info``，成功即认为服务已就绪。

    Args:
        port (int): 服务端口。

    Returns:
        bool: 应答状态码为 200 时为 ``True``。
    """
    import http.client

    connection = http.client.HTTPConnection(
        instance.LOOPBACK_HOST, port, timeout=_REQUEST_TIMEOUT_SECONDS
    )
    try:
        connection.request("GET", "/api/info")
        response = connection.getresponse()
        response.read()
        return response.status == 200
    except OSError:
        return False
    finally:
        connection.close()


def _build_viewer_url(*, port: int, launch_request: LaunchRequest) -> str:
    """拼出界面 URL，把本次调用的初始视图与一个或多个直达路径带过去。

    改动视图的分区（已暂存 / 未暂存 / 未跟踪）不由命令行指定：界面一律三段全列，直达路径
    的归属在列表加载完之后解析（见 ``assets/viewer.js`` 的 ``resolveSectionForPath``）。
    文件视图允许重复 ``path`` 查询参数，供查看器初始化多个文件标签。

    Args:
        port (int): 服务端口。
        launch_request (LaunchRequest): 本次调用的解析结果。

    Returns:
        str: 指向本机回环实例的 URL。
    """
    query_fields = [("view", launch_request.view)]
    if launch_request.commit:
        query_fields.append(("commit", launch_request.commit))
    query_fields.extend(
        ("path", requested_path) for requested_path in launch_request.requested_paths
    )
    viewer_url = f"http://{instance.LOOPBACK_HOST}:{port}/?{urlencode(query_fields)}"
    if not launch_request.interactive:
        return viewer_url
    entry = _preview_entry(port, launch_request.requested_paths[0])
    return entry if launch_request.fullscreen else f"{viewer_url}#interactive={entry}"


def _preview_entry(port: int, path: str) -> str:
    """向本机实例领取入口，旧实例不支持时给出恢复方法。"""
    import http.client
    import json

    connection = http.client.HTTPConnection(
        instance.LOOPBACK_HOST, port, timeout=_REQUEST_TIMEOUT_SECONDS
    )
    try:
        connection.request(
            "GET",
            "/api/interactive?" + urlencode({"path": path}),
            headers={"X-ZView-Preview": "interactive"},
        )
        response = connection.getresponse()
        if response.status == 404:
            raise ViewerLaunchError("当前实例不支持交互预览，请加 --no-reuse 重试。")
        payload = json.loads(response.read())
        if response.status != 200:
            raise ViewerLaunchError(payload["error"])
        return payload["url"]
    except (OSError, http.client.HTTPException, KeyError, ValueError) as error:
        raise ViewerLaunchError("无法获取交互预览入口。") from error
    finally:
        connection.close()


def _open_viewer_in_browser(url: str, *, report: str, no_open: bool) -> int:
    """打印实例信息与 URL，并按需把 URL 交给系统默认浏览器。

    Args:
        url (str): 界面 URL。
        report (str): 一行实例说明，供人与证据读取进程号与端口。
        no_open (bool): 只打印不打开。

    Returns:
        int: 进程退出码。
    """
    print(f"{report}\n打开：{url}")
    if not no_open:
        import projects

        # 交互入口包含临时路径，不能经普通文件标签交接丢失模式或转发到其他项目。
        if "#interactive=" in url or "/preview/" in url:
            _hand_off_url_to_system_opener(url)
            return 0
        accepted_request = projects.hand_off(url)
        if accepted_request:
            print("已有查看器标签页已接收请求。")
            if sys.platform == "darwin":
                _activate_mac_browser(*accepted_request)
        else:
            _hand_off_url_to_system_opener(url)
    return 0


def _activate_mac_browser(tab_id: str, request_id: str) -> None:
    """在系统默认浏览器中选中接收请求的标签页。"""
    import subprocess

    # 页面导航前后分别用标签页标识和请求标识匹配，避免选中同项目的其他副本。
    activation_script = """
        function run([tabId, requestId]) {
            ObjC.import("AppKit");
            const workspace = $.NSWorkspace.sharedWorkspace;
            const handler = workspace.URLForApplicationToOpenURL($.NSURL.URLWithString("http://127.0.0.1/"));
            const bundleId = $.NSBundle.bundleWithURL(handler).bundleIdentifier;
            const running = $.NSRunningApplication
                .runningApplicationsWithBundleIdentifier(bundleId);
            if (!running.count) return;

            const browser = Application(ObjC.unwrap(bundleId));
            try {
                for (const browserWindow of browser.windows()) {
                    const tabUrls = browserWindow.tabs.url();
                    const index = tabUrls.findIndex(url => {
                        if (!/^http:\\/\\/127[.]0[.]0[.]1:[0-9]+\\/\\?/.test(url)) return false;
                        const params = url.split("#", 1)[0].split("?")[1].split("&");
                        return params.includes("zview-tab=" + tabId)
                            || (requestId && params.includes("zview-request=" + requestId));
                    });
                    if (index < 0) continue;
                    if (ObjC.unwrap(bundleId) === "com.apple.Safari") {
                        if (browserWindow.miniaturized()) browserWindow.miniaturized = false;
                        browserWindow.currentTab = browserWindow.tabs[index];
                    } else {
                        if (browserWindow.minimized()) browserWindow.minimized = false;
                        browserWindow.activeTabIndex = index + 1;
                    }
                    browserWindow.index = 1;
                    break;
                }
            } catch (error) {
                // 浏览器不支持脚本控制或 macOS 未授权时，仍可激活应用。
            }
            running.objectAtIndex(0).activateWithOptions($.NSApplicationActivateIgnoringOtherApps);
        }
    """
    subprocess.Popen(
        ["/usr/bin/osascript", "-l", "JavaScript", "-e", activation_script, tab_id, request_id],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        start_new_session=True,
    )


def _hand_off_url_to_system_opener(url: str) -> None:
    """把 URL 递给系统打开器后立即返回，不等它跑完。

    刻意不用 ``webbrowser.open_new_tab``：CPython 3.13 的 macOS 实现走 ``osascript``
    并同步等它退出，本机实测阻塞 400–700ms。``just view`` 的复用命中路径总共只有
    150ms 预算，等一个与自己无关的 AppleScript 进程退出会把「秒开」直接吃掉。这里
    只做「把 URL 交给系统打开器」这一件事，各平台选的打开器与 ``webbrowser`` 一致。

    Args:
        url (str): 界面 URL。
    """
    if sys.platform == "win32":
        # Windows 上的系统关联打开器，等价于在资源管理器里双击该 URL。
        os.startfile(url)  # noqa: S606
        return

    import subprocess

    opener_command = ["open", url] if sys.platform == "darwin" else ["xdg-open", url]
    subprocess.Popen(
        opener_command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


if __name__ == "__main__":
    sys.exit(main())
