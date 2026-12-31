// SPDX-License-Identifier: GPL-2.0-only
// Disposable J72t VM only. Exercise the real Android ALSA route and PCM
// timing without any physical DAC, microphone, host sound or audio export.
#include <linux/hrtimer.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <sound/control.h>
#include <sound/core.h>
#include <sound/pcm.h>

static struct platform_device *device;
static struct snd_card *card;
static unsigned int state[6];

static int route_info(struct snd_kcontrol *ctl, struct snd_ctl_elem_info *info)
{
    static const char * const labels[] = { "Speakers", "Headphones" };
    return snd_ctl_enum_info(info, 1, ARRAY_SIZE(labels), labels);
}

static int mixer_get(struct snd_kcontrol *ctl, struct snd_ctl_elem_value *val)
{
    unsigned int id = ctl->private_value;
    if (id)
        val->value.integer.value[0] = READ_ONCE(state[id]);
    else
        val->value.enumerated.item[0] = READ_ONCE(state[0]);
    return 0;
}

static int mixer_put(struct snd_kcontrol *ctl, struct snd_ctl_elem_value *val)
{
    unsigned int id = ctl->private_value;
    long next = id ? val->value.integer.value[0] : val->value.enumerated.item[0];
    unsigned int old;

    if (next < 0 || next > 1)
        return -EINVAL;
    old = xchg(&state[id], (unsigned int)next);
    if (old != next || !id)
        pr_info("J72VM ALSA control=%u value=%ld uid=%u pid=%d end\n",
                id, next, __kuid_val(current_uid()), current->tgid);
    return old != next;
}

#define VM_CTL(n, label, describe) { .iface = SNDRV_CTL_ELEM_IFACE_MIXER, \
    .name = label, .private_value = n, .info = describe, .get = mixer_get, .put = mixer_put }
static const struct snd_kcontrol_new controls[] = {
    VM_CTL(0, "Output Select", route_info),
    VM_CTL(1, "Speaker Playback Switch", snd_ctl_boolean_mono_info),
    VM_CTL(2, "Speakers Switch", snd_ctl_boolean_mono_info),
    VM_CTL(3, "Headphone Playback Switch", snd_ctl_boolean_mono_info),
    VM_CTL(4, "Headphones Switch", snd_ctl_boolean_mono_info),
    VM_CTL(5, "Capture Switch", snd_ctl_boolean_mono_info),
};

struct stream {
    struct hrtimer timer;
    struct snd_pcm_substream *sub;
    ktime_t base, period;
    atomic_t running;
};

static enum hrtimer_restart tick(struct hrtimer *timer)
{
    struct stream *s = container_of(timer, struct stream, timer);
    if (!atomic_read(&s->running))
        return HRTIMER_NORESTART;
    snd_pcm_period_elapsed(s->sub);
    if (!atomic_read(&s->running))
        return HRTIMER_NORESTART;
    hrtimer_forward_now(timer, s->period);
    return HRTIMER_RESTART;
}

static const struct snd_pcm_hardware hw = {
    .info = SNDRV_PCM_INFO_INTERLEAVED | SNDRV_PCM_INFO_MMAP | SNDRV_PCM_INFO_MMAP_VALID,
    .formats = SNDRV_PCM_FMTBIT_S16_LE,
    .rates = SNDRV_PCM_RATE_48000, .rate_min = 48000, .rate_max = 48000,
    .channels_min = 2, .channels_max = 2,
    .buffer_bytes_max = 256 * 1024,
    .period_bytes_min = 128, .period_bytes_max = 64 * 1024,
    .periods_min = 2, .periods_max = 256,
};

static int vm_open(struct snd_pcm_substream *sub)
{
    struct stream *s = kzalloc(sizeof(*s), GFP_KERNEL);
    if (!s)
        return -ENOMEM;
    s->sub = sub;
    hrtimer_setup(&s->timer, tick, CLOCK_MONOTONIC, HRTIMER_MODE_REL_SOFT);
    sub->runtime->private_data = s;
    sub->runtime->hw = hw;
    return 0;
}

static int vm_sync_stop(struct snd_pcm_substream *sub)
{
    struct stream *s = sub->runtime->private_data;
    atomic_set(&s->running, 0);
    hrtimer_cancel(&s->timer);
    return 0;
}

static int vm_close(struct snd_pcm_substream *sub)
{
    vm_sync_stop(sub);
    kfree(sub->runtime->private_data);
    return 0;
}

static int vm_prepare(struct snd_pcm_substream *sub)
{
    struct snd_pcm_runtime *rt = sub->runtime;
    struct stream *s = rt->private_data;
    s->period = ns_to_ktime(DIV_ROUND_UP_ULL((u64)rt->period_size * NSEC_PER_SEC, rt->rate));
    if (sub->stream == SNDRV_PCM_STREAM_CAPTURE)
        memset(rt->dma_area, 0, snd_pcm_lib_buffer_bytes(sub));
    return 0;
}

static int vm_trigger(struct snd_pcm_substream *sub, int cmd)
{
    struct stream *s = sub->runtime->private_data;
    switch (cmd) {
    case SNDRV_PCM_TRIGGER_START:
        s->base = ktime_get();
        atomic_set(&s->running, 1);
        hrtimer_start(&s->timer, s->period, HRTIMER_MODE_REL_SOFT);
        if (sub->stream == SNDRV_PCM_STREAM_PLAYBACK)
            pr_info_once("J72VM ALSA playback rate=%u channels=%u uid=%u pid=%d end\n",
                         sub->runtime->rate, sub->runtime->channels,
                         __kuid_val(current_uid()), current->tgid);
        return 0;
    case SNDRV_PCM_TRIGGER_STOP:
    case SNDRV_PCM_TRIGGER_SUSPEND:
        atomic_set(&s->running, 0);
        hrtimer_try_to_cancel(&s->timer);
        return 0;
    default:
        return -EINVAL;
    }
}

static snd_pcm_uframes_t vm_pointer(struct snd_pcm_substream *sub)
{
    struct stream *s = sub->runtime->private_data;
    u32 offset;
    u64 elapsed = ktime_us_delta(ktime_get(), s->base);
    u64 frames = div_u64(elapsed * sub->runtime->rate, USEC_PER_SEC);
    div_u64_rem(frames, sub->runtime->buffer_size, &offset);
    return offset;
}

static const struct snd_pcm_ops ops = {
    .open = vm_open, .close = vm_close, .ioctl = snd_pcm_lib_ioctl,
    .prepare = vm_prepare, .trigger = vm_trigger, .sync_stop = vm_sync_stop,
    .pointer = vm_pointer,
};

static int __init install(void)
{
    struct snd_pcm *pcm;
    int i, err;
    if (!of_device_is_compatible(of_root, "linux,dummy-virt") ||
        !of_device_is_compatible(of_root, "apple,j72t") ||
        !of_property_read_bool(of_root, "j72t-vm-pcm"))
        return -ENODEV;
    device = platform_device_register_simple("j72t-vm-pcm", -1, NULL, 0);
    if (IS_ERR(device))
        return PTR_ERR(device);
    err = snd_card_new(&device->dev, 0, "J72VM", THIS_MODULE, 0, &card);
    if (err < 0)
        goto release;
    strscpy(card->driver, "J72VM");
    strscpy(card->shortname, "iPad5 Speakers");
    strscpy(card->longname, "J72t VM synthetic audio test");
    err = snd_pcm_new(card, "J72VM", 0, 1, 1, &pcm);
    if (err < 0)
        goto fail;
    strscpy(pcm->name, "Virtual stereo");
    snd_pcm_set_ops(pcm, SNDRV_PCM_STREAM_PLAYBACK, &ops);
    snd_pcm_set_ops(pcm, SNDRV_PCM_STREAM_CAPTURE, &ops);
    err = snd_pcm_set_managed_buffer_all(pcm, SNDRV_DMA_TYPE_VMALLOC, NULL, 0, hw.buffer_bytes_max);
    if (err < 0)
        goto fail;
    for (i = 0; i < ARRAY_SIZE(controls); i++) {
        err = snd_ctl_add(card, snd_ctl_new1(&controls[i], NULL));
        if (err < 0)
            goto fail;
    }
    err = snd_card_register(card);
    if (!err) {
        pr_info("J72VM ALSA stereo ready\n");
        return 0;
    }
fail:
    snd_card_free(card);
release:
    platform_device_unregister(device);
    return err;
}

static void __exit remove_fixture(void)
{
    snd_card_free(card);
    platform_device_unregister(device);
}
module_init(install);
module_exit(remove_fixture);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("QEMU-only silent test of J72t Android PCM and mixer");
