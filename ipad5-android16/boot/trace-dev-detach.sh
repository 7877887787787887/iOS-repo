# PID 1 only. The temporary devtmpfs can still have open references.
# Never detach storage, a shared mount, a nested mount or a different fs.
stage=dev-layout
"$bb" awk '
    $5 == "/dev" {
        count++
        if ($4 == "/" && $7 == "-" && $8 == "devtmpfs" && $9 == "devtmpfs") good++
    }
    index($5, "/dev/") == 1 { nested++ }
    END { exit !(count == 1 && good == 1 && !nested) }
' /proc/self/mountinfo
stage=dev-unmount
if ! "$bb" umount /dev; then
    stage=dev-detach
    "$bb" umount -l /dev
fi
dev_removed=1
stage=dev-check
"$bb" awk '
    $5 == "/" { root++ }
    $5 == "/dev" || index($5, "/dev/") == 1 { found++ }
    END { exit !(root && !found) }
' /proc/self/mountinfo
