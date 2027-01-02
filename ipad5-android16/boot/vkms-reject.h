/* SPDX-License-Identifier: GPL-2.0+ */
/* Disposable single-display VKMS guest only. Never install in the device kernel. */
#include <drm/drm_gem.h>
#include <linux/sizes.h>

#if defined(J72VM_REJECT_CHECK) == defined(J72VM_REJECT_PREPARE)
#error Select exactly one refusal point
#endif

/* Zero until the first eligible test. A negative value consumes the fault. */
static atomic_t j72vm_target = ATOMIC_INIT(0);

static bool j72vm_candidate(const struct drm_framebuffer *fb)
{
	return __kuid_val(current_uid()) == 1000 && fb->base.id &&
	       fb->width == 1536 && fb->height == 2048 &&
	       fb->format->format == DRM_FORMAT_ARGB8888;
}

static int j72vm_check(struct drm_plane_state *p, struct drm_crtc_state *c)
{
	struct drm_framebuffer *fb = p->fb;
	u32 pitch = fb->pitches[0];
	u64 offset, end;

	if (!p->visible)
		return 0;

	/* H4 layout limits with a packed 1536-pixel boot stride in this VM. */
	offset = fb->offsets[0] + (u64)(p->src.y1 >> 16) * pitch +
		 (p->src.x1 >> 16) * 4;
	end = offset + (u64)pitch * 2047 + 6144;
	if (pitch % 64 || pitch < 6144 || pitch > SZ_32K || offset % 64 ||
	    !fb->obj[0] || end > fb->obj[0]->size || fb->obj[0]->size > SZ_256M)
		return -EINVAL;

	/* The composer sets OUT_FENCE_PTR for both requests. On this pinned
	 * kernel prepare_signaling consumes it except for TEST_ONLY.
	 * Only check for presence. Never dereference the userspace pointer.
	 */
	if (!j72vm_candidate(fb) || drm_atomic_crtc_needs_modeset(c) ||
	    !c->state->crtcs[drm_crtc_index(p->crtc)].out_fence_ptr ||
	    atomic_cmpxchg(&j72vm_target, 0, fb->base.id))
		return 0;
#ifdef J72VM_REJECT_CHECK
	pr_info("J72VM reject check pid=%d fb=%u end\n", current->tgid, fb->base.id);
	return -EINVAL;
#else
	pr_info("J72VM arm prepare pid=%d fb=%u end\n", current->tgid, fb->base.id);
	return 0;
#endif
}

static bool j72vm_reject_prepare(struct drm_framebuffer *fb)
{
#ifdef J72VM_REJECT_PREPARE
	if (j72vm_candidate(fb) &&
	    atomic_cmpxchg(&j72vm_target, fb->base.id, -1) == fb->base.id) {
		pr_info("J72VM reject prepare pid=%d fb=%u end\n", current->tgid, fb->base.id);
		return true;
	}
#endif
	return false;
}
