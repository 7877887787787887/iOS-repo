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
#include <atomic>
#include <condition_variable>
#include <mutex>
#include <pthread.h>
#include <cstdio>
#include <vector>
constexpr unsigned kW = 1536, kH = 2048, kStride = 6144;
CPP
sed -n '/^inline uint8x16_t Over(/,/^inline bool Layout(/{ /^inline bool Layout(/!p; }' "$inc" |
    sed '/^inline bool Wallpaper(/,$d' >> "$tmp/check.cpp"
if grep -q '^#include "h4-wallpaper.inc"' "$inc"; then
    if grep -q 'void DrawHomeBand(' "$(dirname "$inc")/h4-wallpaper.inc"; then
        echo '#define H4_TEST_HOME_BAND' >>"$tmp/check.cpp"
    fi
    if grep -q '^inline void PaintBars(' "$inc"; then
        echo '#define H4_TEST_LIFT' >>"$tmp/check.cpp"
    fi
    if grep -q 'h4::OverlayPanel(' "$inc"; then
        echo '#define H4_TEST_TRANSITIONS' >>"$tmp/check.cpp"
    fi
    if grep -q 'overlay_top, taskbar_top' "$inc"; then
        echo '#define H4_TEST_KEYBOARD' >>"$tmp/check.cpp"
    fi
    if grep -q 'overlay_top, taskbar_top, scale' "$inc"; then
        echo '#define H4_TEST_SCALE' >>"$tmp/check.cpp"
    fi
    if grep -q 'status == 1, opacity' "$inc"; then
        echo '#define H4_TEST_LAUNCH' >>"$tmp/check.cpp"
    fi
    if grep -q 'lower_scaler' "$inc"; then
        echo '#define H4_TEST_RESTORE' >>"$tmp/check.cpp"
    fi
    if grep -q 'J72Flat frame' "$inc"; then
        echo '#define H4_TEST_FLAT_FADE' >>"$tmp/check.cpp"
    fi
    if grep -q 'J72Fade shared frame' "$inc"; then
        echo '#define H4_TEST_PARALLEL_FADE' >>"$tmp/check.cpp"
        echo '#define H4_TEST_SOLID' >>"$tmp/check.cpp"
    elif grep -q 'status == 1, opacity, raised);' "$inc"; then
        echo '#define H4_TEST_SOLID' >>"$tmp/check.cpp"
    fi
    if grep -q '^#include "h4-still-rows.inc"' "$inc"; then
        echo '#define H4_TEST_STILL' >>"$tmp/check.cpp"
        cat "$src/test-h4-still.cpp" >>"$tmp/check.cpp"
    fi
    if grep -q '^#include "h4-scroll-tiles.inc"' "$inc"; then
        echo '#define H4_TEST_SCROLL_TILES' >>"$tmp/check.cpp"
        cat "$src/test-h4-scroll-tiles.cpp" >>"$tmp/check.cpp"
    fi
    cat "$src/test-h4-home.cpp" >>"$tmp/check.cpp"
    echo >>"$tmp/check.cpp"
fi
cat >> "$tmp/check.cpp" <<'CPP'
int main() {
#ifdef H4_TEST_SCROLL_TILES
    check_scroll_tiles();
#endif
#ifdef H4_TEST_STILL
    check_still();
#endif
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
    // Exercise each 16-pixel block independently, including a single
    // exception in every lane. Alpha zero alone cannot prove RGB is zero.
    for (unsigned j=0;j<n;j+=64) {
        auto *p=bar.data()+j;
        const unsigned mode=(j/64)%6, lane=(j/384)%16;
        if (mode<3) {
            std::fill_n(p,64,0);
            if (mode==1) p[4*lane+3]=1;
            if (mode==2) p[4*lane+(lane%3)]=250;
        } else {
            for (unsigned k=0;k<16;k++) p[4*k+3]=255;
            if (mode==4) p[4*lane+3]=254;
            if (mode==5) p[4*lane+3]=0;
        }
    }
    for (unsigned rows : {48u,234u,268u}) {
        std::fill(out.begin(),out.end(),0xaa);
        Paint(out.data()+64,app.data(),bar.data(),rows);
        for (unsigned i=0;i<rows*kStride;i+=4) {
            for (unsigned c=0;c<3;c++) {
                int ref=bar[i+c]+(app[i+c]*(255-bar[i+3])+127)/255;
                assert(out[64+i+2-c]==std::min(255,ref));
            }
            assert(out[64+i+3]==255);
        }
        for (unsigned i=0;i<64;++i) assert(out[i]==0xaa);
        for (unsigned i=64+rows*kStride;i<out.size();++i) assert(out[i]==0xaa);
    }
    puts("PASS transparent, opaque and mixed bar blocks including invalid RGB and single-lane exceptions");
    puts("PASS ARM64 premultiplied blend, channel order, opacity and guard bytes");
}
CPP
g++ -pthread -Wall -Wextra -Werror -O2 -I"$(dirname "$inc")" -std=c++17 "$tmp/check.cpp" -o "$tmp/check"
"$tmp/check"
