"""Run the patched HWC3 methods against simulated valid and missing displays."""
from pathlib import Path
import subprocess
import sys
import tempfile


def method(text, name):
    start = "ndk::ScopedAStatus ComposerClient::" + name + "("
    if text.count(start) != 1:
        raise ValueError("Unexpected HWC3 method count")
    pos = text.index(start)
    return text[pos:text.index("\n}", pos) + 2]


source = Path(sys.argv[1], "src/hwc3/ComposerClient.cpp").read_text()
fixture = """
#include <cassert>
#include <cstdint>
#include <mutex>
#include <optional>
namespace common { struct DisplayDecorationSupport {}; }
namespace ndk {
struct ScopedAStatus {
    int result;
    static ScopedAStatus ok() { return {0}; }
};
}
namespace hwc3 { enum class Error { kBadDisplay = 3 }; }
ndk::ScopedAStatus ToBinderStatus(hwc3::Error e) { return {int(e)}; }
struct Resource {
    std::mutex lock;
    Resource& GetResMan() { return *this; }
    std::mutex& GetMainLock() { return lock; }
};
struct ComposerClient {
    Resource resource;
    Resource* hwc_ = &resource;
    Resource* GetDisplay(int64_t id) { return id == 7 ? hwc_ : nullptr; }
    ndk::ScopedAStatus getDisplayDecorationSupport(
        int64_t, std::optional<common::DisplayDecorationSupport>*);
    ndk::ScopedAStatus getMaxLayerPictureProfiles(int64_t, int32_t*);
};
"""
fixture += method(source, "getDisplayDecorationSupport") + "\n"
fixture += method(source, "getMaxLayerPictureProfiles") + "\n"
fixture += """
int main() {
    ComposerClient client;
    for (int i = 0; i != 2; ++i) {
        std::optional<common::DisplayDecorationSupport> decor(std::in_place);
        int32_t count = 12;
        assert(client.getDisplayDecorationSupport(-1, &decor).result == 3 && decor);
        assert(client.getMaxLayerPictureProfiles(11, &count).result == 3 && count == 12);
        assert(client.getDisplayDecorationSupport(7, &decor).result == 0 && !decor);
        assert(client.getMaxLayerPictureProfiles(7, &count).result == 0 && count == 0);
    }
}
"""
with tempfile.TemporaryDirectory() as directory:
    exe = Path(directory, "test")
    subprocess.run(["c++", "-std=c++17", "-Wall", "-Werror", "-x", "c++", "-", "-o", exe],
                   input=fixture, text=True, check=True)
    subprocess.run([exe], check=True, timeout=5)
print("PASS no decoration or picture profiles, invalid display errors retained")
