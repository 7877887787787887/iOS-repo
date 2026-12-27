// SPDX-License-Identifier: GPL-2.0+
/* QEMU-only diagnostic. Expose a 1:4 sample of the VKMS primary plane in
 * a dedicated reserved window. No pointers, padding or other planes. */
#include <linux/io.h>
#include <linux/of.h>
#include <linux/of_reserved_mem.h>
#include <drm/drm_fourcc.h>
#include <drm/drm_framebuffer.h>

#define J72VM_W 1536
#define J72VM_H 2048
#define J72VM_STEP 4

struct j72vm_preview {
	u32 seq;
	u32 magic;
	u32 width;
	u32 height;
	u32 format;
	u32 id;
	u64 uptime_ns;
	u32 pixels[J72VM_H / J72VM_STEP][J72VM_W / J72VM_STEP];
};

static int j72vm_init(struct vkms_device *vk)
{
	struct device_node *node;
	struct reserved_mem *r;
	struct j72vm_preview *buf;

	if (!of_device_is_compatible(of_root, "linux,dummy-virt") ||
	    !of_device_is_compatible(of_root, "apple,j72t"))
		return -ENODEV;
	node = of_find_node_by_path("/reserved-memory/j72t-preview@90000000");
	if (!node)
		return -ENODEV;
	r = of_reserved_mem_lookup(node);
	if (!of_property_present(node, "no-map") || !r ||
	    r->base != 0x90000000 || r->size != SZ_1M) {
		of_node_put(node);
		return -EINVAL;
	}
	of_node_put(node);
	static_assert(sizeof(*buf) < SZ_1M);
	buf = devm_memremap(vk->drm.dev, r->base, r->size, MEMREMAP_WB);
	if (IS_ERR(buf))
		return PTR_ERR(buf);
	memset(buf, 0, sizeof(*buf));
	vk->preview = buf;
	return 0;
}

/* Called after plane updates, outside vkms_output->lock, before hw_done.
 * The portrait guest has a single active CRTC and one primary plane. */
static void j72vm_sample(struct drm_atomic_commit *commit)
{
	struct j72vm_preview *buf = drm_device_to_vkms_device(commit->dev)->preview;
	struct drm_plane_state *state;
	struct drm_plane *plane;
	int i;

	for_each_new_plane_in_state(commit, plane, state, i) {
		const struct drm_framebuffer *fb = state->fb;
		const struct iosys_map *src;
		u32 x, y, seq;

		if (!buf || plane->type != DRM_PLANE_TYPE_PRIMARY)
			continue;
		seq = READ_ONCE(buf->seq);
		WRITE_ONCE(buf->seq, seq + 1);
		smp_wmb();
		buf->magic = 0x5632374a;
		buf->width = J72VM_W / J72VM_STEP;
		buf->height = J72VM_H / J72VM_STEP;
		buf->uptime_ns = ktime_get_boottime_ns();
		buf->id = 0;
		buf->format = 0;
		if (!fb || !state->crtc || !state->visible ||
		    fb->width != J72VM_W || fb->height != J72VM_H ||
		    fb->modifier != DRM_FORMAT_MOD_LINEAR ||
		    fb->pitches[0] < J72VM_W * 4 || (fb->pitches[0] & 3) ||
		    fb->pitches[0] > 65536 ||
		    (fb->format->format != DRM_FORMAT_XRGB8888 &&
		     fb->format->format != DRM_FORMAT_ARGB8888 &&
		     fb->format->format != DRM_FORMAT_XBGR8888 &&
		     fb->format->format != DRM_FORMAT_ABGR8888))
			goto done;
		src = &to_vkms_plane_state(state)->base.data[0];
		if (src->is_iomem || !src->vaddr || !IS_ALIGNED((unsigned long)src->vaddr, 4))
			goto done;
		buf->format = fb->format->format;
		buf->id = fb->base.id;
		for (y = 0; y < J72VM_H; y += J72VM_STEP) {
			const u32 *row = src->vaddr + y * fb->pitches[0];

			for (x = 0; x < J72VM_W; x += J72VM_STEP)
				buf->pixels[y / J72VM_STEP][x / J72VM_STEP] =
					row[x] & 0x00ffffff;
		}
done:
		smp_store_release(&buf->seq, seq + 2);
	}
}
