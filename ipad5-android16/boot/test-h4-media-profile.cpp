// Freestanding ARM64 VM test. Replay the two linked regions from libstagefright.
struct Codec {
    unsigned char prefix[0x1e0];
    unsigned domain;
};
struct Format {
    Codec* codec;
    unsigned fields;
    unsigned count;
    unsigned requests;
    bool applyDefault;
};
static_assert(__builtin_offsetof(Codec, domain) == 0x1e0);
extern "C" void replay(Codec*, Format*, const void* const*, unsigned);
#ifdef H4_VIDEO
constexpr bool video = true;
#else
constexpr bool video = false;
#endif
extern "C" __attribute__((section(".profile_target"))) void record(Codec* codec, Format* format, bool flag) {
    if (codec != format->codec) return;
    format->count++;
    format->applyDefault = flag;
    if (flag || format->fields) format->requests++;
}

static int test() {
    Codec codec;
    for (unsigned domain = 0; domain <= 3; ++domain) {
        codec.domain = domain;
        for (unsigned fields = 0; fields <= 3; ++fields) {
            Format fmt{&codec, fields, 0, 0, false};
            for (unsigned display = 0; display < (video ? 2u : 1u); ++display) {
                const void* surface = display ? &codec : nullptr;
                for (unsigned flags = 0; flags < (video ? 16u : 1u); ++flags) {
                    fmt.count = fmt.requests = 0;
                    replay(&codec, &fmt, &surface, flags);
                    bool automatic = domain != 2 && !(video && domain == 1 && !display && !flags);
                    if (fmt.count != 1 || codec.domain != domain) return 1;
                    if (fmt.applyDefault != automatic) return 2;
                    if (fmt.requests != (automatic || fields)) return 3;
                }
            }
        }
    }
    return 0;
}
extern "C" void _start() {
    register long status asm("x0") = test();
    register long exitNumber asm("x8") = 93;
    asm volatile("svc #0" : : "r"(status), "r"(exitNumber) : "memory");
    __builtin_unreachable();
}
