// Freestanding ARM64 test. Link the same position method as the H4 guest.
// Replace only the delegated ALSA query with a counting test double.
struct Device {
    unsigned char prefix[0xd8];
    void* begin;
    void* end;
    unsigned char pad[0x1d4 - 0xe8];
    unsigned char selected;
    unsigned char alignment[3];
    long* table;
};
static_assert(__builtin_offsetof(Device, selected) == 0x1d4);
static_assert(__builtin_offsetof(Device, table) == 0x1d8);
struct Position {
    Device* expected;
    int calls;
    int result;
};
extern "C" int direct(void*, Position*);
extern "C" int adjusted(void*, Position*);
extern "C" __attribute__((section(".alsa"))) int alsa_position(Device* device, Position* p) {
    if (p->expected != device) return -99;
    ++p->calls;
    return p->result;
}

static int test() {
    Device d;
    long adjustment[12];
    adjustment[0] = -0x1d8;
    d.table = adjustment + 11;
    Position p{&d, 0, -5};
    for (int i = 0; i < 2; ++i) {
        auto query = i ? adjusted : direct;
        void* object = i ? static_cast<void*>(&d.table) : static_cast<void*>(&d);
        d.selected = 0;
        d.begin = d.end = nullptr;
        p.calls = 0;
        if (query(object, &p) != 0 || p.calls) return 1;
        d.selected = 1;
        if (query(object, &p) != -19 || p.calls) return 2;
        d.begin = adjustment;
        d.end = adjustment + 1;
        p.result = 0;
        if (query(object, &p) != 0 || p.calls != 1) return 3;
        d.end = d.begin;  // clear() leaves allocated storage in place
        if (query(object, &p) != -19 || p.calls != 1) return 4;
        d.end = adjustment + 1;
        p.result = -5;
        if (query(object, &p) != -5 || p.calls != 2) return 5;
        d.selected = 0;
        if (query(object, &p) != 0 || p.calls != 2) return 6;
    }
    return 0;
}
extern "C" void _start() {
    register long status asm("x0") = test();
    register long exitNumber asm("x8") = 93;
    asm volatile("svc #0" : : "r"(status), "r"(exitNumber) : "memory");
    __builtin_unreachable();
}
