"""Instrument a private VKMS module source copy for the J72t KVM test."""
from pathlib import Path
import sys


def instrument(root):
    def edit(name, before, after):
        p = root / name
        s = p.read_text()
        if s.count(before) != 1:
            raise ValueError("Unexpected VKMS source " + name)
        p.write_text(s.replace(before, after))

    base = "struct vkms_crtc_state {\n\tstruct drm_crtc_state base;"
    edit("vkms_drv.h", base, base + "\n\tu64 j72vm_submit_ns;")
    edit("vkms_drv.c", ".atomic_commit = drm_atomic_helper_commit,",
         ".atomic_commit = j72vm_submit,")
    edit("vkms-preview.inc", "static int j72vm_init(", """
/* Separate from the pixels, entirely in the reserved 1 MiB window. */
#define J72VM_HISTORY_OFFSET 0xd0000
#define J72VM_HISTORY_COUNT 2048
struct j72vm_timing {
    u32 seq;
    u32 magic;
    u64 submit_ns, tail_ns, preview_ns, copied_ns, flip_ns;
};
static_assert(sizeof(struct j72vm_preview) <= J72VM_HISTORY_OFFSET);
static_assert(sizeof(struct j72vm_timing) == 48);
static_assert(J72VM_HISTORY_OFFSET + J72VM_HISTORY_COUNT * 48 <= SZ_1M);

static int j72vm_submit(struct drm_device *dev, struct drm_atomic_commit *state,
                        bool nonblock)
{
    struct drm_crtc *crtc;
    struct drm_crtc_state *new_state;
    int i;

    for_each_new_crtc_in_state(state, crtc, new_state, i)
        to_vkms_crtc_state(new_state)->j72vm_submit_ns = ktime_get_boottime_ns();
    return drm_atomic_helper_commit(dev, state, nonblock);
}

static int j72vm_init(""")
    edit("vkms-preview.inc", "memset(buf, 0, sizeof(*buf));",
         "memset(buf, 0, sizeof(*buf));\n\tmemset((u8 *)buf + J72VM_HISTORY_OFFSET, 0, "
         "J72VM_HISTORY_COUNT * sizeof(struct j72vm_timing));")
    edit("vkms_drv.c", "drm_atomic_helper_commit_modeset_disables(dev, old_state);", """
    struct drm_crtc_state *new_state;
    struct j72vm_preview *preview = drm_device_to_vkms_device(dev)->preview;
    struct j72vm_timing *rows = (void *)((u8 *)preview + J72VM_HISTORY_OFFSET);
    u64 tail = ktime_get_boottime_ns(), submitted = 0, sampled, copied;
    u32 before = READ_ONCE(preview->seq), seq;

    for_each_new_crtc_in_state(old_state, crtc, new_state, i)
        submitted = to_vkms_crtc_state(new_state)->j72vm_submit_ns;

    drm_atomic_helper_commit_modeset_disables(dev, old_state);""")
    edit("vkms_drv.c", "j72vm_sample(old_state);", """j72vm_sample(old_state);
    copied = ktime_get_boottime_ns();
    seq = READ_ONCE(preview->seq);
    sampled = READ_ONCE(preview->uptime_ns);""")
    wait = "drm_atomic_helper_wait_for_flip_done(dev, old_state);"
    edit("vkms_drv.c", wait, wait + """
    if (seq == before + 2 && submitted && !(seq & 1)) {
        struct j72vm_timing *row = &rows[(seq / 2) % J72VM_HISTORY_COUNT];

        WRITE_ONCE(row->seq, 0);
        smp_wmb();
        row->magic = 0x31544b56;
        row->submit_ns = submitted;
        row->tail_ns = tail;
        row->preview_ns = sampled;
        row->copied_ns = copied;
        row->flip_ns = ktime_get_boottime_ns();
        smp_store_release(&row->seq, seq);
    }""")


if __name__ == "__main__":
    instrument(Path(sys.argv[1]))
