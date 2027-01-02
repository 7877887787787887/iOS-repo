/* Use the actual patched minigbm bookkeeping with a fake ADBE mapping. */
#include <assert.h>
#include <stdint.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

static uid_t test_uid = 1000;
static pid_t test_thread = 100;
#define getuid() test_uid
#define getpid() 100
#define gettid() test_thread
#include "drv.c"

static unsigned maps, unmaps;
static void *fake_map(struct bo *bo, struct vma *vma, uint32_t flags)
{
	static char page[4096];
	maps++;
	return page;
}

static int fake_unmap(struct bo *bo, struct vma *vma)
{
	unmaps++;
	return 0;
}

const struct backend backend_adbe = {
	.name = "adbe", .bo_map = fake_map,
	.bo_unmap = fake_unmap,
};

static struct driver driver = {
	.backend = &backend_adbe, .mappings_lock = PTHREAD_MUTEX_INITIALIZER,
};

static struct bo panel(unsigned id)
{
	struct bo x = {
		.drv = &driver, .handle.u32 = id,
		.meta = { .width = 1536, .height = 2048, .format = DRM_FORMAT_XBGR8888,
			.num_planes = 1, .strides = {6144}, .sizes = {6144 * 2048},
			.use_flags = BO_USE_SW_READ_OFTEN | BO_USE_SW_WRITE_OFTEN },
	};
#ifdef J72_VM_HOME_MAP
	x.meta.format = DRM_FORMAT_ABGR8888;
	x.meta.use_flags |= BO_USE_TEXTURE;
#endif
	return x;
}

static void draw(struct bo *bo, unsigned flags, unsigned inset)
{
	struct rectangle r = {0, inset, 1536, 2048 - inset};
	struct mapping *map = NULL;
	assert(drv_bo_map(bo, &r, flags, &map, 0) != MAP_FAILED);
	assert(map->vma->map_flags == flags);
	assert(drv_bo_flush_or_unmap(bo, map) == 0);
}

int main(void)
{
	driver.mappings = drv_array_init(sizeof(struct mapping));
	assert(driver.mappings);
#ifdef J72_VM_HOME_MAP
	test_uid = 10067;
#endif
	struct bo a = panel(1);
	draw(&a, BO_MAP_READ_WRITE, 0);
	draw(&a, BO_MAP_READ_WRITE, 12);
	draw(&a, BO_MAP_READ_WRITE, 0);
#ifdef J72_VM_HOLD_MAP
	assert(maps == 1 && unmaps == 0 && a.h4_map && a.h4_map->refcount == 1);
	assert(h4_history[0].action == 0x315 && h4_history[2].action == 0x311);
#else
	assert(maps == 3 && unmaps == 3 && !a.h4_map);
	assert(h4_history[0].action == 0x305 && h4_history[2].action == 0x305);
#endif
	assert(h4_serial == 6);
	/* A read-only lock cannot consume the read/write mapping. */
	unsigned before = maps;
	draw(&a, BO_MAP_READ, 0);
	assert(maps == before + 1);
	h4_release(&a);
	assert(!a.h4_map && maps == unmaps && !drv_array_size(driver.mappings));

	struct bo b = panel(2);
#ifdef J72_VM_HOME_MAP
	assert(h4_history[0].magic == UINT64_C(0x3150414d4843374a));
	for (test_uid = 1000; test_uid <= 20000; test_uid += 19000)
		assert(!h4_layout(&b));
	test_uid = 9999;
#else
	test_uid = 10001;
#endif
	draw(&b, BO_MAP_READ_WRITE, 0);
	assert(!b.h4_map);
#ifdef J72_VM_HOME_MAP
	test_uid = 10000;
	assert(h4_layout(&b));
	test_uid = 19999;
	assert(h4_layout(&b));
#else
	test_uid = 1000;
#endif
	test_thread = 101;
	draw(&b, BO_MAP_READ_WRITE, 0);
	assert(!b.h4_map);
	test_thread = 100;
	b.meta.use_flags |= BO_USE_PROTECTED;
	assert(!h4_layout(&b));
	b = panel(2);
	b.meta.use_flags |= BO_USE_CAMERA_WRITE;
	draw(&b, BO_MAP_READ_WRITE, 0);
	assert(!b.h4_map);
	b = panel(2);
#ifdef J72_VM_HOME_MAP
	b.meta.format = DRM_FORMAT_XBGR8888;
#else
	b.meta.format = DRM_FORMAT_ABGR8888;
#endif
	assert(!h4_layout(&b));
	b = panel(2);
	b.meta.strides[0]++;
	assert(!h4_layout(&b));
	b = panel(2);
	b.meta.use_flags = BO_USE_SW_READ_OFTEN;
	draw(&b, BO_MAP_READ_WRITE, 0);
	assert(!b.h4_map);

	struct bo many[5];
	for (unsigned i = 0; i < 5; i++) {
		many[i] = panel(8+i);
		draw(&many[i], BO_MAP_READ_WRITE, 0);
	}
#ifdef J72_VM_HOLD_MAP
	assert(h4_count == 4 && !many[4].h4_map);
	h4_release(&many[0]);
	draw(&many[4], BO_MAP_READ_WRITE, 0);
	assert(h4_count == 4 && many[4].h4_map);
#endif
	for (unsigned i = 0; i < 5; i++)
		h4_release(&many[i]);
	assert(!drv_array_size(driver.mappings) && !h4_count && maps == unmaps);
	drv_array_destroy(driver.mappings);
	puts("PASS map references, access flags, bounds, retention cap and release");
}
