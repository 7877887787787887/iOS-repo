#!/system/bin/sh
# Read the main thread of the disposable guest's launcher only. The task
# stat record omits time charged to other threads in the same process.
set -f
sleep 9
tries=0
while [ "$tries" -lt 40 ]; do
    pid=$(pidof -s com.android.launcher3)
    case "$pid" in
        ''|*[!0-9]*) ;;
        *) break ;;
    esac
    tries=$((tries + 1))
    sleep 0.2
done
case "$pid" in ''|*[!0-9]*) exit 1 ;; esac
task="/proc/$pid/task/$pid"
i=0
while [ "$i" -lt 75 ]; do
    read -r uptime rest < /proc/uptime || break
    read -r line < "$task/stat" || break
    # Remove the process name, including spaces and embedded parentheses.
    set -- ${line##*) }
    [ "$#" -ge 37 ] || break
    runtime=-
    waitns=-
    if read -r used queued switches 2>/dev/null < "$task/schedstat"; then
        runtime=$used
        waitns=$queued
    fi
    # Columns are index, PID, uptime, process start ticks, state, user and
    # system ticks, nice, last CPU, scheduled ns, runnable wait ns.
    echo "$i $pid $uptime ${20} $1 ${12} ${13} ${17} ${37} $runtime $waitns"
    i=$((i + 1))
    sleep 0.2
done | log -t J72LaunchCPU
