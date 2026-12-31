"""Feed the probe's Java samples through the driver's real vm_ack in a host ring."""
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
typedef int16_t s16;
struct stream {
    unsigned long inspected, marks[3];
    u32 left, right, valid, ids, hits;
};
struct pos { unsigned long appl_ptr; };
struct snd_pcm_runtime {
    struct stream *private_data;
    struct pos *control;
    s16 *dma_area;
    unsigned long buffer_size;
};
struct snd_pcm_substream { struct snd_pcm_runtime *runtime; int stream; };
"""


MAIN = r"""
int main(int argc, char **argv) {
    assert(argc == 2);
    int frames = atoi(argv[1]);
    s16 data[96000][2];
    assert(frames > 0 && frames <= 96000);
    assert(fread(data, sizeof(data[0]), frames, stdin) == (size_t)frames);
    for (int mode = 0; mode < 6; ++mode) {
        s16 ring[514] = {0};
        struct stream s = {0};
        struct pos c = {0};
        struct snd_pcm_runtime rt = { &s, &c, ring, mode == 1 ? 47 : 257 };
        struct snd_pcm_substream sub = { &rt, mode == 5 };
        for (int i = 0; i < frames; ++i) {
            int base = 2 * (i % rt.buffer_size);
            for (int ch = 0; ch < 2; ++ch) {
                int level = mode == 1 ? 64 : 1;
                ring[base + ch] = (mode == 2 || (mode == 3 && ch == 1)) ?
                    0 : data[i][mode == 4 ? 1-ch : ch] / level;
            }
            if (i % 29 == 0 || i == frames - 1) {
                c.appl_ptr = i + 1;
                assert(vm_ack(&sub) == 0);
                assert(vm_ack(&sub) == 0);
            }
        }
        if (mode >= 2) {
            assert(!s.hits);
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
        for patch in ("counters", "repeat", "pattern"):
            subprocess.run(["patch", "-s", "-p1", "--batch", "--fuzz=0"], cwd=work, check=True,
                           input=(here / f"h4-pcm-{patch}.patch").read_bytes())
        src = (work / "H4PcmProbe.java").read_text()
        body = src[src.index("byte[] samples"):src.index("int wrote =")]
        (work / "Signal.java").write_text(
            "class Signal { public static void main(String[] args) throws Exception {"
            "int frames = Integer.parseInt(args[0]);" + body + "System.out.write(samples); System.out.flush(); }}")
        subprocess.run([java / "javac", "Signal.java"], cwd=work, check=True)
        src = (work / "j72t-vm-pcm.c").read_text()
        method = src[src.index("static int vm_ack("):src.index("static int vm_trigger(")]
        (work / "check.c").write_text(HEADER + method + MAIN)
        subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2",
                        "-fsanitize=undefined", "-fno-sanitize-recover=all", "check.c", "-o", "check"],
                       cwd=work, check=True)
        for frames in ("24000", "48000", "96000"):
            data = subprocess.check_output([java / "java", "-cp", ".", "Signal", frames], cwd=work)
            if len(data) != int(frames) * 4:
                raise ValueError("Invalid Java buffer")
            subprocess.run([work / "check", frames], input=data, cwd=work, check=True, timeout=5)
    print("PASS stereo probes, wrap, gain, duplicates, silence, missing or swapped channels, capture and rewind")


if __name__ == "__main__":
    verify(Path(sys.argv[1]).resolve(strict=True))
