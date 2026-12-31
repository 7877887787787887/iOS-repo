// Private H4 VM APEX. One playback substream is exposed by j72t-vm-pcm.
// Keep its submission counter out of proxy->transferred: StreamAlsa
// resets that public ABI field from the framework on every status poll.
// The HAL joins the I/O thread before closing the proxy.
#include <pthread.h>
static pthread_mutex_t output_lock = PTHREAD_MUTEX_INITIALIZER;
static struct {
    const alsa_device_proxy *owner;
    uint64_t submitted;
    uint64_t origin;
    bool anchored;
} output;

static int register_output(alsa_device_proxy *proxy) {
    pthread_mutex_lock(&output_lock);
    const int ret = output.owner == NULL ? 0 : -EBUSY;
    if (!ret) {
        output.owner = proxy;
        output.submitted = output.origin = 0;
        output.anchored = false;
    }
    pthread_mutex_unlock(&output_lock);
    return ret;
}

static void release_output(alsa_device_proxy *proxy) {
    pthread_mutex_lock(&output_lock);
    if (output.owner == proxy) output.owner = NULL;
    pthread_mutex_unlock(&output_lock);
}

static int submit_output(alsa_device_proxy *proxy, const void *data, unsigned int count, int tries) {
    if (!proxy->frame_size || count % proxy->frame_size) return -EINVAL;
    unsigned int left = count / proxy->frame_size;
    const uint8_t *p = data;
    while (left) {
        pthread_mutex_lock(&output_lock);
        if (output.owner != proxy || !proxy->pcm) {
            pthread_mutex_unlock(&output_lock);
            return -ENODEV;
        }
        const int n = pcm_writei(proxy->pcm, p, left);
        if (n > 0 && (unsigned)n <= left) output.submitted += n;
        pthread_mutex_unlock(&output_lock);
        if (n < 0) {
            if (--tries > 0 && (n == -EIO || n == -EAGAIN)) continue;
            return n;
        }
        if (!n || (unsigned)n > left) return -EIO;
        p += (size_t)n * proxy->frame_size;
        left -= n;
    }
    return 0;
}

static int output_position(const alsa_device_proxy *proxy, uint64_t *frames,
                           struct timespec *timestamp) {
    // Called with output_lock held. The worker issues a start reply before
    // first transfer, including when reopening a route after standby.
    if (proxy != output.owner || !proxy->pcm) return -ENODEV;
    if (!output.anchored) {
        if (output.submitted) return -EPIPE;
        output.origin = proxy->transferred;
        output.anchored = true;
    }
    unsigned int avail;
    struct timespec ts;
    if (pcm_get_htimestamp(proxy->pcm, &avail, &ts) != 0) return -EAGAIN;
    const unsigned int capacity = pcm_get_buffer_size(proxy->pcm);
    if (!capacity || avail > capacity) return -EPIPE;
    const uint64_t pending = capacity - avail;
    if (pending > output.submitted) return -EAGAIN;
    const uint64_t played = output.submitted - pending;
    if (proxy->transferred < output.origin || played > proxy->transferred - output.origin)
        return -EPIPE;
    if (ts.tv_sec == 0 && ts.tv_nsec == 0 && clock_gettime(SYSTEM_CLOCK_TYPE, &ts) != 0)
        return -EAGAIN;
    *frames = output.origin + played;
    *timestamp = ts;
    return 0;
}
