// H4 VM only. The pin in build-h4-pcm-apex.py fixes the ARM64 layout.
// Compile the patched StreamPrimary::refinePosition against the two fields
// the original service reads. Keep the live ALSA implementation and ABI.
struct Position;
struct StreamAlsa {
    unsigned char prefix[0xd8];
    void* begin;
    void* end;
};
struct StreamPrimary : StreamAlsa {
    unsigned char pad[0x1d4 - sizeof(StreamAlsa)];
    bool mCurrUseJ72sPcm;
    int refinePosition(Position*) asm("primary_position");
    int opened(Position*) asm("opened");
};
namespace android { using status_t = int; constexpr int OK = 0, NO_INIT = -19; }
namespace StreamDescriptor { using Position = ::Position; }

::android::status_t StreamPrimary::refinePosition(StreamDescriptor::Position* position) {
    if (mCurrUseJ72sPcm) return opened(position);
    return ::android::OK;
}

// Fit the two entry points in the original method and its adjusting thunk.
// The non-empty path tail-calls StreamAlsa::refinePosition with x0 and x1
// intact. The worker owns the proxy list throughout this check.
asm(R"(
.section .text.entry,"ax",%progbits
.global direct
direct:
    b primary_position
opened:
    ldp x8, x9, [x0, #0xd8]
    cmp x8, x9
    b.ne alsa_position
    mov w0, #-19
    ret
.global adjusted
adjusted:
    ldr x8, [x0]
    ldur x8, [x8, #-0x58]
    add x0, x0, x8
)");
