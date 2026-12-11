#!/usr/bin/env bash
# The process mechanics of the Orchestra stack, one component at a time, for the stack owner
# (app/application/stack.py), which orders them and proves each outcome: `make up|down|check`, the
# command line and the Workbench all go through it. And the Workbench's own systemd user service,
# which the Make targets manage, and its one-shot stack bootstrap.
#   bash workers.sh temporal start|stop|status
#   bash workers.sh wsl|windows start|stop|status|sweep|drain <name> [pid for status or sweep]
#   bash workers.sh workbench install|uninstall|start|stop|restart|status|bootstrap
# <name> is the worker's name on this machine (stack.worker_name): its pid file and log in
# tmp/orchestration, and its systemd scope. ORCHESTRA_SETTINGS, when set, names the settings the WSL worker
# runs.
# The Windows side is workers.ps1. Invoke through `bash`: the Windows drive mounts without execute bits.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUNTIME="$HERE/tmp/orchestration"
UNIT="orchestra-workbench.service"
BOOT_UNIT="orchestra-stack-init.service"
COMPONENT="${1:-}" ACTION="${2:-}" NAME="${3:-}" GONE="${4:-}"
mkdir -p "$RUNTIME"

usage() {
    echo "usage: bash workers.sh temporal start|stop|status" >&2
    echo "       bash workers.sh wsl|windows start|stop|status|sweep|drain <name> [pid]" >&2
    echo "       bash workers.sh workbench install|uninstall|start|stop|restart|status|bootstrap" >&2
    exit 2
}

environment() {
    # This checkout's uv-managed environment on this host (app/foundation/envpath.py).
    UV_PROJECT_ENVIRONMENT="$(uv run --no-project --managed-python --python 3.13 python "$HERE/app/foundation/envpath.py" "$HERE")"
    export UV_PROJECT_ENVIRONMENT
}

temporal() {
    local compose=(docker compose -f "$HERE/temporal/compose.yaml") running
    # The stack reads its own settings — the database password among them — from this checkout's .env.
    [ -f "$HERE/.env" ] && compose+=(--env-file "$HERE/.env")
    case "$ACTION" in
        start) "${compose[@]}" up -d ;;
        stop) "${compose[@]}" stop ;;
        status)
            running="$("${compose[@]}" ps --status running --services | tr '\n' ' ')"
            echo "${running:-none running}" ;;
        *) usage ;;
    esac
}

empty_scope() {
    # Whether the kernel says the scope's cgroup holds no process, its descendants' included.
    local group
    group="$(systemctl --user show -p ControlGroup --value "$1" 2>/dev/null)" && [ -n "$group" ] || return 1
    grep -qx "populated 0" "/sys/fs/cgroup$group/cgroup.events" 2>/dev/null
}

scope_worker() {
    # The pid of a worker the scope still holds — whatever its pid file says — or nothing; any descendant cgroup's.
    local group pid
    group="$(systemctl --user show -p ControlGroup --value "$1" 2>/dev/null)" && [ -n "$group" ] || return 1
    for pid in $(find "/sys/fs/cgroup$group" -name cgroup.procs -exec cat {} + 2>/dev/null); do
        if tr '\0' ' ' <"/proc/$pid/cmdline" 2>/dev/null | grep -q -- "-m app.interfaces.worker wsl"; then
            echo "$pid"
            return 0
        fi
    done
    return 1
}

wsl_pid() {
    # The pid its file names while that process is still this worker: the file outlives a killed
    # worker, and pids are reused. A zombie's command line is empty.
    local file="$RUNTIME/$NAME.pid" pid
    # A reload waits on its original pid even after its file was removed during finalization.
    if [ "$ACTION" = status ] && [ -n "$GONE" ]; then
        pid="$GONE"
    else
        [ -f "$file" ] || return 1
        pid="$(cat "$file" 2>/dev/null)" && [ -n "$pid" ] || return 1
    fi
    tr '\0' ' ' <"/proc/$pid/cmdline" 2>/dev/null | grep -q -- "-m app.interfaces.worker wsl" || return 1
    echo "$pid"
}

wsl_worker() {
    local pid scope="orchestra-$NAME.scope"
    case "$ACTION" in
        status)
            if pid="$(wsl_pid)"; then
                echo "running $pid"
                if [ "$(cat "$RUNTIME/$NAME.pid.drain" 2>/dev/null || true)" = "$pid" ]; then
                    echo "draining"
                fi
            else echo "stopped"; fi ;;
        drain)
            if ! pid="$(wsl_pid)"; then echo "worker is not running" >&2; return 1; fi
            environment
            cd "$HERE"
            uv --project "$HERE" run --locked --no-sync python -m app.interfaces.worker drain "$NAME" "$pid" ;;
        start)
            if pid="$(wsl_pid)"; then echo "running $pid"; return; fi
            environment
            uv --project "$HERE" sync --locked --quiet
            # In a systemd scope of its own: the Workbench's service, which may start it, takes every
            # process of its unit with it when it stops or restarts, and must never take a worker. One
            # temporary directory for the worker and for the sweep after it, whoever starts either.
            # Every stream redirected and the shell replaced: nothing holds this script's output open.
            (cd "$HERE" && TMPDIR=/tmp exec setsid nohup systemd-run --user --scope --quiet --collect --unit="$scope" \
                uv --project "$HERE" run --locked --no-sync python -m app.interfaces.worker wsl \
                >>"$RUNTIME/$NAME.log" 2>&1 </dev/null) >/dev/null 2>&1 </dev/null &
            echo "started; log: $RUNTIME/$NAME.log" ;;
        stop)
            if [ "$GONE" = idle ]; then
                if pid="$(wsl_pid)"; then
                    echo "left running $pid: reload cleanup never signals a worker" >&2
                    return 1
                fi
            elif pid="$(wsl_pid)"; then
                # SIGINT starts native shutdown. An explicit force stop is still bounded: after
                # 10 s it is killed, and its reapers end its agents.
                kill -INT "$pid" 2>/dev/null || true
                for _ in $(seq 20); do wsl_pid >/dev/null || break; sleep 0.5; done
                if wsl_pid >/dev/null; then kill -KILL "$pid" 2>/dev/null || true; fi
                for _ in $(seq 10); do wsl_pid >/dev/null || break; sleep 0.5; done
                if pid="$(wsl_pid)"; then echo "still running $pid" >&2; exit 1; fi
            fi
            # Its scope ends once the reapers it left have ended its agents' scopes.
            for _ in $(seq 20); do systemctl --user is-active --quiet "$scope" || break; sleep 0.5; done
            # The worker is gone and its reapers have had their time: what its scope still holds is left over — a
            # read it had running, which a worker killed could not end — and is ended through the scope. Never a
            # scope that still holds a worker, whatever its pid file says.
            if systemctl --user is-active --quiet "$scope" && ! empty_scope "$scope"; then
                if held="$(scope_worker "$scope")"; then echo "its scope $scope still holds its worker $held" >&2; exit 1; fi
                systemctl --user kill --signal=KILL "$scope" 2>/dev/null || true
                for _ in $(seq 20); do empty_scope "$scope" && break; sleep 0.5; done
            fi
            # One the kernel says holds no process is over, whatever systemd says: WSL's systemd can miss a
            # scope's cgroup emptying, and leave it active with nothing in it (measured). Stopping it collects it.
            if systemctl --user is-active --quiet "$scope" && empty_scope "$scope"; then
                systemctl --user stop "$scope" 2>/dev/null || true
            fi
            if systemctl --user is-active --quiet "$scope"; then echo "its scope $scope still runs" >&2; exit 1; fi
            # An idle cleanup never removes a record another worker may have published meanwhile.
            if [ "$GONE" != idle ]; then rm -f "$RUNTIME/$NAME.pid"; fi
            echo "stopped" ;;
        sweep)
            environment
            cd "$HERE"
            # shellcheck disable=SC2086 # the pid, when there is one, is one more argument
            TMPDIR=/tmp uv --project "$HERE" run --locked --no-sync python -m app.interfaces.worker sweep $GONE ;;
        *) usage ;;
    esac
}

windows_worker() {
    # workers.ps1 through powershell.exe by its path: the Workbench's service has no Windows PATH.
    local powershell out code=0
    powershell="$(wslpath -u 'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe')"
    # Into a file, never a pipe: a worker it starts would inherit the pipe and hold it open.
    out="$(mktemp "$RUNTIME/windows.XXXXXX")"
    "$powershell" -NoProfile -ExecutionPolicy Bypass -File "$(wslpath -w "$HERE/workers.ps1")" "$ACTION" "$NAME" \
        ${GONE:+"$GONE"} >"$out" 2>&1 </dev/null || code=$?
    tr -d '\r' <"$out"
    rm -f "$out"
    return "$code"
}

workbench_service() {
    local units="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user" unit
    case "$ACTION" in
        install)
            environment
            uv --project "$HERE" sync --locked --quiet
            mkdir -p "$units"
            for unit in "$UNIT" "$BOOT_UNIT"; do
                sed -e "s|@CHECKOUT@|$HERE|g" -e "s|@ENVIRONMENT@|$UV_PROJECT_ENVIRONMENT|g" \
                    "$HERE/app/interfaces/workbench/$unit" >"$units/$unit"
            done
            systemctl --user daemon-reload
            # The user manager, and the Workbench with it, outlives the last WSL terminal only while lingering is on.
            if [ "$(loginctl show-user "$USER" -p Linger --value 2>/dev/null)" != yes ]; then
                echo "warning: lingering is off for $USER, so the Workbench stops when your last WSL terminal" \
                     "closes; turn it on with: sudo loginctl enable-linger $USER" >&2
            fi
            systemctl --user enable "$UNIT"
            # Restarted, not only started: installing again is how this checkout's new code loads.
            systemctl --user restart "$UNIT"
            systemctl --user --no-pager --lines=0 status "$UNIT" ;;
        uninstall)
            systemctl --user disable --now "$UNIT" 2>/dev/null || true
            if [ -f "$units/$BOOT_UNIT" ]; then systemctl --user stop "$BOOT_UNIT"; fi
            rm -f "$units/$UNIT" "$units/$BOOT_UNIT"
            systemctl --user daemon-reload ;;
        bootstrap)
            # The system Docker daemon can come up after the user manager at WSL boot.
            if ! timeout --kill-after=2s 90s bash -c '
                until timeout --foreground --kill-after=1s 5s docker info --format "{{.ServerVersion}}" >/dev/null 2>&1; do
                    sleep 2
                done
            '; then
                echo "Docker was not ready within 90 seconds; check the daemon and your Docker access." >&2
                timeout --kill-after=1s 5s docker info --format '{{.ServerVersion}}' >&2 || true
                return 1
            fi
            cd "$HERE"
            exec uv --project "$HERE" run --locked --no-sync python -m app.interfaces.cli --stack start ;;
        start|stop|restart) systemctl --user "$ACTION" "$UNIT" ;;
        status) systemctl --user --no-pager status "$UNIT" ;;
        *) usage ;;
    esac
}

case "$COMPONENT" in
    temporal) temporal ;;
    wsl) [ -n "$NAME" ] || usage; wsl_worker ;;
    windows) [ -n "$NAME" ] || usage; windows_worker ;;
    workbench) workbench_service ;;
    *) usage ;;
esac
