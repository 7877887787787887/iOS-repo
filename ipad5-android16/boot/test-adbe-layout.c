// SPDX-License-Identifier: Apache-2.0
// Run the actual ADBE backend. Only the kernel allocation ioctls are simulated.
#define main test_formats
#include "adbe_allocator_test.c"
#undef main
#include "adbe-layout.h"
#include <assert.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <unistd.h>
#include "adbe-pattern.h"

static unsigned int live, next_id, extra;
static uint32_t width, height;

int drmIoctl(int fd, unsigned long request, void *arg)
{
    if (request == DRM_IOCTL_PRIME_FD_TO_HANDLE) {
        struct drm_prime_handle *p = arg;
        assert(!live && p->fd == fd && fd >= 0);
        p->handle = live = ++next_id;
        return 0;
    }
    if (request == DRM_IOCTL_MODE_MAP_DUMB) {
        struct drm_mode_map_dumb *map = arg;
        assert(fd >= 0 && live && map->handle == live);
        map->offset = 0;
        return 0;
    }
    if (request == DRM_IOCTL_MODE_CREATE_DUMB) {
        struct drm_mode_create_dumb *d = arg;
        assert(!live && d->bpp == 32);
        assert(d->width == ((width + 63u) & ~63u));
        assert(d->height == ((height + 63u) & ~63u));
        d->pitch = d->width * 4 + extra;
        d->size = (uint64_t)d->pitch * d->height;
        d->handle = live = ++next_id;
        return 0;
    }
    if (request == DRM_IOCTL_MODE_DESTROY_DUMB) {
        struct drm_mode_destroy_dumb *d = arg;
        assert(live && live == d->handle);
        live = 0;
        return 0;
    }
    fprintf(stderr, "Unexpected DRM request %#lx\n", request);
    abort();
}

static void check(struct driver *drv, uint32_t w, uint32_t h, int direct)
{
    width = w;
    height = h;
    uint32_t format = direct ? DRM_FORMAT_ARGB8888 : DRM_FORMAT_ABGR8888;
    uint32_t resolved;
    uint64_t flags;
    drv_resolve_format_and_use_flags(drv, format, BO_USE_TEXTURE | BO_USE_RENDERING |
                                      BO_USE_SCANOUT, &resolved, &flags);
    assert(resolved == format && !!(flags & BO_USE_SCANOUT) == direct);
    assert(drv_get_combination(drv, resolved, flags));
    struct bo *bo = drv_bo_create(drv, w, h, resolved, flags);
    assert(bo && live && drv_bo_get_num_planes(bo) == 1);
    assert(drv_bo_get_width(bo) == w && drv_bo_get_height(bo) == h);
    assert(drv_bo_get_format(bo) == format);
    uint32_t pitch = drv_bo_get_plane_stride(bo, 0);
    uint32_t size = drv_bo_get_plane_size(bo, 0);
    uint64_t storage = drv_bo_get_total_size(bo);
    assert(adbe_layout_ok(w, h, pitch, pitch / 4, size, storage,
                          drv_bo_get_plane_offset(bo, 0), direct));
    assert(!adbe_layout_ok(w,h,pitch,pitch/4,pitch*h-1,storage,0,direct));
    assert(!adbe_layout_ok(w,h,pitch,pitch/4,size,storage-1,0,direct));
    assert(!adbe_layout_ok(w,h,pitch,pitch/4+1,size,storage,0,direct));
    assert(!adbe_layout_ok(w,h,pitch,pitch/4,size,storage,1,direct));
    if (w == 1233) printf("RGBA %ux%u stride %u plane %u storage %llu\n",
                           w, h, pitch, size, (unsigned long long)storage);
    drv_bo_destroy(bo);
    assert(!live);
}

// Open the memory file only after fork. The receiver must use the fd
// transferred over the private socket. No GPU or Binder device is used.
static int transfer(int sock, int fd)
{
    union { struct cmsghdr align; char bytes[CMSG_SPACE(sizeof(int))]; } control = {0};
    char tag = 'B';
    struct iovec iov = {&tag, 1};
    struct msghdr msg = {.msg_iov = &iov, .msg_iovlen = 1,
                         .msg_control = control.bytes, .msg_controllen = sizeof(control)};
    if (fd >= 0) {
        struct cmsghdr *c = CMSG_FIRSTHDR(&msg);
        c->cmsg_level = SOL_SOCKET;
        c->cmsg_type = SCM_RIGHTS;
        c->cmsg_len = CMSG_LEN(sizeof(int));
        memcpy(CMSG_DATA(c), &fd, sizeof(fd));
        assert(sendmsg(sock, &msg, 0) == 1);
    } else {
        assert(recvmsg(sock, &msg, 0) == 1 && tag == 'B' && !(msg.msg_flags & MSG_CTRUNC));
        struct cmsghdr *c = CMSG_FIRSTHDR(&msg);
        assert(c && c->cmsg_level == SOL_SOCKET && c->cmsg_type == SCM_RIGHTS &&
               c->cmsg_len == CMSG_LEN(sizeof(int)));
        memcpy(&fd, CMSG_DATA(c), sizeof(fd));
        assert(fd >= 0);
    }
    return fd;
}

static void roundtrip(uint32_t w, uint32_t h, uint32_t pitch)
{
    int sockets[2];
    assert(!socketpair(AF_UNIX, SOCK_SEQPACKET, 0, sockets));
    pid_t pid = fork();
    assert(pid >= 0);
    const uint32_t bytes = pitch * ((h + 63) & ~63u);
    if (!pid) {
        close(sockets[0]);
        int fd = transfer(sockets[1], -1);
        close(sockets[1]);
        struct driver *drv = drv_create(fd);
        assert(drv);
        struct drv_import_fd_data data = {.fds = {fd}, .width = w, .height = h,
            .format = DRM_FORMAT_ABGR8888, .strides = {pitch},
            .use_flags = BO_USE_TEXTURE | BO_USE_RENDERING |
                         BO_USE_SW_READ_OFTEN | BO_USE_SW_WRITE_OFTEN};
        struct bo *bo = drv_bo_import(drv, &data);
        assert(bo && live && drv_bo_get_width(bo) == w && drv_bo_get_height(bo) == h);
        assert(drv_bo_get_plane_size(bo, 0) == bytes && drv_bo_get_total_size(bo) == bytes);
        uint32_t stride = drv_bo_get_plane_stride(bo, 0);
        assert(stride == pitch && adbe_layout_ok(w,h,stride,stride/4,bytes,bytes,0,0));
        struct rectangle rect = {0,0,w,h};
        struct mapping *map = NULL;
        uint32_t *pixels = drv_bo_map(bo, &rect, BO_MAP_READ_WRITE, &map, 0);
        assert(pixels != MAP_FAILED && map);
        assert(adbe_pattern(pixels,w,h,stride/4,bytes,1));
        assert(!drv_bo_unmap(bo, map));
        drv_bo_destroy(bo);
        assert(!live);
        drv_destroy(drv);
        close(fd);
        _exit(0);
    }
    close(sockets[1]);
    FILE *file = tmpfile();
    assert(file && !ftruncate(fileno(file), bytes));
    uint32_t *p = mmap(NULL,bytes,PROT_READ|PROT_WRITE,MAP_SHARED,fileno(file),0);
    assert(p != MAP_FAILED);
    memset(p, 0xa5, bytes);
    assert(adbe_pattern(p,w,h,pitch/4,bytes,0));
    transfer(sockets[0], fileno(file));
    close(sockets[0]);
    int status;
    assert(waitpid(pid,&status,0) == pid && WIFEXITED(status) && WEXITSTATUS(status) == 0);
    assert(adbe_pattern(p,w,h,pitch/4,bytes,2));
    for (uint32_t i=0; i<h; ++i)
        for (uint32_t j=0; j<w; ++j)
            assert(p[i*(pitch/4)+j] == ~((i*w+j) ^ 0xff123456u));
    for (uint32_t i=h*pitch/4; i<bytes/4; ++i) assert(p[i] == 0xa5a5a5a5u);
    assert(!adbe_pattern(p,w,h,pitch/4,h*pitch-1,2));
    if (pitch/4 > w) {
        p[w] ^= 1;
        assert(!adbe_pattern(p,w,h,pitch/4,bytes,2));
    }
    assert(!munmap(p,bytes));
    assert(!fclose(file));
}

int main(void)
{
    assert(!test_formats());
    struct driver *drv = drv_create(-1);
    assert(drv);
    check(drv, 1536, 2048, 1);
    for (extra = 0; extra <= 256; extra += 256) {
        check(drv, 1536, 48, 0);
        check(drv, 128, 128, 0);
        for (uint32_t w = 1216; w <= 1281; ++w) {
            check(drv, w, 48, 0);
            check(drv, w, 128, 0);
        }
    }
    assert(!adbe_layout_ok(1536,2048,6400,1600,13107200,13107200,0,1));
    assert(!adbe_layout_ok(1233,48,4932,1233,236736,315648,0,0));
    assert(!adbe_layout_ok(UINT32_MAX,128,512,128,65536,65536,0,0));
    drv_destroy(drv);
    roundtrip(1536, 48, 6144);
    roundtrip(128, 128, 512);
    for (uint32_t pitch = 5120; pitch <= 5376; pitch += 256) {
        roundtrip(1233, 48, pitch);
        roundtrip(1233, 128, pitch);
    }
    puts("PASS six cross-process RGBA imports with simulated DRM and real fd transfer");
    printf("PASS %u simulated ADBE buffer lifetimes\n", next_id);
}
