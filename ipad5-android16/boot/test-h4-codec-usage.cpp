// Compile with the patched source's decision method as a test include.
#include <cassert>
#include <cstdint>
#include <set>
#include <string>
#include <vector>
#include "mode.inc"
#include "h4-codec-usage.cpp"
struct C2ResourcesNeededTuning { static constexpr unsigned PARAM_TYPE = 0x60010821; };
struct C2Param { using Index = unsigned; };
struct Config {
    bool mReflector;
    std::vector<unsigned> mParamDescs;
    std::set<unsigned> mSupportedIndices;
    #include "decision.inc"
};
static unsigned messages;
extern "C" int codecLog(int, const char*, const char*, ...) {
    ++messages;
    return 0;
}
int main() {
    constexpr unsigned usage = 0x5200081c, resources = 0x60010821;
    unsigned count = 0;
    for (auto name : {"c2.android.vorbis.decoder", "c2.android.hevc.decoder",
                      "c2.android.vorbis.decoder.secure", "c2.android.vorbis.encoder"}) {
        for (bool known : {false, true}) for (unsigned mask = 0; mask < 8; ++mask) {
            Config config{known, {}, {}};
            if (mask & 1) config.mParamDescs.push_back(usage);
            if (mask & 2) config.mParamDescs.push_back(resources);
            if (mask & 4) config.mParamDescs.push_back(0x5200081d);
            Word descriptors[6]{}, channel[33]{};
            unsigned i = 0;
            for (auto& index : config.mParamDescs) {
                config.mSupportedIndices.insert(index);
                descriptors[i] = Word(&index);
                i += 2;
            }
            Word table[] = {Word(descriptors), Word(descriptors + i), Word(descriptors + 6), known};
            std::string tagged = std::string(name) + "#996";
            channel[32] = Word(tagged.c_str());
            for (unsigned index : {usage, resources}) {
                bool target = std::string(name) == "c2.android.vorbis.decoder";
#ifdef H4_VIDEO
                target |= std::string(name) == "c2.android.hevc.decoder" && index == resources;
#endif
                bool expected = target && known && mask && !(mask & (index == usage ? 1 : 2));
                messages = 0;
#ifdef H4_VIDEO
                assert(config.missingSoftwareTuning(name, index) == expected);
#else
                assert(config.missingVorbisTuning(name, index) == expected);
#endif
                assert(missing(Word(table), Word(channel), index) == unsigned(expected));
                assert(messages == unsigned(expected));
                ++count;
            }
        }
    }
    assert(count == 128);
    assert(missing(0, 0, usage) == 0);
}
