#!/bin/bash
set -euo pipefail
umask 077
workspace=${J72T_WORK:?Set J72T_WORK to the Android workspace}
mkdir -p "$workspace/bin" "$workspace/aosp"
cd "$workspace"
exec 9> .sync.lock
flock -n 9
if [[ ! -x bin/repo ]]; then
    curl -fsS --retry 3 https://storage.googleapis.com/git-repo-downloads/repo -o bin/repo.download
    install -m 700 bin/repo.download bin/repo
fi
export PATH="$workspace/bin:$PATH"
export GIT_TERMINAL_PROMPT=0
export GIT_AUTHOR_NAME='Local AOSP Build'
export GIT_COMMITTER_NAME="$GIT_AUTHOR_NAME"
export GIT_AUTHOR_EMAIL='aosp-build@localhost'
export GIT_COMMITTER_EMAIL="$GIT_AUTHOR_EMAIL"
cd "$workspace/aosp"
if [[ ! -d .repo/manifests/.git ]]; then
    repo init --partial-clone --clone-filter=blob:none --depth=1 --no-use-superproject         --no-clone-bundle -b android-16.0.0_r1         -u https://android.googlesource.com/platform/manifest </dev/null
fi
expected=2e764235335a27ee8cc8efc16baef4c0f6a5b3fe
test "$(git -C .repo/manifests rev-parse HEAD)" = "$expected"
# Start with the device dependencies so the vendor inputs can be checked early.
repo sync -c -j4 --no-tags --no-clone-bundle     build/make hardware/interfaces external/minigbm external/drm_hwcomposer
if [[ ${1:-} != --vendor-deps ]]; then
    repo sync -c -j6 --no-tags --no-clone-bundle
fi