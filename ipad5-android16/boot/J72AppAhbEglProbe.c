/* VM-only JNI check: CPU-write an Android HardwareBuffer, import to EGL,
 * attach it to GLES and read the pixel. Does not access a physical iPad. */
#include <android/hardware_buffer.h>
#include <vndk/hardware_buffer.h>
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES2/gl2.h>
#include <GLES2/gl2ext.h>
#include <jni.h>
#include <poll.h>
#include <stddef.h>
#include <stdint.h>
#include <unistd.h>

JNIEXPORT jint JNICALL
Java_org_j72t_vmhardwareprobe_J72AppHardwareBufferProbe_testHardwareBufferEgl(JNIEnv *env, jclass type, jint format)
{
    (void)env; (void)type;
    int result = 1, fence = -1, locked = 0;
    AHardwareBuffer *buffer = NULL;
    EGLImageKHR image = EGL_NO_IMAGE_KHR;
    GLuint texture = 0, framebuffer = 0;
    EGLDisplay display = eglGetCurrentDisplay();
    if (format != AHARDWAREBUFFER_FORMAT_R8G8B8A8_UNORM &&
        format != AHARDWAREBUFFER_FORMAT_B8G8R8A8_UNORM) return 9;
    PFNEGLGETNATIVECLIENTBUFFERANDROIDPROC get_client =
        (PFNEGLGETNATIVECLIENTBUFFERANDROIDPROC)eglGetProcAddress("eglGetNativeClientBufferANDROID");
    PFNEGLCREATEIMAGEKHRPROC create_image = (PFNEGLCREATEIMAGEKHRPROC)eglGetProcAddress("eglCreateImageKHR");
    PFNEGLDESTROYIMAGEKHRPROC destroy_image = (PFNEGLDESTROYIMAGEKHRPROC)eglGetProcAddress("eglDestroyImageKHR");
    PFNGLEGLIMAGETARGETTEXTURE2DOESPROC image_target =
        (PFNGLEGLIMAGETARGETTEXTURE2DOESPROC)eglGetProcAddress("glEGLImageTargetTexture2DOES");
    if (display == EGL_NO_DISPLAY || !get_client || !create_image || !destroy_image || !image_target) goto done;
    AHardwareBuffer_Desc desc = { .width = 1, .height = 1, .layers = 1,
        .format = (uint32_t)format,
        .usage = AHARDWAREBUFFER_USAGE_CPU_WRITE_OFTEN | AHARDWAREBUFFER_USAGE_GPU_SAMPLED_IMAGE |
                 AHARDWAREBUFFER_USAGE_GPU_COLOR_OUTPUT };
    result = 2;
    if (AHardwareBuffer_allocate(&desc, &buffer) || !buffer) goto done;
    void *data = NULL;
    result = 3;
    if (AHardwareBuffer_lock(buffer, AHARDWAREBUFFER_USAGE_CPU_WRITE_OFTEN, -1, NULL, &data)) goto done;
    locked = 1;
    if (!data) goto done;
    uint8_t *pixel = data;
    pixel[0] = format == AHARDWAREBUFFER_FORMAT_B8G8R8A8_UNORM ? 191 : 64;
    pixel[1] = 128;
    pixel[2] = format == AHARDWAREBUFFER_FORMAT_B8G8R8A8_UNORM ? 64 : 191;
    pixel[3] = 255;
    result = 4;
    if (AHardwareBuffer_unlock(buffer, &fence)) goto done;
    locked = 0;
    if (fence >= 0) {
        struct pollfd wait = { .fd = fence, .events = POLLIN };
        if (poll(&wait, 1, 5000) != 1 || !(wait.revents & POLLIN) || (wait.revents & (POLLERR | POLLNVAL))) goto done;
        close(fence); fence = -1;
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
    uint8_t readback[4] = {0};
    glReadPixels(0, 0, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE, readback);
    result = 8;
    if (glGetError() != GL_NO_ERROR || readback[0] != 64 || readback[1] != 128 ||
        readback[2] != 191 || readback[3] != 255) goto done;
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
