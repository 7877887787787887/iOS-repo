#!/usr/bin/env bash
set -euo pipefail
umask 077
[[ ( $# == 2 || ( $# == 3 && $3 == --layers ) ) && ! -e $2 && ! -L $2 ]] || { echo "Usage: $0 AOSP NEW_DEX [--layers]" >&2; exit 2; }
pre=$(realpath -e "$1/prebuilts")
jdk=$pre/jdk/jdk21/linux-x86/bin
sdk=$pre/sdk/36/public/android.jar
d=$(mktemp -d)
trap 'rm -f "$d/H4VideoProbe.class" "$d/H4LayerProbe.class" "$d/classes.dex"; rmdir "$d"' EXIT
sources=("$(dirname "$0")/H4VideoProbe.java")
classes=("$d/H4VideoProbe.class")
if [[ ${3:-} == --layers ]]; then
    sources+=("$(dirname "$0")/H4LayerProbe.java")
    classes+=("$d/H4LayerProbe.class")
fi
"$jdk/javac" -Xlint:-options -g:none -source 8 -target 8 -bootclasspath "$sdk" \
    -d "$d" "${sources[@]}"
"$jdk/java" -cp "$pre/r8/r8.jar" com.android.tools.r8.D8 --release --min-api 36 \
    --lib "$sdk" --output "$d" "${classes[@]}"
set -C
cat "$d/classes.dex" > "$2"
sha256sum "$2"
