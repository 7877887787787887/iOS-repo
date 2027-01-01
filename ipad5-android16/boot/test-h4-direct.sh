#!/usr/bin/env bash
# Run on the ARM64 host. Test only the arithmetic and buffer boundaries.
set -euo pipefail
src=$(dirname "$(realpath -e "$0")")
if (( $# > 1 )); then
    echo "Usage: $0 [path/to/h4-direct.inc]" >&2
    exit 2
fi
inc=$(realpath -e "${1:-$src/h4-direct.inc}")
tmp=$(mktemp -d)
trap 'rm -f "$tmp/check.cpp" "$tmp/check"; rmdir "$tmp"' EXIT
cat > "$tmp/check.cpp" <<'CPP'
#include <arm_neon.h>
#include <cassert>
#include <algorithm>
#include <cstdio>
#include <vector>
constexpr unsigned kW = 1536, kH = 2048, kStride = 6144;
CPP
sed -n '/^inline uint8x16_t Over(/,/^inline bool Layout(/{ /^inline bool Layout(/!p; }' "$inc" |
    sed '/^inline bool Wallpaper(/,$d' >> "$tmp/check.cpp"
if grep -q '^#include "h4-wallpaper.inc"' "$inc"; then
    if grep -q 'h4::OverlayPanel(' "$inc"; then
        echo '#define H4_TEST_TRANSITIONS' >>"$tmp/check.cpp"
    fi
    if grep -q 'overlay_top, taskbar_top);' "$inc"; then
        echo '#define H4_TEST_KEYBOARD' >>"$tmp/check.cpp"
    fi
    cat "$src/test-h4-home.cpp" >>"$tmp/check.cpp"
    echo >>"$tmp/check.cpp"
fi
cat >> "$tmp/check.cpp" <<'CPP'
int main() {
#ifdef H4_TEST_HOME
    check_home();
#endif
    constexpr unsigned n = 268*kStride;
    std::vector<unsigned char> app(n+128), bar(n+128), out(n+128, 0xaa);
    for (unsigned i=0; i<n; i+=4) {
        unsigned a=(i/4)%256;
        bar[i+3]=a;
        for (int c=0;c<3;++c) {
            app[i+c]=(i/1024+c*83)%256;
            bar[i+c]=(i/1024+c*43)%(a+1);
        }
    }
    for (bool overlay : {false,true}) {
        Paint(out.data()+64,app.data(),overlay?bar.data():nullptr,268);
        for (unsigned i=0;i<n;i+=4) {
            for (int c=0;c<3;++c) {
                int expected=app[i+c];
                if (overlay) expected=bar[i+c]+(expected*(255-bar[i+3])+127)/255;
                assert(out[64+i+2-c]==expected);
            }
            assert(out[64+i+3]==255);
        }
        for (int i=0;i<64;++i) assert(out[i]==0xaa && out[64+n+i]==0xaa);
    }
    puts("PASS ARM64 premultiplied blend, channel order, opacity and guard bytes");
}
CPP
g++ -Wall -Wextra -Werror -O2 -I"$(dirname "$inc")" -std=c++17 "$tmp/check.cpp" -o "$tmp/check"
"$tmp/check"
