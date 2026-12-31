#!/usr/bin/env bash
set -euo pipefail
umask 077
[[ $# == 2 && ! -e $2 && ! -L $2 ]] || { echo "Usage: $0 AOSP NEW_DEX" >&2; exit 2; }
pre=$(realpath -e "$1/prebuilts")
jdk=$pre/jdk/jdk21/linux-x86/bin
sdk=$pre/sdk/36/public/android.jar
d=$(mktemp -d)
trap 'rm -f "$d/H4VideoProbe.class" "$d/classes.dex"; rmdir "$d"' EXIT
"$jdk/javac" -Xlint:-options -g:none -source 8 -target 8 -bootclasspath "$sdk" \
    -d "$d" "$(dirname "$0")/H4VideoProbe.java"
"$jdk/java" -cp "$pre/r8/r8.jar" com.android.tools.r8.D8 --release --min-api 36 \
    --lib "$sdk" --output "$d" "$d/H4VideoProbe.class"
set -C
cat "$d/classes.dex" > "$2"
sha256sum "$2"
