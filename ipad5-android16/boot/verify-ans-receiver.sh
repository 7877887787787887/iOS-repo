#!/usr/bin/env bash
# Sourced inside a private copy of a J72t receiver or its VM input directory.
# Each digest pins one complete set including image, initrd, DTB and arguments.
case "$(sha256sum SHA256SUMS)" in
    'baa86a582d7556505b2c7ddf717bbbe94ff2a980d56daec123229e9c3a3ee2e2  SHA256SUMS')
        echo "PowerVR receiver" ;;
    'a4a8fbce944a66a69af0605a03a4f9f8e4e67343dd277ef4cfc2ee53ad02d062  SHA256SUMS')
        echo "Opaque XRGB receiver" ;;
    '2ad41d00037f5a5472e08970430de3cd218e73bb3d92c03759aa762a5ed89fdd  SHA256SUMS'|\
    '3e9acc401f220caf16ca18be521a92cd2114c7ebd1df8fcc1b55e28276173508  SHA256SUMS')
        # Permit standalone file checks only. A sourced invocation is part of
        # a build or a rehearsal and retains the original two-profile allowlist.
        if (return 0 2>/dev/null) || [[ $# != 1 || ${1:-} != --offline ]]; then
            echo "Receiver restricted to standalone --offline verification" >&2
            exit 1
        fi
        echo "Offline J72t trial receiver" ;;
    *) echo "Unexpected receiver manifest" >&2; exit 1 ;;
esac
sha256sum -c SHA256SUMS
