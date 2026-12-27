#!/usr/bin/env bash
set -euo pipefail
[[ $(uname -m) == aarch64 && $# == 1 && ! -e $1 ]]
gcc -Os -Wall -Wextra -Werror -static -Wl,-z,max-page-size=16384,-z,noexecstack,--build-id=none \
    -s -o "$1" "$(dirname "$0")/verify-vm-chunks.c" -lcrypto -ldl -pthread
sha256sum "$1"
