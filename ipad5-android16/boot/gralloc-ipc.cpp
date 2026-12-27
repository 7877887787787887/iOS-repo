// Android 16 Binder RPC buffer test. The socket pair has no public listener.
#include <android/binder_ibinder.h>
#include <android/binder_parcel.h>
#include <binder_rpc_unstable.hpp>
#include <cros_gralloc/cros_gralloc_driver.h>
#include <hardware/gralloc.h>
#include <sys/wait.h>
#include <cstdio>
#include <unistd.h>

constexpr int width = 1536, height = 2048;
constexpr int fds = 2, ints = handle_data_size - fds;
constexpr auto mode = ARpcSession_FileDescriptorTransportMode::Unix;
static const AIBinder_Class *type;

static bool pixels(cros_gralloc_driver &driver, native_handle_t *buffer, int phase) {
    auto h = cros_gralloc_convert_handle(buffer);
    if (!h || h->width != width || h->height != height || h->num_planes != 1 ||
        h->strides[0] != width * 4 || h->sizes[0] < width * height * 4 ||
        h->offsets[0] || !h->reserved_region_size) return false;
    rectangle rect = {0, 0, width, height};
    uint8_t *planes[DRV_MAX_PLANES]{};
    uint32_t flags = phase == 0 ? BO_MAP_WRITE : phase == 1 ? BO_MAP_READ_WRITE : BO_MAP_READ;
    if (driver.lock(buffer, -1, false, &rect, flags, planes) || !planes[0]) return false;
    auto data = reinterpret_cast<uint32_t *>(planes[0]);
    bool match = true;
    for (uint32_t i = 0; i < width * height; ++i) {
        uint32_t initial = i ^ 0xff123456u;
        if (phase && data[i] != (phase == 1 ? initial : ~initial)) match = false;
        if (phase != 2) data[i] = phase ? ~initial : initial;
    }
    int fence = -1;
    int status = driver.unlock(buffer, &fence);
    if (fence >= 0) { close(fence); return false; }
    return !status && match;
}

static binder_status_t receive(AIBinder *, transaction_code_t code, const AParcel *in, AParcel *out) {
    if (code != FIRST_CALL_TRANSACTION) return STATUS_UNKNOWN_TRANSACTION;
    auto handle = native_handle_create(fds, ints);
    if (!handle) return STATUS_NO_MEMORY;
    for (int i = 0; i < fds; ++i) handle->data[i] = -1;
    bool ok = true;
    for (int i = 0; i < fds && ok; ++i)
        ok = !AParcel_readParcelFileDescriptor(in, &handle->data[i]) && handle->data[i] >= 0;
    for (int i = fds; i < fds + ints && ok; ++i)
        ok = !AParcel_readInt32(in, &handle->data[i]);
    auto driver = cros_gralloc_driver::get_instance();
    ok = ok && driver && !driver->retain(handle);
    if (ok) {
        ok = pixels(*driver, handle, 1);
        if (driver->release(handle)) ok = false;
    }
    native_handle_close(handle);
    native_handle_delete(handle);
    return ok ? AParcel_writeInt32(out, getpid()) : STATUS_BAD_VALUE;
}

static int sendFrame(AIBinder *peer, bool scanout) {
    auto driver = cros_gralloc_driver::get_instance();
    if (!driver) return 10;
    cros_gralloc_buffer_descriptor desc{};
    desc.width = width;
    desc.height = height;
    desc.droid_format = scanout ? HAL_PIXEL_FORMAT_BGRA_8888 : HAL_PIXEL_FORMAT_RGBA_8888;
    desc.drm_format = scanout ? DRM_FORMAT_ARGB8888 : DRM_FORMAT_ABGR8888;
    desc.droid_usage = GRALLOC_USAGE_HW_RENDER | GRALLOC_USAGE_HW_COMPOSER |
        GRALLOC_USAGE_HW_TEXTURE | GRALLOC_USAGE_SW_READ_OFTEN | GRALLOC_USAGE_SW_WRITE_OFTEN;
    desc.use_flags = BO_USE_SCANOUT | BO_USE_RENDERING | BO_USE_TEXTURE |
        BO_USE_SW_READ_OFTEN | BO_USE_SW_WRITE_OFTEN;
    desc.enable_metadata_fd = true;
    desc.name = "j72t-ipc";
    native_handle_t *h = nullptr;
    if (!driver->is_supported(&desc) || driver->allocate(&desc, &h) || !h) return 11;
    if (h->numFds != fds || h->numInts != ints || !pixels(*driver, h, 0)) return 12;
    AParcel *request = nullptr, *reply = nullptr;
    if (AIBinder_prepareTransaction(peer, &request)) return 13;
    for (int i = 0; i < fds; ++i)
        if (AParcel_writeParcelFileDescriptor(request, h->data[i])) return 14;
    for (int i = fds; i < fds + ints; ++i)
        if (AParcel_writeInt32(request, h->data[i])) return 15;
    int status = AIBinder_transact(peer, FIRST_CALL_TRANSACTION, &request, &reply, 0);
    if (status) { fprintf(stderr, "Binder transaction failed %d\n", status); return 16; }
    int32_t remote = 0;
    if (AParcel_readInt32(reply, &remote) || remote != getppid() || remote == getpid()) return 17;
    AParcel_delete(reply);
    if (!pixels(*driver, h, 2) || driver->release(h)) return 18;
    native_handle_close(h);
    native_handle_delete(h);
    fprintf(stderr, "PASS %s shared across PIDs %d and %d\n", scanout ? "BGRA" : "RGBA",
            getpid(), remote);
    return 0;
}

static int client(int fd) {
    auto session = ARpcSession_new();
    if (!session) return 20;
    ARpcSession_setFileDescriptorTransportMode(session, mode);
    auto peer = ARpcSession_setupUnixDomainBootstrapClient(session, fd);
    close(fd);
    if (!peer || !AIBinder_isRemote(peer) || !AIBinder_associateClass(peer, type)) return 21;
    int rc = sendFrame(peer, false);
    if (!rc) rc = sendFrame(peer, true);
    AIBinder_decStrong(peer);
    ARpcSession_free(session);
    return rc;
}

int main() {
    int pair[2];
    if (socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, pair)) return 1;
    pid_t child = fork();
    if (child < 0) return 2;
    type = AIBinder_Class_define("j72t.test.IFrame", [](void *p) { return p; }, [](void *) {}, receive);
    if (!type) return 3;
    if (!child) {
        close(pair[0]);
        _exit(client(pair[1]));
    }
    close(pair[1]);
    auto service = AIBinder_new(type, nullptr);
    if (!service) return 4;
    auto server = ARpcServer_newUnixDomainBootstrap(service, pair[0]);
    if (!server) return 5;
    ARpcServer_setSupportedFileDescriptorTransportModes(server, &mode, 1);
    ARpcServer_setMaxThreads(server, 2);
    ARpcServer_start(server);
    int status;
    if (waitpid(child, &status, 0) != child || !WIFEXITED(status)) return 6;
    ARpcServer_free(server);
    AIBinder_decStrong(service);
    if (WEXITSTATUS(status)) return WEXITSTATUS(status);
    puts("PASS two-process Android Binder RPC RGBA BGRA 3145728 pixels each");
}
