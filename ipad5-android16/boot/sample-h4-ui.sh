#!/system/bin/sh
# Diagnostic for the isolated guest. Only report timing and fixed thread groups.
sleep 7
tries=0
while [ "$tries" -lt 60 ]; do
    pid=$(pidof -s com.android.systemui)
    case "$pid" in ''|*[!0-9]*) ;; *) break ;; esac
    sleep 0.2
    tries=$((tries+1))
done
case "$pid" in ''|*[!0-9]*) exit 1 ;; esac
(
    # Keep only classified graphics intervals. Drop surface names and trace content.
    atrace -b 12288 -t 15 gfx view 2>&1 |
        grep -E -e "[(] *$pid[)] .*tracing_mark_write:" -e "^TRACE:" |
        awk -v ui="$pid" '
        /^TRACE:/ { trace=1;next }
        {
            if (!match($0, /[0-9]+\.[0-9]+: /)) next
            t=substr($0,RSTART,RLENGTH-2)+0
            head=substr($0,1,RSTART-1)
            if (head ~ ("-" ui " +\\(")) lane="main"
            else if (head ~ /RenderThread-/) lane="render"
            else next
            sub(/^.*tracing_mark_write: /,"")
            if ($0 ~ ("^B\\|" ui "\\|")) {
                d=++depth[lane]
                begin[lane,d]=t
                label="other"
                if (/eglSwap|swapBuffers|SwapBuffers/) label="swap"
                else if (/queueBuffer|QueueBuffer/) label="queue"
                else if (/wait|Wait|fence|Fence/) label="wait"
                else if (/Shader|shader|pipeline|Pipeline|[Cc]ompile/) label="shader"
                else if (/draw|Draw/) label="draw"
                else if (/sync|Sync/) label="sync"
                else if (/layout|Layout|[Tt]ravers/) label="layout"
                else if (/measure|Measure/) label="measure"
                else if (/Choreographer/) label="choreographer"
                else if (/EGL|egl|GLContext/) label="egl"
                else if (/binder|Binder/) label="binder"
                name[lane,d]=label
            } else if (/^E/ && depth[lane]>0) {
                d=depth[lane]--
                a=begin[lane,d]
                if (t-a>=0.050) {
                    printf "span %d %s %s %.6f %.6f\n",ui,lane,name[lane,d],a,t
                    n++
                }
            }
        }
        END {print "end",ui,trace+0,n+0}
        ' | log -t J72UiSpan
) &
(
    n=0
    while [ "$n" -lt 62 ]; do
        read -r now rest < /proc/uptime || exit 1
        echo "$now" /proc/"$pid"/task/[0-9]*
        sleep 0.25
        n=$((n+1))
    done
) | awk -v ui="$pid" '
    {
        for(j=1;j<=6;j++) run[j]=delay[j]=count[j]=0
        for(i=2;i<=NF;i++) {
            key=$i
            file=key "/comm"
            got=(getline title < file);close(file)
            if (got!=1) continue
            group=6
            if(key==("/proc/" ui "/task/" ui)) group=1
            else if(title=="RenderThread") group=2
            else if(title~/^Thread<[0-9]+>$/) group=3
            else if(title~/[Jj]it thread|HeapTaskDaemon/) group=4
            else if(title~/[Bb]inder[:_]/) group=5
            file=key "/schedstat"
            got=(getline line < file);close(file)
            if(got!=1 || split(line,stats," ")!=3) continue
            if(NR>1 && last[key]==NR-1 && kind[key]==group &&
               stats[1]>=cpu[key] && stats[2]>=queued[key]) {
                run[group]+=stats[1]-cpu[key]
                delay[group]+=stats[2]-queued[key]
                count[group]++
            }
            last[key]=NR;cpu[key]=stats[1];queued[key]=stats[2];kind[key]=group
        }
        path="/proc/uptime"
        got=(getline line < path);close(path)
        if(got!=1 || split(line,v," ")<1) exit 1
        printf "cpu %d %d %.2f %.2f",ui,NR,$1,v[1]
        for(j=1;j<=6;j++) printf " %d %.3f %.3f",count[j],run[j]/1000000,delay[j]/1000000
        printf "\n"
        fflush()
    }' | log -t J72UiCpu
wait
