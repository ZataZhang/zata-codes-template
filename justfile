# ───────────────────────────────────────────────────────────────────────────────
# justfile — project-private recipes.
#
# Shared recipes live in `justfile.shared` and are kept in sync with the
# upstream template repository via `just sync-template`. Add project-specific
# commands below; same-name recipes here intentionally override shared ones.
# ───────────────────────────────────────────────────────────────────────────────

set allow-duplicate-recipes

# `just test`（local 档）附加的 pytest 参数：`--core-tier` 只跑 tests/core_set.txt
# 名单 ∪ 改动与映射到的测试 ∪ core 标记，并收窄并行度。必须在 justfile 根部 export：
# 来自 import 的 justfile.shared 读不到 .env，而 root 的 export 可以穿透到被导入 recipe。
# 移出本地档 ≠ 关掉不测：交付前跑 `just test all`，CI 每次都跑全量。名单腐烂没有自动
# 告警，发现 `just test` 超 30s 时执行 `just test-core-refresh` 重算。规则正文见
# docs/ai-standards/testing.md 的「本地核心档」。
export JUST_LOCAL_TEST_FLAGS := "--no-header -p no:cacheprovider --core-tier -n4"

import 'justfile.shared'

# 仅供模板仓库本机使用；根目录 justfile 不会被 `just sync-template` 同步，
# `scripts/shared/view/` 也已从同步面摘出（派生项目用全局 `zview`，不再各带一份）。
_view_python := if os_family() == "windows" { justfile_directory() / ".venv/Scripts/python.exe" } else { justfile_directory() / ".venv/bin/python" }

[positional-arguments]
view *args:
    exec {{ if path_exists(_view_python) == "true" { quote(_view_python) } else { "uv run --no-sync python" } }} -X utf8 -S {{quote(justfile_directory() / "scripts/shared/view/launch.py")}} "$@"

# Install the global `zview` command in ~/.local/bin.
view-install:
    uv run --no-sync python -X utf8 {{quote(justfile_directory() / "scripts/shared/view/install_global.py")}}

# 打开查看器的改动视图；与默认的 `just view` 等价。
[positional-arguments]
diff *args:
    exec just view --diff "$@"

# Default recipe (runs when you type `just`)
default: _check-completion
    @just --list

# Run the development entrypoint
# Usage:
#   just run                        # start backend + admin frontend + public frontend
#   just run backend                # start backend only
#   just run frontend               # start admin frontend only
#   just run frontend-public        # start public frontend only
#   just run docker                 # start with Docker Compose (one-click deploy)
#   just run backend_port=8010 frontend_admin_port=13173 frontend_public_port=3001
#   just run all frontend_public_cmd="pnpm dev"
run arg1="" arg2="" arg3="" arg4="" arg5="" arg6="" arg7="" arg8="" arg9="": _check-completion
    #!/usr/bin/env bash
    set -euo pipefail
    # 启用作业控制：每个 `run_* &` 后台服务会成为独立进程组的组长，
    # 因此 $! 既是子进程 PID 也是其 PGID。cleanup_processes 据此对整组
    # 发信号，可终止 uv run -> uvicorn、pnpm -> vite/next 等孙进程，
    # 避免它们被 reparent 到 launchd 成为残留孤儿进程。
    set -m

    # 进程数上限守护，兜住构建工具 fork 失控（背景与开关见脚本内注释）
    process_guard_script="{{justfile_directory()}}/scripts/shared/just/process_guard.sh"
    if [ -f "$process_guard_script" ]; then
        source "$process_guard_script"
        apply_process_limit_guard
    fi

    target="all"
    frontend_dir="frontend-admin"
    frontend_public_dir="frontend-public"
    backend_port=""
    frontend_admin_port=""
    frontend_public_port=""
    backend_cmd="uv run python -m backend.main"
    frontend_cmd="pnpm dev"
    frontend_public_cmd="pnpm dev"
    backend_pid=""
    frontend_pid=""
    frontend_public_pid=""
    frontend_deps_checked="false"
    run_state_file="{{justfile_directory()}}/.env.run-state"
    positional_index=0

    parse_run_arg() {
        cli_arg="$1"
        if [ -z "$cli_arg" ]; then
            return 0
        fi

        case "$cli_arg" in
            -h|--help)
                echo "Usage: just run [backend|frontend|frontend-public|all|docker] [OPTIONS]"
                echo ""
                echo "Targets:"
                echo "  backend              Start backend only"
                echo "  frontend             Start admin frontend only"
                echo "  frontend-public      Start public frontend only"
                echo "  all                  Start backend + admin frontend + public frontend (default)"
                echo "  docker               Start with Docker Compose"
                echo ""
                echo "Options:"
                echo "  backend_port=<port>          Fallback without run-state: 8000"
                echo "  frontend_admin_port=<port>   Fallback without run-state: 5173"
                echo "  frontend_public_port=<port>  Fallback without run-state: 3000"
                echo "  backend_cmd=<cmd>            Default: uv run python -m backend.main"
                echo "  frontend_cmd=<cmd>           Default: pnpm dev"
                echo "  frontend_public_cmd=<cmd>    Default: pnpm dev"
                echo "  frontend_dir=<path>          Default: frontend-admin"
                echo "  frontend_public_dir=<path>   Default: frontend-public"
                exit 0
                ;;
            target=*)
                target="${cli_arg#target=}"
                ;;
            frontend_dir=*)
                frontend_dir="${cli_arg#frontend_dir=}"
                ;;
            frontend_public_dir=*)
                frontend_public_dir="${cli_arg#frontend_public_dir=}"
                ;;
            backend_port=*)
                backend_port="${cli_arg#backend_port=}"
                ;;
            frontend_admin_port=*)
                frontend_admin_port="${cli_arg#frontend_admin_port=}"
                ;;
            frontend_public_port=*)
                frontend_public_port="${cli_arg#frontend_public_port=}"
                ;;
            backend_cmd=*)
                backend_cmd="${cli_arg#backend_cmd=}"
                ;;
            frontend_cmd=*)
                frontend_cmd="${cli_arg#frontend_cmd=}"
                ;;
            frontend_public_cmd=*)
                frontend_public_cmd="${cli_arg#frontend_public_cmd=}"
                ;;
            *)
                case "$positional_index" in
                    0)
                        target="$cli_arg"
                        ;;
                    1)
                        frontend_dir="$cli_arg"
                        ;;
                    2)
                        backend_cmd="$cli_arg"
                        ;;
                    3)
                        frontend_cmd="$cli_arg"
                        ;;
                    *)
                        echo "ERROR: Unexpected run argument: $cli_arg"
                        echo "Usage: just run [backend|frontend|frontend-public|all|docker] [backend_port=<port>] [frontend_admin_port=<port>] [frontend_public_port=<port>]"
                        exit 1
                        ;;
                esac
                positional_index=$((positional_index + 1))
                ;;
        esac
    }

    for cli_arg in {{quote(arg1)}} {{quote(arg2)}} {{quote(arg3)}} {{quote(arg4)}} {{quote(arg5)}} {{quote(arg6)}} {{quote(arg7)}} {{quote(arg8)}} {{quote(arg9)}}; do
        parse_run_arg "$cli_arg"
    done

    load_run_ports() {
        if [ -f "$run_state_file" ]; then
            # shellcheck disable=SC1090
            source "$run_state_file"
        fi

        backend_port="${backend_port:-${BACKEND_PORT:-8000}}"
        frontend_admin_port="${frontend_admin_port:-${FRONTEND_ADMIN_PORT:-5173}}"
        frontend_public_port="${frontend_public_port:-${FRONTEND_PUBLIC_PORT:-3000}}"
    }

    # 记录「本仓库 .env.local 指向的数据库名」，供 tests/conftest.py 的外部写者
    # 守卫判断端口监听者是否真的在用同一个库——避免 worktree 与主仓端口撞车时
    # 把别处进程的监听误判成「共用本库的 dev server」。见
    # docs/ai-standards/testing.md 的「与 dev server 共用数据库」。
    resolve_run_database_name() {
        local run_database_line=""
        if [ -f .env.local ]; then
            run_database_line="$(grep -E '^(export[[:space:]]+)?DATABASE_URL=' .env.local | head -1 || true)"
        fi
        local run_database_url="${run_database_line#*=}"
        run_database_url="${run_database_url##*/}"
        printf '%s' "${run_database_url%%\?*}"
    }

    save_run_ports() {
        mkdir -p "$(dirname "$run_state_file")"
        {
            printf 'BACKEND_PORT=%s\n' "$backend_port"
            printf 'FRONTEND_ADMIN_PORT=%s\n' "$frontend_admin_port"
            printf 'FRONTEND_PUBLIC_PORT=%s\n' "$frontend_public_port"
            printf 'DATABASE_NAME=%s\n' "$(resolve_run_database_name)"
        } > "$run_state_file"
    }

    check_port() {
        port_label="$1"
        port_value="$2"
        # Use `ps -o comm=` to resolve the full (untruncated) command name;
        # lsof's COMMAND column is truncated to ~9 chars and would miss names
        # like `com.docker.proxy`.
        listening_pids="$(lsof -nP -iTCP:"$port_value" -sTCP:LISTEN -t 2>/dev/null || true)"
        [ -z "$listening_pids" ] && return 0

        conflict_details=()
        for port_pid in $listening_pids; do
            full_command_name="$(ps -p "$port_pid" -o comm= 2>/dev/null || echo "<exited>")"
            conflict_details+=("  - pid=$port_pid command=$full_command_name")
        done

        {
            echo ""
            echo "⚠️  $port_label port $port_value is already in use:"
            printf '%s\n' "${conflict_details[@]}"
            echo ""
            echo "   You can switch to a different port:"
            echo "      just run backend_port=8010 frontend_admin_port=13173"
            echo ""
            echo "   Or stop the existing process:"
            echo "      just down backend_port=$backend_port frontend_admin_port=$frontend_admin_port"
            echo ""
            echo "   For Docker containers, use: just down docker"
            echo ""
        } >&2
        exit 1
    }

    run_backend() {
        check_port "Backend" "$backend_port"
        echo "Starting backend on port $backend_port: $backend_cmd"
        PORT="$backend_port" uv run python "{{justfile_directory()}}/scripts/dev/run_backend.py" "$backend_cmd"
    }

    ensure_frontend_deps() {
        target_dir="$1"
        if [ "$frontend_deps_checked" = "true" ]; then
            return 0
        fi

        if ! command -v pnpm >/dev/null 2>&1; then
            echo "ERROR: pnpm is required to install frontend dependencies but was not found."
            echo "   Install it first, for example: npm install -g pnpm"
            echo "   Or install the frontend dependencies manually before running 'just run'."
            exit 1
        fi

        # 项目根存在 pnpm-workspace.yaml 时，把 frontend-admin / frontend-public
        # 当作 pnpm workspace 的成员统一安装，避免在每个子目录里重复 install
        # 且子目录里 pnpm 11 会自动创建带 allowBuilds 占位的 pnpm-workspace.yaml
        # 覆盖根配置。
        workspace_root="{{justfile_directory()}}"
        if [ -f "$workspace_root/pnpm-workspace.yaml" ]; then
            echo "Checking pnpm workspace dependencies at $workspace_root..."
            (
                cd "$workspace_root"
                CI=true pnpm install --frozen-lockfile --prefer-offline
            )
            frontend_deps_checked="true"
            return 0
        fi

        echo "Checking pnpm dependencies in $target_dir..."
        (
            cd "$target_dir"
            CI=true pnpm install --frozen-lockfile --prefer-offline
        )
    }

    run_frontend() {
        if [ ! -d "$frontend_dir" ]; then
            echo "ERROR: Admin frontend directory not found: $frontend_dir"
            echo "   Override it with: just run frontend frontend_dir=<path>"
            exit 1
        fi

        if [ ! -f "$frontend_dir/package.json" ]; then
            echo "ERROR: package.json not found in admin frontend directory: $frontend_dir"
            echo "   Override the directory or command, for example:"
            echo "   just run frontend frontend_dir=<path> frontend_cmd='pnpm dev'"
            exit 1
        fi

        check_port "Admin Frontend" "$frontend_admin_port"
        echo "Starting admin frontend in $frontend_dir on port $frontend_admin_port: $frontend_cmd"
        (
            cd "$frontend_dir"
            BACKEND_PORT="$backend_port" FRONTEND_ADMIN_PORT="$frontend_admin_port" bash -lc "$frontend_cmd"
        )
    }

    run_frontend_public() {
        if [ ! -d "$frontend_public_dir" ]; then
            echo "ERROR: Public frontend directory not found: $frontend_public_dir"
            echo "   Override it with: just run frontend-public frontend_public_dir=<path>"
            exit 1
        fi

        if [ ! -f "$frontend_public_dir/package.json" ]; then
            echo "ERROR: package.json not found in public frontend directory: $frontend_public_dir"
            echo "   Override the directory or command, for example:"
            echo "   just run frontend-public frontend_public_dir=<path> frontend_public_cmd='pnpm dev'"
            exit 1
        fi

        check_port "Public Frontend" "$frontend_public_port"
        echo "Starting public frontend in $frontend_public_dir on port $frontend_public_port: $frontend_public_cmd"
        (
            cd "$frontend_public_dir"
            PORT="$frontend_public_port" BACKEND_PORT="$backend_port" BACKEND_URL="http://localhost:$backend_port" bash -lc "$frontend_public_cmd"
        )
    }

    # 对单个服务的整棵进程树发信号。set -m 下 $! == PGID，对负 PID 发信号
    # 即对整个进程组发信号，可杀掉该服务的全部孙进程（uv run -> uvicorn、
    # pnpm -> vite/next 等）。即使该服务的子 shell 已死、孙进程仍以原 PGID
    # 残留为孤儿，只要组内还有成员，`kill -0 -- -$pid` 仍会成功并一并清理。
    # 若 set -m 因故未生效（无独立进程组），组不存在，退化为只杀该 PID，
    # 绝不会误伤 just 自身所在的父进程组。
    kill_tree() {
        local tree_pid="$1"
        local tree_sig="${2:-TERM}"
        [ -n "$tree_pid" ] || return 0
        if kill -0 -- -"$tree_pid" 2>/dev/null; then
            kill -"$tree_sig" -- -"$tree_pid" 2>/dev/null || true
        else
            kill -"$tree_sig" "$tree_pid" 2>/dev/null || true
        fi
    }

    cleanup_processes() {
        # 先 SIGTERM 整组，给服务 graceful shutdown 的机会
        for process_pid in "$backend_pid" "$frontend_pid" "$frontend_public_pid"; do
            kill_tree "$process_pid" TERM
        done
        # 留一点时间再对仍存活的组补 SIGKILL，确保孙进程不残留
        sleep 0.5
        for process_pid in "$backend_pid" "$frontend_pid" "$frontend_public_pid"; do
            kill_tree "$process_pid" KILL
        done
        wait 2>/dev/null || true
    }

    wait_for_first_exit() {
        while true; do
            if [ -n "$backend_pid" ] && ! kill -0 "$backend_pid" 2>/dev/null; then
                wait "$backend_pid"
                return $?
            fi

            if [ -n "$frontend_pid" ] && ! kill -0 "$frontend_pid" 2>/dev/null; then
                wait "$frontend_pid"
                return $?
            fi

            if [ -n "$frontend_public_pid" ] && ! kill -0 "$frontend_public_pid" 2>/dev/null; then
                wait "$frontend_public_pid"
                return $?
            fi

            sleep 1
        done
    }

    load_run_ports
    save_run_ports
    echo "Saved run ports to $run_state_file"

    case "$target" in
        backend)
            run_backend
            ;;
        frontend)
            ensure_frontend_deps "$frontend_dir"
            run_frontend
            ;;
        frontend-public)
            ensure_frontend_deps "$frontend_public_dir"
            run_frontend_public
            ;;
        all)
            trap cleanup_processes EXIT INT TERM
            # 依赖预检必须在服务进入后台进程组前完成。否则 pnpm 发现旧的
            # node_modules 元数据时可能隐式安装，并因无法读取 TTY 而暂停。
            ensure_frontend_deps "$frontend_dir"
            ensure_frontend_deps "$frontend_public_dir"
            run_backend &
            backend_pid=$!
            run_frontend &
            frontend_pid=$!
            run_frontend_public &
            frontend_public_pid=$!
            wait_for_first_exit
            ;;
        docker)
            echo "Starting services with Docker Compose..."
            if [ ! -f ".env.local" ]; then
                echo ".env.local is required for 'just run docker'. Copy .env.example to"
                echo ".env.local and set your own service addresses (DATABASE_URL, S3_*, ...)."
                exit 1
            fi

            # Inject a build-time apt proxy so deb.debian.org is reachable
            # inside the build container when the host network cannot reach it
            # directly (e.g. GFW).
            #
            # Why we do NOT re-use the host shell's $http_proxy: inside the
            # build container 127.0.0.1 refers to the container itself, not the
            # host, so a host-side value like http://127.0.0.1:7897 is
            # useless (and even causes Connection refused). We always default
            # to host.docker.internal which Docker Desktop resolves to the host
            # loopback. Override via APT_PROXY=http://host:port for any other
            # proxy setup.
            apt_proxy_url="${APT_PROXY:-http://host.docker.internal:7897}"
            echo "Docker build will use APT_PROXY=${apt_proxy_url}"

            export APT_PROXY="$apt_proxy_url"
            export HTTP_PROXY="$apt_proxy_url"
            export HTTPS_PROXY="$apt_proxy_url"

            # Containers cannot reach the host via localhost/127.0.0.1; only the
            # backend-facing DATABASE_URL / S3_ENDPOINT need host.docker.internal.
            # Generate .env.local.docker from .env.local on first run, then keep
            # the generated file so users can tweak it manually without being overwritten.
            compose_env_file=".env.local.docker"
            if [ -f "$compose_env_file" ]; then
                echo "Using existing $compose_env_file (delete it to regenerate from .env.local)"
            else
                sed -E \
                    -e '/^(DATABASE_URL|S3_ENDPOINT)=/ s#(@|//)(localhost|127\.0\.0\.1)#\1host.docker.internal#g' \
                    .env.local > "$compose_env_file"
                echo "Generated $compose_env_file from .env.local (localhost -> host.docker.internal for DATABASE_URL/S3_ENDPOINT)"
            fi
            # Layer env like settings.py: load .env first, then .env.local.docker overrides it.
            env_file_args=()
            [ -f ".env" ] && env_file_args+=(--env-file .env)
            env_file_args+=(--env-file "$compose_env_file")
            # Keep host-side Compose bindings aligned with the same ports used
            # by the non-Docker run targets. This file is intentionally last so
            # its generated runtime values win over project configuration.
            env_file_args+=(--env-file "$run_state_file")
            BACKEND_PORT="$backend_port" \
                FRONTEND_ADMIN_PORT="$frontend_admin_port" \
                FRONTEND_PUBLIC_PORT="$frontend_public_port" \
                COMPOSE_LOCAL_ENV_FILE="$compose_env_file" \
                docker compose "${env_file_args[@]}" build \
                    --build-arg "APT_PROXY=${APT_PROXY}" \
                    --build-arg "HTTP_PROXY=${HTTP_PROXY}" \
                    --build-arg "HTTPS_PROXY=${HTTPS_PROXY}"
            # `docker compose up` does not accept --env (that is `run`'s flag).
            # Compose auto-injects the calling shell's HTTP_PROXY / HTTPS_PROXY
            # into every container unless the service explicitly sets them in
            # its environment: block, so the same proxy reaches uv / curl at
            # container runtime without rebuilding.
            BACKEND_PORT="$backend_port" \
                FRONTEND_ADMIN_PORT="$frontend_admin_port" \
                FRONTEND_PUBLIC_PORT="$frontend_public_port" \
                COMPOSE_LOCAL_ENV_FILE="$compose_env_file" \
                docker compose "${env_file_args[@]}" up
            ;;
        *)
            echo "ERROR: Unknown run target: $target"
            echo "Usage: just run [backend|frontend|frontend-public|all|docker]"
            exit 1
            ;;
    esac

# Stop local development services by remembered or provided ports.
# Usage:
#   just down
#   just down backend
#   just down frontend
#   just down frontend-public
#   just down backend_port=8010 frontend_admin_port=13173 frontend_public_port=3001
#   just down docker
down arg1="" arg2="" arg3="" arg4="" arg5="": _check-completion
    #!/usr/bin/env bash
    set -euo pipefail

    target="all"
    backend_port=""
    frontend_admin_port=""
    frontend_public_port=""
    run_state_file="{{justfile_directory()}}/.env.run-state"
    positional_index=0

    parse_down_arg() {
        cli_arg="$1"
        if [ -z "$cli_arg" ]; then
            return 0
        fi

        case "$cli_arg" in
            -h|--help)
                echo "Usage: just down [backend|frontend|frontend-public|all|docker] [OPTIONS]"
                echo ""
                echo "Targets:"
                echo "  backend              Stop backend only"
                echo "  frontend             Stop admin frontend only"
                echo "  frontend-public      Stop public frontend only"
                echo "  all                  Stop all local services (default)"
                echo "  docker               Stop Docker Compose services"
                echo ""
                echo "Options:"
                echo "  backend_port=<port>          Fallback without run-state: 8000"
                echo "  frontend_admin_port=<port>   Fallback without run-state: 5173"
                echo "  frontend_public_port=<port>  Fallback without run-state: 3000"
                exit 0
                ;;
            target=*)
                target="${cli_arg#target=}"
                ;;
            backend_port=*)
                backend_port="${cli_arg#backend_port=}"
                ;;
            frontend_admin_port=*)
                frontend_admin_port="${cli_arg#frontend_admin_port=}"
                ;;
            frontend_public_port=*)
                frontend_public_port="${cli_arg#frontend_public_port=}"
                ;;
            *)
                if [ "$positional_index" -eq 0 ]; then
                    target="$cli_arg"
                    positional_index=1
                else
                    echo "ERROR: Unexpected down argument: $cli_arg"
                    echo "Usage: just down [backend|frontend|frontend-public|all|docker] [backend_port=<port>] [frontend_admin_port=<port>] [frontend_public_port=<port>]"
                    exit 1
                fi
                ;;
        esac
    }

    for cli_arg in {{quote(arg1)}} {{quote(arg2)}} {{quote(arg3)}} {{quote(arg4)}} {{quote(arg5)}}; do
        parse_down_arg "$cli_arg"
    done

    load_run_ports() {
        if [ -f "$run_state_file" ]; then
            # shellcheck disable=SC1090
            source "$run_state_file"
        fi

        backend_port="${backend_port:-${BACKEND_PORT:-8000}}"
        frontend_admin_port="${frontend_admin_port:-${FRONTEND_ADMIN_PORT:-5173}}"
        frontend_public_port="${frontend_public_port:-${FRONTEND_PUBLIC_PORT:-3000}}"
    }

    # Filter Docker-related PIDs from a port's listener list. Uses both the
    # command name and the full argument string so app-bundled binaries like
    # `/Applications/Docker.app/.../com.docker.backend` are reliably detected.
    filter_non_docker_pids() {
        port_value="$1"
        filtered_pids=""
        while read -r port_pid; do
            [ -n "$port_pid" ] || continue
            process_info="$(ps -p "$port_pid" -o comm=,args= 2>/dev/null || true)"
            case "$process_info" in
                *com.docker*|*Docker.app*|*docker*vpnkit*|*docker*hyperkit*) ;;
                *) filtered_pids="$filtered_pids $port_pid" ;;
            esac
        done < <(lsof -nP -iTCP:"$port_value" -sTCP:LISTEN -t 2>/dev/null || true)
        if [ -z "$filtered_pids" ]; then
            return 0
        fi
        echo "$filtered_pids" | tr ' ' '\n' | grep -v '^$' | sort -u
    }

    list_docker_pids() {
        port_value="$1"
        while read -r port_pid; do
            [ -n "$port_pid" ] || continue
            process_info="$(ps -p "$port_pid" -o comm=,args= 2>/dev/null || true)"
            case "$process_info" in
                *com.docker*|*Docker.app*|*docker*vpnkit*|*docker*hyperkit*)
                    echo "  - pid=$port_pid command=$process_info"
                    ;;
            esac
        done < <(lsof -nP -iTCP:"$port_value" -sTCP:LISTEN -t 2>/dev/null || true)
    }

    stop_port() {
        port_label="$1"
        port_value="$2"
        process_ids="$(filter_non_docker_pids "$port_value")"
        docker_pids_info="$(list_docker_pids "$port_value")"

        if [ -n "$docker_pids_info" ]; then
            echo "Skipping Docker-related process(es) on $port_label port $port_value;"
            echo "terminate them manually if you really want this port free:"
            printf '%s\n' "$docker_pids_info"
        fi

        if [ -z "$process_ids" ]; then
            if [ -z "$docker_pids_info" ]; then
                echo "No $port_label process listening on port $port_value"
            fi
            return 0
        fi

        echo "Stopping $port_label process(es) on port $port_value: $process_ids"
        kill $process_ids 2>/dev/null || true
        sleep 1

        remaining_process_ids="$(filter_non_docker_pids "$port_value")"
        if [ -n "$remaining_process_ids" ]; then
            echo "Force stopping $port_label process(es) on port $port_value: $remaining_process_ids"
            kill -9 $remaining_process_ids 2>/dev/null || true
        fi
    }

    load_run_ports

    case "$target" in
        backend)
            stop_port backend "$backend_port"
            ;;
        frontend)
            stop_port "admin frontend" "$frontend_admin_port"
            ;;
        frontend-public)
            stop_port "public frontend" "$frontend_public_port"
            ;;
        all)
            stop_port backend "$backend_port"
            stop_port "admin frontend" "$frontend_admin_port"
            stop_port "public frontend" "$frontend_public_port"
            ;;
        docker)
            docker compose down
            ;;
        *)
            echo "ERROR: Unknown down target: $target"
            echo "Usage: just down [backend|frontend|frontend-public|all|docker]"
            exit 1
            ;;
    esac


# ── Frontend ──────────────────────────────────────────────────────────────────

# Generate the "what's new" manifest for the admin frontend.
# Reads git history and writes frontend-admin/public/versions.json.
# Usage:
#   just whats-new-manifest
#   just whats-new-manifest --output frontend-public/public/versions.json
whats-new-manifest *args:
    #!/usr/bin/env bash
    set -euo pipefail
    cd "{{justfile_directory()}}"
    uv run python scripts/build/build_whats_new_manifest.py {{args}}

# Frontend helper
# Usage:
#   just frontend dev
#   just frontend build
#   just frontend install
frontend action="dev":
    #!/usr/bin/env bash
    set -euo pipefail
    case "{{action}}" in
        dev)
            cd "{{justfile_directory()}}"
            just run frontend
            ;;
        build)
            just whats-new-manifest
            cd "{{justfile_directory()}}/frontend-admin"
            pnpm build
            ;;
        install)
            cd "{{justfile_directory()}}/frontend-admin"
            pnpm install
            ;;
        *)
            echo "ERROR: Unknown action: {{action}}"
            echo "Usage: just frontend [dev|build|install]"
            exit 1
            ;;
    esac


# Public frontend helper
# Usage:
#   just frontend-public dev
#   just frontend-public build
#   just frontend-public install
frontend-public action="dev":
    #!/usr/bin/env bash
    set -euo pipefail
    case "{{action}}" in
        dev)
            cd "{{justfile_directory()}}"
            just run frontend-public
            ;;
        build)
            cd "{{justfile_directory()}}/frontend-public"
            pnpm build
            ;;
        install)
            cd "{{justfile_directory()}}/frontend-public"
            pnpm install
            ;;
        *)
            echo "ERROR: Unknown action: {{action}}"
            echo "Usage: just frontend-public [dev|build|install]"
            exit 1
            ;;
    esac


# 校验两个前端的 en/zh 文案 key 一一对应、无缺 key。
#
# 覆盖 frontend-public/messages/{en,zh}.json（next-intl）与
# frontend-admin/src/locales/{en,zh}.json（react-i18next）两对文案文件；
# 任一文案对出现 missing-in-zh / extra-in-zh 即以非零退出码失败。
#
# CI 的 frontend-build job 会直接执行 `node scripts/check-i18n-keys.mjs`，
# 让缺 key 在 CI 被拦截（对应行为验收「en/zh 文案 key 一一对应、无缺 key」）。
#
# 为什么不接 pre-commit：`.pre-commit-config.yaml` 由模板上游维护
# （见 `scripts/shared/template/sync_template.sh` 的 `_is_upstream_owned()`），
# 手改会在下次 `just sync-template` 被覆盖；`docs/ai-standards/tooling.md`
# 「项目私有 hook 放哪里」要求项目私有检查走独立脚本 + CI / justfile，
# 而不是塞进 pre-commit 统一配置。
#
# 用法：just check-i18n-keys
#
# 校验两前端 en/zh 文案 key 一一对应、无缺 key（PRD FR-5）。
check-i18n-keys:
    #!/usr/bin/env bash
    set -euo pipefail
    cd "{{justfile_directory()}}"
    node scripts/check-i18n-keys.mjs


# ── Ops Toolkit (zata-ops) ────────────────────────────────────────────────────
# Delegates to the standalone `zata-ops` CLI, which must be installed globally first:
#   cd /path/to/zata-ops && uv tool install --force .
#
# Loads this project's .env / .env.local via `zata-ops`'s own pydantic-settings
# layer; additional CLI flags can be passed after `--`.

# Ops helper
# Usage:
#   just ops backup                # real backup
#   just ops backup --dry-run      # plan-only, no network calls
#   just ops backup --force-full
#   just ops restore --from 2026-06-07_180000 --restore-db --yes
#   just ops provision --host example.com --user deploy --dry-run
#   just ops check
#   just ops dashboard
ops action *args="":
    #!/usr/bin/env bash
    set -euo pipefail
    if ! command -v zata-ops >/dev/null 2>&1; then
        echo "ERROR: zata-ops is not installed. Install it with:"
        echo "  cd /path/to/zata-ops && uv tool install --force ."
        exit 1
    fi
    cd "{{justfile_directory()}}"
    case "{{action}}" in
        backup)
            zata-ops db backup {{args}}
            ;;
        restore)
            zata-ops db restore {{args}}
            ;;
        check)
            zata-ops db check {{args}}
            ;;
        provision)
            zata-ops env provision {{args}}
            ;;
        dashboard)
            zata-ops dashboard {{args}}
            ;;
        *)
            echo "ERROR: Unknown action: {{action}}"
            echo "Usage: just ops [backup|restore|check|provision|dashboard]"
            exit 1
            ;;
    esac


# ── Sandbox ───────────────────────────────────────────────────────────────────
# 沙箱执行后端（可选能力）。按 config.toml 的 [sandbox_agent] 段装配后端，跑一次
# 命令与文件往返；三档后端（filesystem / docker / e2b）都适用。
# 未配置该段时以非零退出码结束并提示如何启用。
# 使用说明见 docs/guides/sandbox-runtime.md。

# 沙箱执行后端冒烟
# Usage:
#   just sandbox-smoke
sandbox-smoke:
    uv run python scripts/dev/sandbox_smoke.py


# Sync skills from the local project to the AI assistant's skill directory.
# Usage:
#   just sync-local-skills
sync-local-skills:
    ./scripts/sync_template.sh --local-skills


# Copy template to a new directory (excluding .git, caches, build outputs, and template-maintainer local state)
# Usage: just copy <new-directory-name|target-directory-path> [--force]
copy name force='':
    #!/usr/bin/env bash
    set -e

    if [ -z "{{name}}" ]; then
        echo "Error: Please provide a target directory name or path"
        echo "Usage: just copy <new-directory-name|target-directory-path> [--force]"
        exit 1
    fi

    TEMPLATE_DIR="{{justfile_directory()}}"
    COPY_TARGET_INPUT="{{name}}"
    FORCE_FLAG="{{force}}"
    if [[ "$COPY_TARGET_INPUT" = /* || "$COPY_TARGET_INPUT" = ./* || "$COPY_TARGET_INPUT" = ../* || "$COPY_TARGET_INPUT" = ~/* || "$COPY_TARGET_INPUT" == *"/"* ]]; then
        NEW_DIR="$COPY_TARGET_INPUT"
    else
        NEW_DIR="$(dirname "$TEMPLATE_DIR")/$COPY_TARGET_INPUT"
    fi
    PROJECT_NAME="$(basename "$NEW_DIR")"
    OLD_NAME="zata-codes-template"

    if [ -e "$NEW_DIR" ] && [ ! -d "$NEW_DIR" ]; then
        echo "Error: Target '$NEW_DIR' exists and is not a directory"
        exit 1
    fi

    if [ -d "$NEW_DIR" ]; then
        if [ -n "$(find "$NEW_DIR" -mindepth 1 -maxdepth 1 -print -quit)" ]; then
            if [ "$FORCE_FLAG" = "--force" ]; then
                :
            else
                echo "Error: Directory '$NEW_DIR' already exists and is not empty"
                echo "Hint: Use 'just copy $COPY_TARGET_INPUT --force' to copy into an existing non-empty directory."
                exit 1
            fi
        fi
    else
        mkdir -p "$NEW_DIR"
    fi

    if [ "$FORCE_FLAG" = "--force" ]; then
        echo "Force-copying template to $NEW_DIR..."
    else
        echo "Copying template to $NEW_DIR..."
    fi
    mkdir -p "$(dirname "$NEW_DIR")"

    # 内容目录的排除必须以 / 锚定根目录：未锚定的 'skills' 会同时删掉
    # src/backend/engines/skills/，曾导致派生项目后端 import 链整体断裂。
    # tests/guards/test_prd_skill_checker.py 依赖模板专属的 skills/prd/scripts，
    # 与 sync_template.sh 的跳过名单保持一致，不复制到派生项目。
    #
    # 模板仓库专属，不随模板分发：.iar.toml 是模板自身的 KedaCode（kc）工具
    # 配置（含仓库身份 id / remote / verification_commands），派生项目应自建；
    # .kedacode.toml 是该工具改名后的配置文件名，两种命名都留在排除名单，
    # 工具与本地文件改名前后都不会漏排。zata_code_template.zip 是含加密
    # .env.local 备份的历史产物，不应分发。
    #
    # 模板维护者的本机状态同样不分发：.kedacode/ 是 KedaCode（kc）runner 的
    # 会话记忆与 worktree 配置根（.kedacode.toml 显式指向这里）；.iar/ 与
    # .iar-worktrees/ 是改名前的旧目录残留，一并排除防止历史仓库漏网；
    # .workbuddy-ai/ 是 AI 工具的记忆笔记。它们都在 .gitignore 里，但
    # rsync 不读 .gitignore，
    # 不显式排除就会随 copy 落进派生项目；sync_template.sh 走 git clone，
    # 天然看不到未跟踪目录，因此无需（也无法）在那里登记。
    #
    # 注意：以下 rsync filter 列表靠反斜杠续行，中间不能插入注释行。
    # `\` 会把注释行并入同一逻辑行，`#` 之后的源和目标路径会被整段丢弃，
    # rsync 因缺少参数直接报 usage 错误。
    rsync -av \
        --include='**/.env.example' \
        --include='**/.env.*.example' \
        --exclude='.env' \
        --exclude='.env.*' \
        --exclude='**/.env' \
        --exclude='**/.env.*' \
        --exclude='.git' \
        --exclude='.venv' \
        --exclude='.uv-cache' \
        --exclude='.pytest_cache' \
        --exclude='.ruff_cache' \
        --exclude='.pnpm-store' \
        --exclude='.next' \
        --exclude='.turbo' \
        --exclude='.cache' \
        --exclude='playwright-report' \
        --exclude='test-results' \
        --exclude='coverage' \
        --exclude='*.tsbuildinfo' \
        --exclude='node_modules' \
        --exclude='dist' \
        --exclude='/build/' \
        --exclude='*.db' \
        --exclude='*.db-journal' \
        --exclude='logs' \
        --exclude='site' \
        --exclude='*.egg-info' \
        --exclude='__pycache__' \
        --exclude='/prompt' \
        --exclude='/skills' \
        --exclude='/tasks/evidence/' \
        --exclude='/project-capabilities' \
        --exclude='/tests/guards/test_prd_skill_checker.py' \
        --exclude='/tests/test_project_capabilities_distribution.py' \
        --exclude='tasks/archive/*.md' \
        --exclude='tasks/pending/*.md' \
        --exclude='tasks/inbox/*.md' \
        --exclude='/findings.md' \
        --exclude='/progress.md' \
        --exclude='/task_plan.md' \
        --exclude='docker-compose.testing.yml' \
        --exclude='.claude/planning' \
        --exclude='/.iar.toml' \
        --exclude='/.kedacode.toml' \
        --exclude='/.iar/' \
        --exclude='/.kedacode/' \
        --exclude='/.iar-worktrees/' \
        --exclude='/.workbuddy-ai/' \
        --exclude='/.agent-runner/' \
        --exclude='/.env.view-state' \
        --exclude='/zata_code_template.zip' \
        "$TEMPLATE_DIR/" "$NEW_DIR/"

    # Source-machine secrets may be needed to provision the copy's isolated
    # migration database, but must not become part of the derived project.
    # Preserve an existing destination .env.local when --force is used.
    COPY_LOCAL_ENV_PATH="$NEW_DIR/.env.local"
    COPY_LOCAL_ENV_BACKUP=""
    if [ -f "$COPY_LOCAL_ENV_PATH" ]; then
        COPY_LOCAL_ENV_BACKUP="$(mktemp)"
        cp "$COPY_LOCAL_ENV_PATH" "$COPY_LOCAL_ENV_BACKUP"
    fi
    restore_copy_local_env() {
        if [ -n "$COPY_LOCAL_ENV_BACKUP" ]; then
            cp "$COPY_LOCAL_ENV_BACKUP" "$COPY_LOCAL_ENV_PATH"
            rm -f "$COPY_LOCAL_ENV_BACKUP"
            COPY_LOCAL_ENV_BACKUP=""
        else
            rm -f "$COPY_LOCAL_ENV_PATH"
        fi
    }
    trap restore_copy_local_env EXIT
    if [ -f "$TEMPLATE_DIR/.env.local" ]; then
        cp "$TEMPLATE_DIR/.env.local" "$COPY_LOCAL_ENV_PATH"
    fi

    # Strip this `copy` recipe from the destination's justfile — only the
    # template maintainer needs it. The marker is the comment line above the
    # `copy name force=':` recipe header in this file.
    NEW_JUSTFILE="$NEW_DIR/justfile"
    python3 -c 'from pathlib import Path; import sys; justfile_path = Path(sys.argv[1]); justfile_text = justfile_path.read_text(encoding="utf-8"); copy_section_marker = "\n# Copy template to a new directory"; copy_section_index = justfile_text.find(copy_section_marker); trimmed_justfile_text = justfile_text[:copy_section_index].rstrip() + "\n" if copy_section_index != -1 else justfile_text; justfile_path.write_text(trimmed_justfile_text, encoding="utf-8")' "$NEW_JUSTFILE"

    # Pick random default ports so multiple copies of the template can run
    # side-by-side without colliding on 8000/5173/3000. Ranges stay close to the
    # well-known defaults and are mutually disjoint, so a single invocation
    # cannot collide with itself.
    backend_random_port=$((8000 + RANDOM % 1000))
    frontend_admin_random_port=$((5180 + RANDOM % 820))
    frontend_public_random_port=$((3010 + RANDOM % 990))
    echo "Picked random ports: backend=$backend_random_port, admin frontend=$frontend_admin_random_port, public frontend=$frontend_public_random_port"

    # 实例化 app-slug 占位前缀。docs/guides/deployment.md 的“网络别名隔离”
    # 一节定义了该契约：模板源文件中的服务名和卷名使用
    # `zata-codes-template-` 前缀，`just copy` 负责替换成项目目录名。
    #
    # 下列文件**必须排除**，它们引用的是上游模板本身，替换会破坏功能：
    #   scripts/shared/template/sync_template.sh   TEMPLATE_REPO 与产物排除规则
    #   docs/guides/deployment.md                  正文在解释占位符机制本身
    #   tests/guards/test_runtime_port_state.py  docstring 解释同一机制
    #
    # 新增 observability/ 与 docker-compose.monitoring.yml 后必须同步登记到
    # 这里：这些是运行时事实而非文档措辞，漏掉会让 overlay 里的 volume/
    # compose_service/scrape target 指向不存在的名字，
    # `docker compose -f docker-compose.yml -f docker-compose.monitoring.yml config`
    # 直接失败，派生项目的监控栈起不来。
    echo "Updating project name in config files..."
    python3 -c 'from pathlib import Path; import sys; old_project_name = sys.argv[1]; new_project_name = sys.argv[2]; target_root = Path(sys.argv[3]); project_file_paths = [target_root / path for path in sys.argv[4:]]; [project_file_path.write_text(project_file_path.read_text(encoding="utf-8").replace(old_project_name, new_project_name), encoding="utf-8") for project_file_path in project_file_paths if project_file_path.exists()]' "$OLD_NAME" "$PROJECT_NAME" "$NEW_DIR" config.toml mkdocs.yml pyproject.toml uv.lock docker-compose.dokploy.yml docker-compose.yml docker-compose.monitoring.yml .env.example .env.dokploy.example observability/vector/vector.yaml observability/prometheus/prometheus.yml observability/grafana/dashboards/red-and-logs.json frontend-admin/nginx.conf frontend-admin/README.md frontend-public/Dockerfile frontend-public/README.md docs/guides/observability.md docs/architecture/frontend-architecture.md deploy/vps-traefik/README.md deploy/vps-traefik/docker-compose.yml deploy/vps-traefik/.env.example deploy/vps-traefik/app.env.example deploy/vps-traefik/github-actions-deploy.yml.example

    # 目录名形式（下划线）只出现在 codex 通知的示例输出里，OLD_NAME 的
    # 连字符形式匹配不到，单独走一遍。
    python3 -c 'from pathlib import Path; import sys; old_project_name = sys.argv[1]; new_project_name = sys.argv[2]; target_root = Path(sys.argv[3]); project_file_paths = [target_root / path for path in sys.argv[4:]]; [project_file_path.write_text(project_file_path.read_text(encoding="utf-8").replace(old_project_name, new_project_name), encoding="utf-8") for project_file_path in project_file_paths if project_file_path.exists()]' "zata_code_template" "$PROJECT_NAME" "$NEW_DIR" docs/guides/codex-notifications.md

    echo "Setting up project-specific database..."
    uv run python "$TEMPLATE_DIR/scripts/shared/template/setup_copied_database.py" "$PROJECT_NAME" "$NEW_DIR"

    echo "Resetting README.md to template..."
    python3 "$TEMPLATE_DIR/scripts/shared/template/generate_readme.py" "$PROJECT_NAME" "$NEW_DIR/README.md"

    echo "Cleaning up empty directories..."
    find "$NEW_DIR" -type d -empty -delete

    echo "Setting up git and pre-commit hooks..."
    copy_git_prefix="$(git -C "$NEW_DIR" rev-parse --show-prefix 2>/dev/null || true)"
    create_initial_commit="true"
    if [[ -n "$copy_git_prefix" ]]; then
        create_initial_commit="false"
        echo "Copy is nested inside another repository; parent hooks and commits will not be touched."
    elif ! git -C "$NEW_DIR" rev-parse --git-dir > /dev/null 2>&1; then
        echo "Initializing git repository..."
        git -C "$NEW_DIR" init
    fi
    if [[ "$create_initial_commit" == "true" ]]; then
        (cd "$NEW_DIR" && uv run pre-commit install)
    fi

    echo "Running database migrations..."
    (cd "$NEW_DIR" && uv run alembic upgrade head)
    restore_copy_local_env
    trap - EXIT

    # Seed the destination's single source of truth for host-side runtime ports.
    # Keep the copied justfile's fallback values unchanged so future recipe
    # updates cannot drift from project-specific values embedded in source.
    run_state_file="$NEW_DIR/.env.run-state"
    mkdir -p "$(dirname "$run_state_file")"
    {
        printf 'BACKEND_PORT=%s\n' "$backend_random_port"
        printf 'FRONTEND_ADMIN_PORT=%s\n' "$frontend_admin_random_port"
        printf 'FRONTEND_PUBLIC_PORT=%s\n' "$frontend_public_random_port"
    } > "$run_state_file"

    if [[ "$create_initial_commit" == "false" ]]; then
        echo "Skipping initial commit for the nested copy."
        exit 0
    fi

    # Check git identity so the initial commit below fails with a clear hint
    # rather than git's default "Author identity unknown" error.
    if ! git config --get-all user.name >/dev/null 2>&1; then
        echo "Error: git user.name and user.email must be configured before 'just copy' can create the initial commit."
        echo "  Set them globally, for example:"
        echo "    git config --global user.name \"Your Name\""
        echo "    git config --global user.email \"you@example.com\""
        exit 1
    fi

    echo "Creating initial commit..."
    git -C "$NEW_DIR" add -A
    # Skip hooks that only apply to changes after repository initialization:
    # a fresh repo has no .last_tested_commit, and its initial commit naturally
    # stages the complete tests/guards/ directory.
    # Other hooks (ruff, yaml, architecture) still run to validate the template.
    SKIP=check-test-flag,check-guard-test-modification \
        git -C "$NEW_DIR" commit -m "chore: initial commit from template"


# Run a single E2E oracle from a PRD's Realistic Validation Plan and collect evidence.
# Usage:
#   just e2e-evidence tasks/pending/<prd-file>.md rv-2
#   just e2e-evidence tasks/pending/<prd-file>.md       # runs all e2e/smoke/manual oracles
# Evidence is written to tasks/evidence/<prd-basename>/.
e2e-evidence prd_file rv_id="":
    cd "{{justfile_directory()}}" && ./scripts/e2e/run-prd-evidence.sh "{{prd_file}}" "{{rv_id}}"


# Measure `just test` end-to-end latency to verify the 30s budget.
# Runs warm + after-edit scenarios by default; pass --include-cold to also
# force a full pre-commit run (may exceed 30s).
# Usage:
#   just bench-test
#   just bench-test --include-cold
#   just bench-test --budget 25
bench-test *args:
    cd "{{justfile_directory()}}" && uv run python scripts/dev/measure_just_test.py {{args}}


# ── 测试分层：名单维护与预算门禁 ──────────────────────────────────────────────

# 按实测耗时重算本地核心档名单（tests/core_set.txt）与耗时基线
# （.test_durations.json）。会跑一次全量本地档（模板约 1～2 分钟）。
# 用例变慢、名单超预算、或新增文件想让本地档看到时执行；生成物需一并提交。
# --budget / --avg-cap 只管这一次刷新（名单头部会记下实际用的值）；守卫仍按
# test_tiers.py 里的默认值判，所以它们只能收紧，放宽出来的名单会被守卫判红。
# 要永久改预算，改 DEFAULT_SERIAL_BUDGET_SECONDS。
# 钉住（pytest.mark.core）的文件先占预算；它们合计超出预算时刷新报错且不写盘，耗时报告
# 留在报错里给出的临时路径上，撤掉标记后可直接用它重算，不必再跑一遍全量。
# Usage:
#   just test-core-refresh
#   just test-core-refresh --dry-run          # 只看会怎么变，不写盘
#   just test-core-refresh --budget 12        # 本次收紧串行预算（秒），默认 16
test-core-refresh *args:
    #!/usr/bin/env bash
    set -euo pipefail
    cd "{{justfile_directory()}}"
    report_file="$(mktemp)"
    echo "🔍 采集全量本地档耗时（tests/，不含 slow/real_api/redis）..."
    uv run pytest tests/ -q --no-header -p no:cacheprovider --durations=0 \
        | tee "$report_file"
    uv run python scripts/shared/testing/test_tiers.py refresh \
        --durations-output "$report_file" {{args}}
    rm -f "$report_file"

# 只跑与当前工作区变更相关的测试：src/backend/<layer> 的改动按层映射到 tests/<layer>
# 并做名词根匹配，改动的测试文件本身直接入选，且**不设预算**。用于验掉 `just test`
# 结尾点名的、超出补跑预算没跑的相关文件，或核心档覆盖不到的定点回归；它不写
# just test 标记，提交前仍需 `just test`。
# Usage:
#   just test-changed
test-changed:
    #!/usr/bin/env bash
    set -euo pipefail
    cd "{{justfile_directory()}}"
    selected_output="$(uv run python scripts/shared/testing/test_tiers.py changed --fallback-core)"
    if [ -z "$selected_output" ]; then
        echo "没有映射到相关测试，改跑 just test 或 just test all。"
        exit 0
    fi
    # 上面已排除空输出，这里数组必然非空；不要再写 `${#arr[@]+x}` 之类的判空——
    # macOS 自带 bash 3.2 对它报 bad substitution。
    read -r -a selected_paths <<< "$selected_output"
    echo "🔍 变更相关测试：${#selected_paths[@]} 个路径"
    uv run pytest "${selected_paths[@]}" -q --no-header -p no:cacheprovider

# 打印最慢测试文件与本地档成员，辅助「哪些用例该退出本地档」的判断。
# Usage:
#   just test-tier-report
#   just test-tier-report 40
test-tier-report top="15":
    cd "{{justfile_directory()}}" && uv run python scripts/shared/testing/test_tiers.py report --top {{top}}

# 检查全量测试档成本是否超过 test-budget.json 的上限（棘轮）。本机只强制条数上限：
# 墙钟上限按 CI 口径校准，本机同一条命令更慢且随机器状态波动，数字不可互比，所以墙钟在这里
# 只报告，CI 的步骤才带 `--enforce-seconds` 强制它。
# Usage:
#   just test-budget                      # 跑全量档（模板约 1～2 分钟）生成 junit 并检查
#   just test-budget .test-budget-junit.xml   # 只检查已有 junit
test-budget junit="":
    #!/usr/bin/env bash
    set -euo pipefail
    cd "{{justfile_directory()}}"
    junit_path="{{junit}}"
    if [ -z "$junit_path" ]; then
        junit_path=".test-budget-junit.xml"
        echo "🔍 跑全量档生成 junit（tests/，不含 slow/real_api/redis）..."
        uv run pytest tests/ -q --no-header -p no:cacheprovider --junit-xml="$junit_path"
    fi
    uv run python scripts/shared/testing/check_test_budget.py --junit-xml "$junit_path"

# 测试瘦身证据：tests/ 内部的重复用例块 + 最贵重复文件 + 最慢文件榜。
# 只出证据不改代码——删或合并用例等于削弱安全网，需要逐条人审。
# Usage:
#   just test-debt
#   just test-debt 25
test-debt top="12":
    cd "{{justfile_directory()}}" && uv run python scripts/shared/testing/test_debt_report.py --top {{top}}

# 对象存储直传直取真实 S3/MinIO 验证；默认使用本机 zata-ops MinIO（http://127.0.0.1:9000）
# 与隔离测试桶 object-storage-e2e，loopback 下自动启用 OBJECT_STORAGE_E2E_ALLOW_WRITES=1。
# RV runner 与生成的日志、uv 缓存只写入 PRD evidence 目录；runner 脚本随 evidence 包分发，不随代码仓库提交，
# 因此在干净检出上直接运行会因缺少 scripts/run_real_s3_e2e.py 而失败，需先从证据分支取回该目录。
test-object-storage-e2e oracle='all':
    #!/usr/bin/env bash
    set -euo pipefail
    cd "{{justfile_directory()}}"
    rv_runner_path="tasks/evidence/P1-FEAT-20261107-093048-reusable-file-storage-delivery/scripts/run_real_s3_e2e.py"
    if [[ ! -f "$rv_runner_path" ]]; then
        echo "缺少对象存储 RV runner：$rv_runner_path" >&2
        echo "该脚本随 PRD evidence 包分发、不进入代码提交。请先取回 tasks/evidence/P1-FEAT-20261107-093048-reusable-file-storage-delivery/ 后重试。" >&2
        exit 2
    fi
    UV_CACHE_DIR="{{justfile_directory()}}/tasks/evidence/P1-FEAT-20261107-093048-reusable-file-storage-delivery/.uv-cache" uv run --with 'boto3>=1.35' python "$rv_runner_path" {{oracle}}

# 缓存个人开发登录态，供 just run 自动读取开发密钥。
dev-login username:
    @uv run python scripts/dev/run_backend.py --login {{quote(username)}}
