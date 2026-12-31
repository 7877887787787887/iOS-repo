// H4 ARM64 VM companion to h4-vorbis-capabilities.patch. Build only with the
// pinned sfplugin image. Its initialize() stores the reflector after a
// successful querySupportedParams and copies each descriptor's first word.
using Word = __UINTPTR_TYPE__;
template<class T>
static T load(Word p) {
    T value;
    __builtin_memcpy(&value, reinterpret_cast<const void*>(p), sizeof(value));
    return value;
}

static const char* vorbis(Word channel) {
    const char* name = load<const char*>(channel + 0x100);
    constexpr char match[] = "c2.android.vorbis.decoder#";
    if (!name) return nullptr;
    for (unsigned i = 0; i < sizeof(match) - 1; ++i)
        if (name[i] != match[i]) return nullptr;
    const char* suffix = name + sizeof(match) - 1;
    unsigned id = 0;
    for (unsigned i = 0; i <= 3; ++i) {
        if (!suffix[i]) return i && id < 997 ? name : nullptr;
        if (suffix[i] < '0' || suffix[i] > '9') return nullptr;
        id = 10 * id + (suffix[i] - '0');
    }
    return nullptr;
}

extern "C" int codecLog(int, const char*, const char*, ...);
extern "C" unsigned missing(Word config, Word channel, unsigned index) {
    if (!config || !channel) return 0;
    const char* name = vorbis(channel);
    if (!name || !load<Word>(config + 24)) return 0;
    Word begin = load<Word>(config), end = load<Word>(config + 8);
    if (!begin || begin >= end || (begin | end) % 8 ||
            (end - begin) % 16 || end - begin > 4096 * 16) return 0;
    for (Word p = begin; p < end; p += 16) {
        Word descriptor = load<Word>(p);
        if (!descriptor || load<unsigned>(descriptor) == index) return 0;
    }
    codecLog(3, "J72Codec", "[%s] absent index=%#x descriptors=%u",
             name, index, unsigned((end - begin) / 16));
    return 1;
}
