// Mock tinyalsa for the single-output VM library. No device or guest required.
#include <assert.h>
#include <errno.h>
#include <pthread.h>
#include <stdbool.h>
#include <stdint.h>
#include <time.h>
#define SYSTEM_CLOCK_TYPE CLOCK_MONOTONIC
typedef struct {
    void *pcm;
    unsigned frame_size;
    uint64_t transferred;
} alsa_device_proxy;

static unsigned avail;
static int status;
static unsigned data[8];
static int writes[] = {-EAGAIN, 2, -EIO, 1, 0, 9, 2, -EIO, 1};
static unsigned offsets[] = {0, 0, 2, 2, 0, 0, 0, 2, 0};
static unsigned index_;
static pthread_barrier_t barrier;
static int pcm_writei(void *pcm, const void *p, unsigned n) {
    assert(pcm && index_ < sizeof(writes) / sizeof(int));
    assert(p == data + offsets[index_]);
    assert(n + offsets[index_] == 3 || (index_ == 8 && n == 1));
    if (index_ == 8) {
        pthread_barrier_wait(&barrier);
        pthread_barrier_wait(&barrier);
    }
    return writes[index_++];
}
static int pcm_get_htimestamp(void *pcm, unsigned *a, struct timespec *ts) {
    assert(pcm);
    *a = avail;
    *ts = (struct timespec){.tv_sec = 23};
    return status;
}
static unsigned pcm_get_buffer_size(void *pcm) {
    assert(pcm);
    return 8;
}
#include "h4-output.inc"

static void check(alsa_device_proxy *proxy, int result, unsigned expected) {
    uint64_t frames = UINT64_MAX;
    struct timespec ts = {0};
    pthread_mutex_lock(&output_lock);
    assert(output_position(proxy, &frames, &ts) == result);
    pthread_mutex_unlock(&output_lock);
    assert(frames == (result ? UINT64_MAX : expected));
    assert(ts.tv_sec == (result ? 0 : 23));
}

static void *writer(void *proxy) {
    assert(!submit_output(proxy, data, 4, 1));
    return NULL;
}

int main(void) {
    alsa_device_proxy p = {data, 4, 100}, q = p;
    assert(!register_output(&p));
    assert(register_output(&q) == -EBUSY);
    release_output(&q);
    check(&q, -ENODEV, 0);
    assert(submit_output(&q, data, 12, 1) == -ENODEV);
    assert(submit_output(&p, data, 3, 1) == -EINVAL);
    status = -1;
    check(&p, -EAGAIN, 0);
    status = 0;
    p.transferred = 112; // includes frames still queued in MonoPipe
    assert(!submit_output(&p, data, 12, 3));
    assert(p.transferred == 112 && output.submitted == 3);
    avail = 6;
    check(&p, 0, 101);
    assert(submit_output(&p, data, 12, 1) == -EIO);
    assert(submit_output(&p, data, 12, 1) == -EIO);
    assert(output.submitted == 3);
    assert(submit_output(&p, data, 12, 1) == -EIO);
    assert(output.submitted == 5);
    avail = 9;
    check(&p, -EPIPE, 0);
    avail = 2;
    check(&p, -EAGAIN, 0);
    avail = 8;
    p.transferred = 104;
    check(&p, -EPIPE, 0);
    p.transferred = 112;
    check(&p, 0, 105);

    pthread_t thread;
    assert(!pthread_barrier_init(&barrier, NULL, 2));
    assert(!pthread_create(&thread, NULL, writer, &p));
    pthread_barrier_wait(&barrier);
    assert(pthread_mutex_trylock(&output_lock) == EBUSY);
    pthread_barrier_wait(&barrier);
    check(&p, 0, 106);
    assert(!pthread_join(thread, NULL));
    assert(!pthread_barrier_destroy(&barrier));
    release_output(&p);
    check(&p, -ENODEV, 0);
    assert(!register_output(&p));
    check(&p, 0, 112);
    release_output(&p);
}
