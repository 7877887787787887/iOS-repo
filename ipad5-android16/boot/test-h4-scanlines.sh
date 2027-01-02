#!/usr/bin/env bash
# Compare actual serial and optimized composer routines on an ARM64 host.
set -euo pipefail
flags=()
if [[ ${1:-} == --shade ]]; then
    flags+=(-DH4_SHADE)
    shift
    set -- --bands "$@"
fi
if [[ ${1:-} == --bands ]]; then
    flags+=(-DH4_BANDS -pthread)
    shift
fi
if [[ $# != 2 ]]; then
    echo "Usage: $0 [--bands|--shade] BASELINE_HWC2_DIRECTORY CANDIDATE_HWC2_DIRECTORY" >&2
    exit 2
fi
tmp=$(mktemp -d)
trap 'rm -f "$tmp"/{check,check.cpp,baseline.inc,candidate.inc}; rmdir "$tmp"' EXIT
extract() {
    local src=$1
    sed -n '/^inline uint8x16_t Over(/,/^inline bool Wallpaper(/{ /^inline bool Wallpaper(/!p; }' "$src/h4-direct.inc" |
        sed '/^#include "h4-wallpaper.inc"$/d'
    while IFS= read -r line || [[ -n $line ]]; do
        case "$line" in
            '#include "h4-scale.inc"') cat "$src/h4-scale.inc";echo ;;
            '#include "h4-bands.inc"') cat "$src/h4-bands.inc";echo ;;
            *) printf '%s\n' "$line" ;;
        esac
    done < "$src/h4-wallpaper.inc"
}
extract "$1" > "$tmp/baseline.inc"
extract "$2" > "$tmp/candidate.inc"
if (( ${#flags[@]} )); then
    grep -q 'struct LaunchScale' "$tmp/baseline.inc"
    marker='worker.Run(rows)'
else
    marker='fetch(tap.first)'
fi
grep -Fq "$marker" "$tmp/candidate.inc"
if grep -Fq "$marker" "$tmp/baseline.inc"; then exit 1; fi
cat > "$tmp/check.cpp" <<'CPP'
#include <algorithm>
#include <arm_neon.h>
#include <atomic>
#include <condition_variable>
#include <mutex>
#include <pthread.h>
#include <cassert>
#include <chrono>
#include <cstdio>
#include <vector>

constexpr unsigned kW=1536, kH=2048, kStride=kW*4;
namespace base {
#include "baseline.inc"
}
namespace next {
#include "candidate.inc"
}

int main() {
    constexpr unsigned n=kH*kStride;
    constexpr unsigned pad=64;
    std::vector<uint8_t> app(n), wall(2400*8704), status(48*kStride), bar(268*kStride), fg(n);
    std::vector<uint8_t> a(n+2*pad,0xed), b(n+2*pad,0xed);
    uint32_t state=57;
    for (auto *v : {&app, &wall, &status, &bar, &fg}) {
        for (auto& c : *v) {
            state=1664525u*state+1013904223u;
            c=state>>24;
        }
    }
    base::HomePainter old{};
    next::HomePainter current{};
    const float rects[][4]={{0,0,2160,2400},{62.75f,47.5f,2147,2372.25f},
                            {2159,2399,2160,2400},{0,0,1,1},{0,0,kW,kH}};
    std::vector<double> before, after;
    for (unsigned i=0;i<30;i++) {
        auto& r=rects[i%5];
        assert(old.Setup(r[0],r[1],r[2],r[3]));
        assert(current.Setup(r[0],r[1],r[2],r[3]));
        // Change the same backing memory between draws. Neither side may reuse old rows.
        for (unsigned y=0;y<2400;++y) wall[y*8704+(i*47)%kStride]^=255;
        const unsigned top=i%3==0?0:i%3==1?48:2047;
        auto draw=[&](auto& painter, auto& dest, auto& samples) {
            const auto start=std::chrono::steady_clock::now();
            painter.Draw(dest.data()+pad,wall.data(),app.data(),status.data(),
                         i%4==0?nullptr:bar.data(),i%2?fg.data():nullptr,top,i%2?1780:1814);
            if (i%5 < 2) samples.push_back(std::chrono::duration<double,std::milli>(
                std::chrono::steady_clock::now()-start).count());
        };
        if (i%2) {draw(old,a,before);draw(current,b,after);}
        else {draw(current,b,after);draw(old,a,before);}
        assert(a==b);
        for (unsigned j=0;j<pad;++j) assert(b[j]==0xed && b[n+pad+j]==0xed);
    }
#ifdef H4_BANDS
    base::LaunchScale serial{};
    next::LaunchScale parallel{};
    unsigned shared=0;
    for (int frame=0;frame<32;++frame) {
        const int x=(frame*47)%193, y=(4*x+1)/3;
        const bool pair=frame%3==1;
        const float alpha=pair ? 1.f : (frame%7)/6.f;
        assert(serial.Setup(x,y,kW-x,kH-y,alpha));
        assert(parallel.Setup(x,y,kW-x,kH-y,alpha));
        if (frame==16) std::fill(fg.begin(),fg.end(),255);
        // Single byte changes on either side of every scheduling boundary.
        for (unsigned r=64;r<kH;r+=64) {
            fg[r*kStride-1]^=105;
            fg[r*kStride+frame]^=201;
        }
        const auto *lower=pair?app.data():nullptr;
        old.Draw(a.data()+pad,wall.data(),app.data(),status.data(),bar.data(),
                 fg.data(),0,1780,&serial,lower);
        auto taken=current.Draw(b.data()+pad,wall.data(),app.data(),status.data(),bar.data(),
                                fg.data(),0,1780,&parallel,lower);
        if (taken && taken<32) ++shared;
        assert(a==b);
        for (unsigned j=0;j<pad;++j) assert(b[j]==0xed && b[n+pad+j]==0xed);
    }
    assert(shared);
    printf("PASS 32 exact scaled panels including paired layers, %u shared draws\n",shared);
#endif
#ifdef H4_SHADE
    std::vector<uint8_t> transparent(n);
    // Generate wallpaper, optional lower app and status with the serial painter.
    // Independently layer the shade and bottom bar in scalar BGRA order.
    auto over=[](unsigned bg, const uint8_t* layer, unsigned channel) {
        return std::min(255u,layer[2-channel]+(bg*(255-layer[3])+127)/255);
    };
    for (unsigned i=0;i<n;i+=64) {
        for (unsigned j=3;j<16;j+=4) fg[i+j]=255;
        std::fill_n(fg.data()+i+16,16,0);
        fg[i+47]=254;
    }
    unsigned locks=0;
    for (unsigned i=0;i<15;++i) {
        auto& r=rects[i%5];
        assert(old.Setup(r[0],r[1],r[2],r[3]));
        assert(current.Setup(r[0],r[1],r[2],r[3]));
        unsigned y0=i%3==0?kH:i%3==1?1796:1814;
        auto* lower=i%2 && y0!=kH?app.data():nullptr;
        old.Draw(a.data()+pad,wall.data(),lower?lower:transparent.data(),status.data(),nullptr);
        for (unsigned off=0;off<n;off+=4) {
            for (unsigned ch=0;ch<3;++ch) {
                auto pixel=over(a[pad+off+ch],fg.data()+off,ch);
                if (off>=y0*kStride) pixel=over(pixel,bar.data()+(off-y0*kStride),ch);
                a[pad+off+ch]=pixel;
            }
        }
        auto taken=current.DrawShade(b.data()+pad,wall.data(),lower,status.data(),
                                     fg.data(),y0==kH?nullptr:bar.data(),y0);
        if (taken && taken<32) ++locks;
        assert(a==b);
        for (unsigned j=0;j<pad;++j) assert(b[j]==0xed && b[n+pad+j]==0xed);
    }
    assert(locks);
    printf("PASS 15 exact shade panels, %u shared draws\n",locks);
#endif
    for (unsigned rows : {48u,234u,268u}) {
        for (unsigned i=0;i<rows*kStride;i+=64) {
            const auto mode=i/64%4;
            if (mode==0) std::fill_n(bar.data()+i,64,0);
            if (mode==1) for (unsigned k=3;k<64;k+=4) bar[i+k]=255;
        }
        base::Paint(a.data()+pad,app.data(),bar.data(),rows);
        next::Paint(b.data()+pad,app.data(),bar.data(),rows);
        assert(a==b);
    }
    std::sort(before.begin(),before.end());
    std::sort(after.begin(),after.end());
    auto median=[](const auto& v){return (v[v.size()/2-1]+v[v.size()/2])/2;};
    printf("PASS 30 exact panels and three bar sizes. Large-crop median %.3f -> %.3f ms (%zu pairs)\n",
           median(before),median(after),before.size());
}
CPP
"${CXX:-clang++}" "${flags[@]}" -Wall -Wextra -Werror -std=c++20 -O2 "$tmp/check.cpp" -o "$tmp/check"
"$tmp/check"
