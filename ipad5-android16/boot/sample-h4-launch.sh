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
# Guest-only diagnostic. Keep scheduler waits for the launcher main thread
# and discard raw trace records, application names and task identifiers.
(
    cats=$(atrace --list_categories 2>/dev/null)
    case "$cats" in
        *"sched - "*) ;;
        *) exit 0 ;;
    esac
    set -- sched
    case "$cats" in *"binder_driver - "*) set -- sched binder_driver ;; esac
    set -- "$@" gfx view res
    atrace -b 24576 -t 10 "$@" 2>&1 |
        grep -E -e "[(] *$pid[)] .*tracing_mark_write:" -e " prev_pid=$pid " \
            -e " pid=$pid " -e " dest_thread=$pid " -e "[-]$pid " \
            -e "[Ee]rror |denied|unsupported|unable to|^TRACE:" |
        awk -v app="$pid" '
        function source(line) {
            if (line ~ /[Bb]inder[:_]/) return "binder"
            if (line ~ /RenderThread/) return "render"
            if (line ~ /launcher-loader/) return "loader"
            if (line ~ /system_server/) return "server"
            if (line ~ /surfaceflinger/) return "compositor"
            if (line ~ /[Jj]it thread|HeapTaskDaemon/) return "art"
            if (line ~ /[Ss]hared[Pp]ref/) return "prefs"
            if (line ~ /[Ff]ont/) return "fonts"
            if (line ~ ("\\( *" app "\\)")) return "same"
            return "other"
        }
        /^TRACE:/ {trace=1;next}
        /[Ee]rror|denied|unsupported|unable to/ { warnings++; next }
        {
            if (!match($0, /[0-9]+\.[0-9]+: /)) next
            t = substr($0, RSTART, RLENGTH-2)+0
            if (/ tracing_mark_write: / && $0 ~ ("\\( *" app "\\)")) {
                head=substr($0,1,RSTART-1)
                if (head ~ ("-" app " +\\(")) lane="main"
                else if (head ~ /RenderThread-/) lane="render"
                else next
                sub(/^.*tracing_mark_write: /,"")
                if ($0 ~ ("^B\\|" app "\\|")) {
                    d=++depth[lane];sub(/^B\|[0-9]+\|/,"")
                    startspan[lane,d]=t
                    lab="other"
                    if (/earlyPreloadGlContext|EGLContext|eglInitialize|eglCreate/) lab="egl"
                    else if (/ShaderCache|shader|Shader/) lab="shader"
                    else if (/Bitmap|bitmap/) lab="bitmap"
                    else if (/draw|Draw/) lab="draw"
                    else if (/inflate|Inflate/) lab="inflate"
                    else if (/Taskbar/) lab="taskbar"
                    else if (/Choreographer/) lab="frame"
                    else if (/Resources/) lab="resources"
                    else if (/initialize|Initialize/) lab="init"
                    else if (/GPU|flush/) lab="gpu"
                    else if (/wait|Wait|fence|Fence/) lab="sync"
                    else if (/swap|Swap|queueBuffer/) lab="present"
                    else if (/pipeline|Pipeline|compile|Compile/) lab="compile"
                    else if (/binder|Binder/) lab="binder"
                    name[lane,d]=lab
                } else if (/^E/ && depth[lane] > 0) {
                    d=depth[lane]--
                    a=startspan[lane,d]
                    if(t-a>=0.080 && name[lane,d]!="other") {
                        printf "span %d %.6f %.6f %s %s\n",app,a,t,lane,name[lane,d]
                        printed++
                    }
                }
                next
            }
            if (/ binder_transaction: /) {
                if ($0 ~ (" dest_thread=" app " reply=1 ")) reply = t
                if ($0 ~ ("-" app " +\\(") && / reply=0 / && / flags=0x[0-9a-f]*[02468ace] /) send = t
            } else if (/ sched_switch: / && $0 ~ (" prev_pid=" app " ")) {
                start = (/ prev_state=[SD] / ? t : 0)
                switches++
            } else if (/ sched_waking: | sched_wakeup: / && $0 ~ (" pid=" app " ") && start > 0) {
                if (t-start >= 0.050) {
                    kind = source(substr($0,1,RSTART-1))
                    if (send > 0 && start >= send && start-send < 0.01 && reply >= start && reply <= t)
                        kind = "reply"
                    printf "wait %d %.6f %.6f %s\n", app, start, t, kind
                    printed++
                }
                start = 0
            }
        }
        END {printf "end %d %d %d %d %d\n", app, switches, printed, warnings, trace}
    ' | log -t J72WakeCPU
) &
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
# Keep the diagnostic process group alive while atrace drains its buffer.
wait
