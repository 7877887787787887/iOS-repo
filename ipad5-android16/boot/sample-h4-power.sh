#!/system/bin/sh
# Read BatteryService only. Emit a small, ordered set of fields to guest logd.
set -eu
for deadline in 34 60 90 120; do
    read -r now rest < /proc/uptime
    delay=$((deadline - ${now%%.*}))
    if [ "$delay" -gt 0 ]; then sleep "$delay"; fi
    read -r now rest < /proc/uptime
    /system/bin/dumpsys battery | (
        a=x u=x w=x d=x i=x v=x c=x s=x h=x p=x l=x b=x t=x
        while IFS=: read -r name value; do
            case "$name" in
                *'UPDATES STOPPED'*) exit 1 ;;
                '  AC powered') a=$value ;;
                '  USB powered') u=$value ;;
                '  Wireless powered') w=$value ;;
                '  Dock powered') d=$value ;;
                '  Max charging current') i=$value ;;
                '  Max charging voltage') v=$value ;;
                '  Charge counter') c=$value ;;
                '  status') s=$value ;;
                '  health') h=$value ;;
                '  present') p=$value ;;
                '  level') l=$value ;;
                '  voltage') b=$value ;;
                '  temperature') t=$value ;;
            esac
        done
        # Keep a second log entry in case the first straddles guest pages.
        # Both carry exactly the same time and single dumpsys measurement.
        reading="$now $a $u $w $d $i $v $c $s $h $p $l $b $t"
        /system/bin/log -p i -t J72VMPower "$reading"
        /system/bin/log -p i -t J72VMPowerCopy "$reading"
    )
done
