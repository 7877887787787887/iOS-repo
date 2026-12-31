"""Compile the actual AOSP write loop with a deterministic clock and FIFO."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile


STUBS = r"""
#include <cassert>
#include <cstdint>
#include <ctime>
#include <cstdio>
#include <sys/types.h>
#include <vector>
#include <algorithm>
#define CC_UNLIKELY(x) (x)
#define ALOG_ASSERT(...)
#define ALOGE_IF(...)
#define NEGOTIATE (-11)
#define Format_sampleRate(x) 48000

static int64_t now;
static bool clockFailure, interrupt;
static int gettime(int, timespec* ts) {
    if (clockFailure) return -1;
    *ts = {now / 1000000000LL, now % 1000000000LL};
    return 0;
}
static int sleepFor(const timespec* req, timespec*) {
    assert(req->tv_nsec > 0 && req->tv_nsec < 1000000000);
    now += interrupt ? 1000000L : req->tv_nsec;
    return interrupt ? -1 : 0;
}
#define clock_gettime gettime
#define nanosleep sleepFor
struct Fifo {
    std::vector<ssize_t> grants;
    int calls = 0;
    size_t offset = 0;
    ssize_t write(const void* ptr, size_t count) {
        assert(++calls < 1024);
        if (grants.empty()) return 0;
        auto n = grants.front();
        grants.erase(grants.begin());
        if (n < 0) return n;
        assert((size_t)n <= count);
        auto p = static_cast<const uint32_t*>(ptr);
        for (ssize_t i = 0; i < n; ++i) assert(p[i] == offset + i);
        offset += n;
        return n;
    }
    ssize_t available() const { return 4096 - offset; }
};
struct MonoPipe {
    bool mNegotiated = true, mWriteTsValid = false;
    bool mWriteCanBlock = true, mIsShutdown = false;
    timespec mWriteTs{};
    size_t mFrameSize = 4, mMaxFrames = 4096, mSetpoint = 2816, mFramesWritten = 0;
    Fifo mFifoWriter;
    ssize_t write(const void*, size_t);
};
"""

TEST = r"""
int main() {
    uint32_t buf[4096];
    for (unsigned i = 0; i < 4096; ++i) buf[i] = i;
    const long limit = 180000000L + 4096L * 1000000000L / 48000;
    MonoPipe s;
    s.mFifoWriter.grants = {4096};
    assert(s.write(buf, 4096) == 4096 && now == 80000000L);
    now = 0;
    s = {};
    assert(s.write(buf, 4096) == 0 && now == limit && s.mFramesWritten == 0);
    const auto stall = now;
    s.mFifoWriter.grants = {1024};
    assert(s.write(buf, 4096) == 1024 && now == stall + limit && s.mFramesWritten == 1024);
    s = {};
    s.mFifoWriter.grants = {1024, 0, 3072};
    assert(s.write(buf, 4096) == 4096 && s.mFramesWritten == 4096 && s.mFifoWriter.calls == 3);
    s = {};
    s.mFifoWriter.grants = {0, 4096};
    s.mWriteCanBlock = false;
    assert(s.write(buf, 4096) == 0 && s.mFifoWriter.calls == 1);
    s = {};
    s.mFifoWriter.grants = {-5};
    assert(s.write(buf, 4096) == -5 && !s.mFramesWritten);
    s = {};
    s.mIsShutdown = true;
    assert(s.write(buf, 4096) == 0 && s.mFifoWriter.calls == 1);
    s = {};
    clockFailure = true;
    assert(s.write(buf, 4096) == 0 && s.mFifoWriter.calls == 1);
    s = {};
    clockFailure = false;
    interrupt = true;
    auto start = now;
    assert(s.write(buf, 4096) == 0 && now - start < limit + 1000000L);
    printf("PASS 9 MonoPipe cases including stall deadline %ld ns\n", limit);
}
"""


CLOCK_TEST = r"""
    interrupt = false;
    now = 0;
    s = {};
    const long burst = 4096L * 1000000000L / 48000;
    for (int i = 0; i < 375; ++i) {
        s.mFifoWriter.offset = 0;
        s.mFifoWriter.grants = {4096};
        if (i) now += (i % 5) * 1000000L;
        assert(s.write(buf, 4096) == 4096);
        if (i == 23) assert(now == 24 * 80000000L);
    }
    assert(s.mFramesWritten == 1536000 && now == 24 * 80000000L + 351 * burst);
    now += 500000000L;
    start = now;
    s.mFifoWriter.offset = 0;
    s.mFifoWriter.grants = {1024, 0, 3072};
    assert(s.write(buf, 4096) == 4096 && now == start + burst);
    interrupt = true;
    start = now;
    s.mFifoWriter.offset = 0;
    s.mFifoWriter.grants = {4096};
    assert(s.write(buf, 4096) == 4096 && now - start >= burst && now - start < burst + 1000000L);
    interrupt = false;
    now = 0;
    s = {};
    for (int i = 0; i < 95; ++i) {
        s.mFifoWriter.offset = 0;
        s.mFifoWriter.grants = {1024};
        assert(s.write(buf, 1024) == 1024);
    }
    s.mFifoWriter.offset = 0;
    s.mFifoWriter.grants = {4096};
    assert(s.write(buf, 4096) == 4096 && now == 96 * 20000000L + 64000000L);
    printf("PASS clocked stream, delayed partial transfer, interruption and priming boundary\n");
"""


RESUME_TEST = r"""
    // After a long pause, queue one burst without an extra sleep.
    // The next deadline still includes the two short FIFO waits.
    start = now;
    s.mFifoWriter.offset = 0;
    s.mFifoWriter.grants = {4096};
    assert(s.write(buf, 4096) == 4096 && now == start + burst - 2000000L);
    start = now;
    now += 125000000L;
    for (int i = 0; i < 2; ++i) {
        s.mFifoWriter.offset = 0;
        s.mFifoWriter.grants = {4096};
        assert(s.write(buf, 4096) == 4096);
    }
    assert(now == start + 2 * burst);
    now += 700000000L;
    start = now;
    for (int i = 0; i < 375; ++i) {
        s.mFifoWriter.offset = 0;
        s.mFifoWriter.grants = {4096};
        assert(s.write(buf, 4096) == 4096);
        if (i == 0) assert(now == start);
    }
    assert(now == start + 374 * burst);
    printf("PASS bounded one-burst restart and catch-up after 125 ms delay\n");
"""


STEADY_TEST = r"""
    interrupt = false;
    now = 0;
    s = {};
    const long burst = 4096L * 1000000000L / 48000;
    const long ramp = 3968L * 1000000000L / 48000;
    for (int i = 0; i < 375; ++i) {
        s.mFifoWriter.offset = 0;
        s.mFifoWriter.grants = {4096};
        if (i == 95) now += 125000000L;
        assert(s.write(buf, 4096) == 4096);
        if (i < 8) assert(now == (i + 1) * ramp);
        else if (i != 95) assert(now == 8 * ramp + (i - 7) * burst);
    }
    assert(s.mFramesWritten == 1536000);
    now += 500000000L;
    start = now;
    for (int i = 0; i < 375; ++i) {
        s.mFifoWriter.offset = 0;
        s.mFifoWriter.calls = 0;
        s.mFifoWriter.grants = {1024, 0, 3072};
        assert(s.write(buf, 4096) == 4096 && now == start + (i + 1) * burst);
        assert(s.mFifoWriter.calls == 3);
    }
    // Only the first quarter of the write that crosses 32768 is primed.
    s = {};
    now = 0;
    for (int i = 0; i < 31; ++i) {
        s.mFifoWriter.offset = 0;
        s.mFifoWriter.grants = {1024};
        assert(s.write(buf, 1024) == 1024);
    }
    s.mFifoWriter.offset = 0;
    s.mFifoWriter.grants = {4096};
    assert(s.write(buf, 4096) == 4096);
    assert(now == 31 * (992L * 1000000000L / 48000) + 4064L * 1000000000L / 48000);
    printf("PASS steady initial lead, catch-up, idle pacing and priming boundary\n");
}
"""


REPRIME_TEST = r"""
    for (int n : {1, 256, 1024, 4096}) {
        now += 500000000L;
        start = now;
        s.mFifoWriter.offset = 0;
        s.mFifoWriter.grants = {n};
        assert(s.write(buf, n) == n);
        assert(now == start + (n - n/4) * 1000000000L / 48000);
        start = now;
        s.mFifoWriter.offset = 0;
        s.mFifoWriter.grants = {4096};
        assert(s.write(buf, 4096) == 4096 && now == start + burst);
    }
    printf("PASS bounded one-period lead on reused route and no repeated credit\n");
}
"""


def test(aosp):
    source = aosp / "frameworks/av/media/libnbaio/MonoPipe.cpp"
    body = source.read_bytes()
    if hashlib.sha256(body).hexdigest() != "540e90b2fdedf76d6178529eca1db8c9f3703d1709c63ad88c721f36927daf7e":
        raise ValueError("Unexpected AOSP source")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "MonoPipe.cpp").write_bytes(body)
        clock_cases = TEST.rstrip()[:-1] + CLOCK_TEST
        resume_cases = clock_cases.replace(
            "now == start + burst);", "now == start + 2000000L);" + RESUME_TEST)
        steady_cases = TEST.rstrip()[:-1].replace("now == 80000000L", "now == 82666666L") + STEADY_TEST
        reprime = steady_cases.rstrip()[:-1].replace(
            "start + (i + 1) * burst", "start + 64000000L + i * burst") + REPRIME_TEST
        for patch, cases in [("h4-monopipe.patch", TEST),
                             ("h4-monopipe-clock.patch", clock_cases + "}"),
                             ("h4-monopipe-resume.patch", resume_cases + "}"),
                             ("h4-monopipe-steady.patch", steady_cases),
                             ("h4-monopipe-reprime.patch", reprime)]:
            subprocess.run(["patch", "-p1", "--batch", "--fuzz=0"], cwd=root, check=True,
                           input=Path(__file__).with_name(patch).read_bytes())
            data = (root / "MonoPipe.cpp").read_text()
            method = data[data.index("ssize_t MonoPipe::write("):data.index("void MonoPipe::setAvgFrames(")]
            (root / "test.cpp").write_text(STUBS + method + cases)
            subprocess.run(["c++", "-std=c++20", "-O2", "-o", "test", "test.cpp"], cwd=root, check=True)
            subprocess.run([root / "test"], timeout=5, check=True)


if __name__ == "__main__":
    test(Path(sys.argv[1]))
