"""Exercise the driver's vm_pointer and vm_ack with Java samples in a host ring."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


HEADER = r"""
#include <stdint.h>
#include <stdio.h>
#include <assert.h>
#include <stdlib.h>
#define READ_ONCE(x) (x)
#define SNDRV_PCM_STREAM_PLAYBACK 0
typedef unsigned long snd_pcm_uframes_t;
typedef uint32_t u32;
typedef uint64_t u64;
typedef int16_t s16;
typedef int64_t s64;
#define atomic_read(p) (*(p))
static u64 now_us;
#define USEC_PER_SEC 1000000
#define ktime_get() now_us
#define ktime_us_delta(now,base) ((now) - (base))
static u64 div_u64(u64 value, u32 divisor) { return value / divisor; }
static u64 div_u64_rem(u64 value, u32 divisor, u32 *remainder) {
    *remainder = value % divisor;
    return value / divisor;
}
struct stream {
    u64 base, last_us, max_gap_us, gap_end_us, min_at_us;
    s64 min_lead;
    unsigned int refills;
    int running;
    unsigned long inspected, marks[3], first_stamp, last_stamp;
    u32 left, right, valid, ids, hits, stamps, errors;
};
struct pos { unsigned long appl_ptr; };
struct snd_pcm_runtime {
    struct stream *private_data;
    struct pos *control;
    s16 *dma_area;
    unsigned long buffer_size;
    u32 period_size, rate;
};
struct snd_pcm_substream { struct snd_pcm_runtime *runtime; int stream; };
"""


MAIN = r"""
static void test_refill(void) {
    struct stream s = { .running = 1 };
    struct pos c = { .appl_ptr = 8192 };
    s16 ring[2048] = {0};
    struct snd_pcm_runtime rt = { &s, &c, ring, 1024, 256, 48000 };
    struct snd_pcm_substream sub = { &rt, 0 };
    s.inspected = c.appl_ptr;
    now_us = 85000;
    assert(vm_ack(&sub) == 0 && s.refills == 0);
    c.appl_ptr += 1024;
    assert(vm_ack(&sub) == 0 && s.refills == 1 && s.min_lead == 4112);
    now_us = 193000;
    c.appl_ptr += 1024;
    assert(vm_ack(&sub) == 0 && s.refills == 2 && s.min_lead == -48);
    assert(s.max_gap_us == 108000 && s.gap_end_us == 193000 && s.min_at_us == 193000);
    s.running = 0;
    c.appl_ptr += 1024;
    assert(vm_ack(&sub) == 0 && s.refills == 2);
}

static void test_pointer(void) {
    struct stream s = { .base = 123456789 };
    struct snd_pcm_runtime rt = { .private_data = &s, .buffer_size = 16384,
                                  .period_size = 4096, .rate = 48000 };
    struct snd_pcm_substream sub = { &rt, SNDRV_PCM_STREAM_PLAYBACK };
    now_us = s.base + 85333;
    assert(vm_pointer(&sub) == 0);
    sub.stream = 1;
    assert(vm_pointer(&sub) == 4095);
    sub.stream = SNDRV_PCM_STREAM_PLAYBACK;
    now_us++;
    assert(vm_pointer(&sub) == 4096);
    now_us = s.base + 256000;
    assert(vm_pointer(&sub) == 12288);
    now_us = s.base + 341334;
    assert(vm_pointer(&sub) == 0);
    now_us = s.base + 32000000;
    assert(vm_pointer(&sub) == 12288);
    rt.period_size = 2048;
    now_us = s.base + 42666;
    assert(vm_pointer(&sub) == 0);
    now_us++;
    assert(vm_pointer(&sub) == 2048);
    now_us = s.base + 341333;
    assert(vm_pointer(&sub) == 14336);
    now_us++;
    assert(vm_pointer(&sub) == 0);
    rt.buffer_size = 12288;
    now_us = s.base + 255999;
    assert(vm_pointer(&sub) == 10240);
    now_us++;
    assert(vm_pointer(&sub) == 0);
    now_us = s.base + 31999999;
    assert(vm_pointer(&sub) == 10240);
    now_us++;
    assert(vm_pointer(&sub) == 0);
    rt.buffer_size = 16384;
    rt.period_size = 1024;
    now_us = s.base + 21333;
    assert(vm_pointer(&sub) == 0);
    now_us++;
    assert(vm_pointer(&sub) == 1024);
    now_us = s.base + 341333;
    assert(vm_pointer(&sub) == 15360);
    now_us++;
    assert(vm_pointer(&sub) == 0);
    rt.buffer_size = 20480;
    now_us = s.base + 426666;
    assert(vm_pointer(&sub) == 19456);
    now_us++;
    assert(vm_pointer(&sub) == 0);
}
// Replay the streaming track with all three DMA ring sizes. Exercise
// full writes, repeated ring wrap and a late lost marker.
static void test_dma_ring(const s16 (*data)[2], u32 size, u32 period) {
    for (int drop = 0; drop <= 1; ++drop) {
        s16 ring[2 * 24576] = {0};
        struct stream s = {0};
        struct pos c = {0};
        struct snd_pcm_runtime rt = { &s, &c, ring, size, period, 48000 };
        struct snd_pcm_substream sub = { &rt, SNDRV_PCM_STREAM_PLAYBACK };
        for (int i = 0; i < 1536000; i++) {
            int left = 2 * (i % size);
            for (int ch = 0; ch < 2; ++ch) {
                int mixed = data[i][ch] / 4 + ((i + ch) % 255) - 127;
                if (drop && i / 12000 == 120 && i % 12000 == 6000)
                    mixed = 0; // Corrupt a single frame in the 121st marker.
                ring[left + ch] = mixed;
            }
            if ((i + 1) % 4096 == 0) {
                c.appl_ptr = i + 1;
                assert(vm_ack(&sub) == 0);
                assert(s.inspected == c.appl_ptr);
            }
        }
        assert(s.first_stamp == 6032 && s.last_stamp == 1530032);
        assert(s.stamps == (drop ? 127U : 128U));
        assert(s.errors == (drop ? 7U : 0U));
    }
}
int main(int argc, char **argv) {
    test_refill();
    test_pointer();
    assert(argc == 2);
    int frames = atoi(argv[1]);
    static s16 data[1536000][2];
    assert(frames > 0 && frames <= 1536000);
    assert(fread(data, sizeof(data[0]), frames, stdin) == (size_t)frames);
    int streaming = frames == 1536000;
    if (streaming) {
        test_dma_ring(data, 12288, 2048);
        test_dma_ring(data, 16384, 1024);
        test_dma_ring(data, 20480, 1024);
        test_dma_ring(data, 24576, 1024);
    }
    for (int mode = 0; mode < (streaming ? 9 : 6); ++mode) {
        s16 ring[514] = {0};
        struct stream s = {0};
        struct pos c = {0};
        struct snd_pcm_runtime rt = { &s, &c, ring, mode == 1 ? 47 : 257, 0, 48000 };
        struct snd_pcm_substream sub = { &rt, mode == 5 };
        for (int i = 0; i < frames; ++i) {
            int base = 2 * (i % rt.buffer_size);
            int source = i;
            if (i / 12000 == 41) {
                if (mode == 6) source -= 12000; // Duplicate a block.
                if (mode == 7) source -= 1;     // Shift one marker.
                if (mode == 8) source = 0;     // Drop one marker.
            }
            for (int ch = 0; ch < 2; ++ch) {
                int level = mode == 1 ? 64 : 1;
                ring[base + ch] = (mode == 2 || (mode == 3 && ch == 1)) ?
                    0 : data[source][mode == 4 ? 1-ch : ch] / level;
            }
            if (i % 29 == 0 || i == frames - 1) {
                c.appl_ptr = i + 1;
                assert(vm_ack(&sub) == 0);
                assert(vm_ack(&sub) == 0);
            }
        }
        if (mode >= 6) {
            assert(s.errors > 0 && s.stamps == (mode == 8 ? 127U : 128U));
            continue;
        }
        if (mode >= 2) {
            assert(!s.hits && !s.stamps);
            continue;
        }
        if (streaming) {
            assert(!s.hits && s.stamps == 128 && !s.errors);
            assert(s.first_stamp == 6032 && s.last_stamp == 1530032);
            continue;
        }
        assert(s.hits == 3 && s.ids == (frames == 24000 ? 0x123 : frames == 48000 ? 0x456 : 0x789));
        for (int j = 0; j < 3; ++j)
            assert(s.marks[j] == (unsigned long)(frames * (1 + 3*j) / 8 + 32));
        c.appl_ptr = mode ? c.appl_ptr - 1 : c.appl_ptr + rt.buffer_size + 1;
        assert(vm_ack(&sub) == 0 && s.hits == 4);
    }
}
"""


def verify(aosp):
    here = Path(__file__).resolve().parent
    java = aosp / "prebuilts/jdk/jdk21/linux-x86/bin"
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        for name in ("H4PcmProbe.java", "j72t-vm-pcm.c"):
            shutil.copyfile(here / name, work / name)
        for patch in ("counters", "repeat", "pattern", "stream", "dma", "timing"):
            subprocess.run(["patch", "-s", "-p1", "--batch", "--fuzz=0"], cwd=work, check=True,
                           input=(here / f"h4-pcm-{patch}.patch").read_bytes())
        src = (work / "H4PcmProbe.java").read_text()
        start = src.index("byte[] samples")
        body = src[start:src.index("int wrote =", start)]
        stamp = src[src.index("private static void stamp"):src.index("private static void stream")]
        (work / "Signal.java").write_text(
            "class Signal {" + stamp + "public static void main(String[] args) throws Exception {"
            "int frames = Integer.parseInt(args[0]);"
            "if (frames == 1536000) { byte[] data = new byte[48000];"
            "for (int i = 0; i < 128; ++i) { stamp(data,i); System.out.write(data); } }"
            "else {" + body + "System.out.write(samples); } System.out.flush(); }}")
        subprocess.run([java / "javac", "Signal.java"], cwd=work, check=True)
        src = (work / "j72t-vm-pcm.c").read_text()
        method = src[src.index("static void vm_refill("):src.index("static int vm_trigger(")]
        pointer = src[src.index("static snd_pcm_uframes_t vm_pointer("):src.index("static const struct snd_pcm_ops")]
        (work / "check.c").write_text(HEADER + method + pointer + MAIN)
        subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2",
                        "-fsanitize=undefined", "-fno-sanitize-recover=all", "check.c", "-o", "check"],
                       cwd=work, check=True)
        for frames in ("24000", "48000", "96000", "1536000"):
            data = subprocess.check_output([java / "java", "-cp", ".", "Signal", frames], cwd=work)
            if len(data) != int(frames) * 4:
                raise ValueError("Invalid Java buffer")
            subprocess.run([work / "check", frames], input=data, cwd=work, check=True, timeout=5)
    print("PASS 12288/16384/20480/24576-frame DMA rings, late marker corruption, period timing, stereo probes and 128 stream markers, wrap, gain, duplicate, shifted and missing blocks,"
          " silence, missing or swapped channels, capture and rewind")


if __name__ == "__main__":
    verify(Path(sys.argv[1]).resolve(strict=True))
