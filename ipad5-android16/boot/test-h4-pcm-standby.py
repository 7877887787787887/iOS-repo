"""Exercise the J72t primary stream's real methods against a host ALSA test double."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

BASE = Path("hardware/interfaces/audio/aidl/default")
CPP = BASE / "primary/StreamPrimary.cpp"
HEADER = BASE / "include/core-impl/StreamAlsa.h"
PATCH = Path(__file__).resolve().with_name("h4-pcm-standby.patch")

STUBS = r"""
#include <cassert>
#include <iostream>
#include <mutex>
#include <utility>
#include <vector>
namespace android {
using status_t = int;
constexpr int OK = 0, NO_INIT = -19;
long uptimeNanos() { return 0; }
}
#define LOG(x) std::cerr
struct StreamDescriptor { struct Position { long frames; }; };
int j72s_set_capture_switch(int, bool) { return 0; }
struct StreamAlsa {
    int openResult = 0, closeResult = 0, positionResult = 0;
    int calls = 0, closedQueries = 0;
    std::vector<int> mAlsaDeviceProxies;
    // ACCESSOR
    int start() { if (!openResult) mAlsaDeviceProxies = {1}; return openResult; }
    int standby() { if (!closeResult) mAlsaDeviceProxies.clear(); return closeResult; }
    void shutdown() { mAlsaDeviceProxies.clear(); }
    int refinePosition(StreamDescriptor::Position*) {
        ++calls;
        if (mAlsaDeviceProxies.empty()) { ++closedQueries; return android::NO_INIT; }
        return positionResult;
    }
};
struct StreamPrimary : StreamAlsa {
    StreamAlsa mStubDriver;
    std::mutex mLock;
    using Endpoint = std::pair<int, int>;
    const Endpoint kStubDeviceId{-1,-1};
    Endpoint mAlsaDeviceId{1,0}, mCurrAlsaDeviceId = kStubDeviceId;
    bool mIsInput = false, mCurrUseJ72sPcm = false, mUseJ72sPcm = true;
    bool mSkipNextTransfer = false;
    long mStartTimeNs = 0, mFramesSinceStart = 0;
    int mJ72sCaptureCard = -1;
    bool isStubStreamOnWorker() const { return mCurrAlsaDeviceId == kStubDeviceId; }
    int start();
    int standby();
    int refinePosition(StreamDescriptor::Position*);
    void closeJ72sCapture();
    void shutdown();
};
"""

EXERCISE = r"""
int main() {
    StreamDescriptor::Position p{123456};
    for (bool input : {false, true}) {
        StreamPrimary stream;
        stream.mIsInput = input;
        assert(stream.start() == 0);
        assert(stream.refinePosition(&p) == 0 && stream.calls == 1);
        stream.closeResult = -9;
        assert(stream.standby() == -9);
        assert(stream.refinePosition(&p) == 0 && stream.calls == 2);
        stream.closeResult = 0;
        assert(stream.standby() == 0);
        assert(stream.refinePosition(&p) == android::NO_INIT);
        assert(stream.closedQueries == (patched ? 0 : 1));
        stream.openResult = -11;
        assert(stream.start() == -11);
        assert(stream.refinePosition(&p) == android::NO_INIT);
        stream.openResult = 0;
        assert(stream.start() == 0);
        stream.positionResult = -5;
        assert(stream.refinePosition(&p) == -5);
        stream.positionResult = 0;
        assert(stream.refinePosition(&p) == 0);
        stream.shutdown();
        assert(stream.refinePosition(&p) == android::NO_INIT);
        assert(stream.closedQueries == (patched ? 0 : 3));
        assert(p.frames == 123456);
        stream.mAlsaDeviceId = stream.kStubDeviceId;
        stream.mUseJ72sPcm = false;
        assert(stream.start() == 0 && stream.refinePosition(&p) == 0);
    }
}
"""


def exercise(root, patched):
    source = (root / CPP).read_text()
    snippets = []
    for name in ("standby", "start", "refinePosition", "closeJ72sCapture", "shutdown"):
        begin = source.index("StreamPrimary::" + name + "(")
        snippets.append(source[source.rindex("\n", 0, begin) + 1:source.index("\n}", begin) + 2])
    methods = [line for line in (root / HEADER).read_text().splitlines() if "hasOpenAlsaDevice" in line]
    if len(methods) != int(patched):
        raise ValueError("Unexpected ALSA device accessor")
    fixture = STUBS.replace("// ACCESSOR", "".join(methods)) + "\n".join(snippets) + "\n"
    fixture += "constexpr bool patched = " + str(patched).lower() + ";\n" + EXERCISE
    binary = root / ("updated" if patched else "control")
    subprocess.run(["c++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-x", "c++",
                    "-", "-o", binary], input=fixture, text=True, check=True)
    subprocess.run([binary], check=True)


def test(aosp):
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        for file in (CPP, HEADER):
            (root / file).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(aosp / file, root / file)
        exercise(root, False)
        subprocess.run(["patch", "--batch", "--fuzz=0", "-p1", "-i", PATCH], cwd=root, check=True)
        exercise(root, True)
    print("PASS primary stream standby, failure, reopen, shutdown and stub route (host double)")


if __name__ == "__main__":
    test(Path(sys.argv[1]))
