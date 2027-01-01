/* VM-only JNI check: import an Android HardwareBuffer into EGL, then read
 * pixels written by the CPU or GLES. Does not access a physical iPad. */
#include <android/hardware_buffer.h>
#include <vndk/hardware_buffer.h>
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES2/gl2.h>
#include <GLES2/gl2ext.h>
#include <dlfcn.h>
#include <jni.h>
#include <poll.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#include <unistd.h>

JNIEXPORT jint JNICALL
Java_org_j72t_vmhardwareprobe_J72AppHardwareBufferProbe_testHardwareBufferEgl(
    JNIEnv *env, jclass type, jint format, jint width, jint height, jboolean gpu_only)
{
    (void)env; (void)type;
    int result = 1, fence = -1, locked = 0;
    AHardwareBuffer *buffer = NULL;
    EGLImageKHR image = EGL_NO_IMAGE_KHR;
    GLuint texture = 0, framebuffer = 0;
    EGLDisplay display = eglGetCurrentDisplay();
    if (format != AHARDWAREBUFFER_FORMAT_R8G8B8A8_UNORM &&
        format != AHARDWAREBUFFER_FORMAT_B8G8R8A8_UNORM &&
        format != AHARDWAREBUFFER_FORMAT_R16G16B16A16_FLOAT &&
        format != AHARDWAREBUFFER_FORMAT_R10G10B10A2_UNORM) return 9;
    const size_t bytes_per_pixel = format == AHARDWAREBUFFER_FORMAT_R16G16B16A16_FLOAT ? 8 : 4;
    if (width < 1 || height < 1 || width > 4096 || height > 4096 ||
        ((width == 1) != (height == 1))) return 9;
    PFNEGLGETNATIVECLIENTBUFFERANDROIDPROC get_client =
        (PFNEGLGETNATIVECLIENTBUFFERANDROIDPROC)eglGetProcAddress("eglGetNativeClientBufferANDROID");
    PFNEGLCREATEIMAGEKHRPROC create_image = (PFNEGLCREATEIMAGEKHRPROC)eglGetProcAddress("eglCreateImageKHR");
    PFNEGLDESTROYIMAGEKHRPROC destroy_image = (PFNEGLDESTROYIMAGEKHRPROC)eglGetProcAddress("eglDestroyImageKHR");
    PFNGLEGLIMAGETARGETTEXTURE2DOESPROC image_target =
        (PFNGLEGLIMAGETARGETTEXTURE2DOESPROC)eglGetProcAddress("glEGLImageTargetTexture2DOES");
    if (display == EGL_NO_DISPLAY || !get_client || !create_image || !destroy_image || !image_target) goto done;
    AHardwareBuffer_Desc desc = { .width = (uint32_t)width, .height = (uint32_t)height, .layers = 1,
        .format = (uint32_t)format,
        .usage = AHARDWAREBUFFER_USAGE_GPU_SAMPLED_IMAGE | AHARDWAREBUFFER_USAGE_GPU_COLOR_OUTPUT |
                 (gpu_only ? 0 : AHARDWAREBUFFER_USAGE_CPU_WRITE_OFTEN) };
    result = 2;
    if (AHardwareBuffer_allocate(&desc, &buffer) || !buffer) goto done;
    AHardwareBuffer_Desc actual = {0};
    AHardwareBuffer_describe(buffer, &actual);
    result = 10;
    if (actual.width != (uint32_t)width || actual.height != (uint32_t)height ||
        actual.layers != 1 || actual.format != (uint32_t)format || (actual.usage & desc.usage) != desc.usage ||
        (gpu_only && (actual.usage & AHARDWAREBUFFER_USAGE_CPU_WRITE_MASK)) || actual.stride < actual.width ||
        (size_t)actual.stride > SIZE_MAX / bytes_per_pixel / actual.height) goto done;
    const uint8_t colors[4][4] = {{64,128,191,255},{213,37,91,255},{17,203,71,255},{109,43,227,255}};
    const uint32_t xs[4] = {0, (uint32_t)width - 1, 0, (uint32_t)width - 1};
    const uint32_t ys[4] = {0, 0, (uint32_t)height - 1, (uint32_t)height - 1};
    const int points = width == 1 ? 1 : 4;
    if (!gpu_only) {
        void *data = NULL;
        result = 3;
        if (AHardwareBuffer_lock(buffer, AHARDWAREBUFFER_USAGE_CPU_WRITE_OFTEN, -1, NULL, &data)) goto done;
        locked = 1;
        if (!data) goto done;
        for (int i = 0; i < points; ++i) {
            uint8_t *pixel = (uint8_t *)data + ((size_t)ys[i] * actual.stride + xs[i]) * bytes_per_pixel;
            if (format == AHARDWAREBUFFER_FORMAT_R16G16B16A16_FLOAT) {
                _Float16 components[4];
                for (int j = 0; j < 4; ++j) components[j] = (_Float16)(colors[i][j] / 255.0f);
                memcpy(pixel, components, sizeof(components));
            } else if (format == AHARDWAREBUFFER_FORMAT_R10G10B10A2_UNORM) {
                uint32_t packed = ((uint32_t)colors[i][0] * 1023 + 127) / 255 |
                    (((uint32_t)colors[i][1] * 1023 + 127) / 255 << 10) |
                    (((uint32_t)colors[i][2] * 1023 + 127) / 255 << 20) |
                    (((uint32_t)colors[i][3] * 3 + 127) / 255 << 30);
                memcpy(pixel, &packed, sizeof(packed));
            } else {
                pixel[0] = colors[i][format == AHARDWAREBUFFER_FORMAT_B8G8R8A8_UNORM ? 2 : 0];
                pixel[1] = colors[i][1];
                pixel[2] = colors[i][format == AHARDWAREBUFFER_FORMAT_B8G8R8A8_UNORM ? 0 : 2];
                pixel[3] = colors[i][3];
            }
        }
        result = 4;
        if (AHardwareBuffer_unlock(buffer, &fence)) goto done;
        locked = 0;
        if (fence >= 0) {
            struct pollfd wait = { .fd = fence, .events = POLLIN };
            if (poll(&wait, 1, 5000) != 1 || !(wait.revents & POLLIN) || (wait.revents & (POLLERR | POLLNVAL))) goto done;
            close(fence); fence = -1;
        }
    }
    EGLClientBuffer client = get_client(buffer);
    const EGLint attrs[] = { EGL_IMAGE_PRESERVED_KHR, EGL_TRUE, EGL_NONE };
    result = 5;
    if (!client || (image = create_image(display, EGL_NO_CONTEXT, EGL_NATIVE_BUFFER_ANDROID,
                                         client, attrs)) == EGL_NO_IMAGE_KHR) goto done;
    result = 6;
    if (glGetError() != GL_NO_ERROR) goto done;
    glGenTextures(1, &texture);
    glBindTexture(GL_TEXTURE_2D, texture);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
    image_target(GL_TEXTURE_2D, image);
    if (glGetError() != GL_NO_ERROR) goto done;
    glGenFramebuffers(1, &framebuffer);
    glBindFramebuffer(GL_FRAMEBUFFER, framebuffer);
    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, texture, 0);
    result = 7;
    if (glCheckFramebufferStatus(GL_FRAMEBUFFER) != GL_FRAMEBUFFER_COMPLETE || glGetError() != GL_NO_ERROR) goto done;
    if (gpu_only) {
        glEnable(GL_SCISSOR_TEST);
        for (int i = 0; i < points; ++i) {
            glScissor((GLint)xs[i], (GLint)ys[i], 1, 1);
            glClearColor(colors[i][0] / 255.0f, colors[i][1] / 255.0f,
                         colors[i][2] / 255.0f, colors[i][3] / 255.0f);
            glClear(GL_COLOR_BUFFER_BIT);
        }
        glDisable(GL_SCISSOR_TEST);
        if (glGetError() != GL_NO_ERROR) goto done;
    }
    result = 8;
    for (int i = 0; i < points; ++i) {
        if (format == AHARDWAREBUFFER_FORMAT_R16G16B16A16_FLOAT) {
            float readback[4] = {0};
            glReadPixels((GLint)xs[i], (GLint)ys[i], 1, 1, GL_RGBA, GL_FLOAT, readback);
            GLenum error = glGetError();
            if (error != GL_NO_ERROR) {
                result = 1000 + (int)error;
                goto done;
            }
            for (int channel = 0; channel < 4; ++channel) {
                float expected = colors[i][channel] / 255.0f;
                if (!(readback[channel] >= expected - 0.001f && readback[channel] <= expected + 0.001f)) {
                    result = 100 + i * 4 + channel;
                    goto done;
                }
            }
        } else {
            uint8_t readback[4] = {0};
            glReadPixels((GLint)xs[i], (GLint)ys[i], 1, 1, GL_RGBA, GL_UNSIGNED_BYTE, readback);
            GLenum error = glGetError();
            if (error != GL_NO_ERROR) {
                result = 1000 + (int)error;
                goto done;
            }
            for (int channel = 0; channel < 4; ++channel) {
                if (readback[channel] != colors[i][channel]) {
                    result = 100 + i * 4 + channel;
                    goto done;
                }
            }
        }
    }
    result = 0;
done:
    glBindFramebuffer(GL_FRAMEBUFFER, 0);
    if (framebuffer) glDeleteFramebuffers(1, &framebuffer);
    if (texture) glDeleteTextures(1, &texture);
    if (image != EGL_NO_IMAGE_KHR && destroy_image) destroy_image(display, image);
    if (fence >= 0) close(fence);
    if (locked) AHardwareBuffer_unlock(buffer, NULL);
    if (buffer) AHardwareBuffer_release(buffer);
    return result;
}

/* CPU-only flexible YUV: validate all three plane addresses and strides.
 * The VM supplies the mapper; this does not exercise physical video or EGL. */
JNIEXPORT jint JNICALL
Java_org_j72t_vmhardwareprobe_J72AppHardwareBufferProbe_testYuvPlanes(JNIEnv *env, jclass type)
{
    (void)env; (void)type;
    int result = 1, locked = 0, fence = -1;
    AHardwareBuffer *buffer = NULL;
    AHardwareBuffer_Planes planes = {0};
    const AHardwareBuffer_Desc requested = {
        .width = 128, .height = 128, .layers = 1,
        .format = AHARDWAREBUFFER_FORMAT_Y8Cb8Cr8_420,
        .usage = AHARDWAREBUFFER_USAGE_CPU_READ_OFTEN | AHARDWAREBUFFER_USAGE_CPU_WRITE_OFTEN,
    };
    if (AHardwareBuffer_allocate(&requested, &buffer) || !buffer) goto done;
    AHardwareBuffer_Desc actual = {0};
    AHardwareBuffer_describe(buffer, &actual);
    result = 2;
    if (actual.width != requested.width || actual.height != requested.height ||
        actual.layers != 1 || actual.format != requested.format ||
        (actual.usage & requested.usage) != requested.usage) goto done;
    result = 3;
    if (AHardwareBuffer_lockPlanes(buffer, AHARDWAREBUFFER_USAGE_CPU_WRITE_OFTEN, -1, NULL, &planes)) goto done;
    locked = 1;
    result = 4;
    if (planes.planeCount != 3) goto done;
    for (uint32_t p = 0; p < 3; p++) {
        uint32_t dim = p ? 64 : 128;
        AHardwareBuffer_Plane *plane = &planes.planes[p];
        if (!plane->data || !plane->pixelStride || plane->rowStride < (dim - 1) * plane->pixelStride + 1) goto done;
        uint32_t xs[] = {0, dim - 1, 0, dim - 1, dim / 2};
        uint32_t ys[] = {0, 0, dim - 1, dim - 1, dim / 2};
        for (uint32_t i = 0; i < 5; i++)
            ((uint8_t *)plane->data)[(size_t)ys[i] * plane->rowStride + (size_t)xs[i] * plane->pixelStride] =
                (uint8_t)(23 + 61 * p + 7 * i);
    }
    result = 5;
    if (AHardwareBuffer_unlock(buffer, &fence)) goto done;
    locked = 0;
    if (fence >= 0) {
        struct pollfd wait = { .fd = fence, .events = POLLIN };
        result = 9;
        if (poll(&wait, 1, 5000) != 1 || !(wait.revents & POLLIN) || (wait.revents & (POLLERR | POLLNVAL))) goto done;
        close(fence); fence = -1;
    }
    memset(&planes, 0, sizeof(planes));
    result = 6;
    if (AHardwareBuffer_lockPlanes(buffer, AHARDWAREBUFFER_USAGE_CPU_READ_OFTEN, -1, NULL, &planes)) goto done;
    locked = 1;
    result = 7;
    if (planes.planeCount != 3) goto done;
    for (uint32_t p = 0; p < 3; p++) {
        uint32_t dim = p ? 64 : 128;
        AHardwareBuffer_Plane *plane = &planes.planes[p];
        if (!plane->data || !plane->pixelStride || plane->rowStride < (dim - 1) * plane->pixelStride + 1) goto done;
        uint32_t xs[] = {0, dim - 1, 0, dim - 1, dim / 2};
        uint32_t ys[] = {0, 0, dim - 1, dim - 1, dim / 2};
        for (uint32_t i = 0; i < 5; i++)
            if (((const uint8_t *)plane->data)[(size_t)ys[i] * plane->rowStride + (size_t)xs[i] * plane->pixelStride] !=
                (uint8_t)(23 + 61 * p + 7 * i)) goto done;
    }
    result = 8;
    if (AHardwareBuffer_unlock(buffer, NULL)) goto done;
    locked = 0;
    result = 0;
done:
    if (fence >= 0) close(fence);
    if (locked) AHardwareBuffer_unlock(buffer, NULL);
    if (buffer) AHardwareBuffer_release(buffer);
    return result;
}

/* VM-only test of the loader's SP-HAL transition from an ordinary app. The
 * hook exists only in the specially instrumented ICD, never in a release. */
JNIEXPORT jint JNICALL
Java_org_j72t_vmhardwareprobe_J72AppHardwareBufferProbe_testPvrMapperBridge(JNIEnv *env, jclass type)
{
    (void)env; (void)type;
    int result = 1;
    void *vulkan = dlopen("libvulkan.so", RTLD_NOW | RTLD_LOCAL);
    void *hal = NULL;
    AHardwareBuffer *buffer = NULL;
    typedef void *(*load_fn)(const char *, int);
    typedef int (*unload_fn)(void *);
    typedef int (*query_fn)(const native_handle_t *, uint32_t, uint32_t, uint32_t, uint64_t);
    load_fn load = vulkan ? (load_fn)dlsym(vulkan, "android_load_sphal_library") : NULL;
    unload_fn unload = vulkan ? (unload_fn)dlsym(vulkan, "android_unload_sphal_library") : NULL;
    if (!vulkan) goto done;
    result = 2;
    if (!load || !unload) goto done;
    result = 3;
    hal = load("/vendor/lib64/hw/vulkan.j72s.so", RTLD_NOW | RTLD_LOCAL);
    if (!hal) goto done;
    query_fn query = (query_fn)dlsym(hal, "j72_pvr_vm_probe_layout");
    result = 4;
    if (!query) goto done;
    AHardwareBuffer_Desc desc = { .width = 128, .height = 128, .layers = 1,
        .format = AHARDWAREBUFFER_FORMAT_R8G8B8A8_UNORM,
        .usage = AHARDWAREBUFFER_USAGE_GPU_SAMPLED_IMAGE | AHARDWAREBUFFER_USAGE_GPU_COLOR_OUTPUT };
    result = 5;
    if (AHardwareBuffer_allocate(&desc, &buffer) || !buffer) goto done;
    AHardwareBuffer_describe(buffer, &desc);
    const native_handle_t *native = AHardwareBuffer_getNativeHandle(buffer);
    uint64_t pitch = (uint64_t)desc.stride * 4;
    result = 6;
    if (!native || !pitch || query(native, UINT32_C(0x34324241), desc.width, desc.height, pitch) != 1 ||
        query(native, UINT32_C(0x34324241), desc.width, desc.height, pitch + 4) != 0) goto done;
    typedef int (*import_fn)(AHardwareBuffer *);
    import_fn import = (import_fn)dlsym(hal, "j72_pvr_vm_probe_import");
    result = 7;
    if (!import) goto done;
    int import_status = import(buffer);
    result = 100 + import_status;
    if (import_status != 0) goto done;
    result = 0;
done:
    if (buffer) AHardwareBuffer_release(buffer);
    if (hal && unload) unload(hal);
    if (vulkan) dlclose(vulkan);
    return result;
}
