/* Android 16 private ADBE VM. No pixel data or guest addresses are recorded. */
#include <time.h>
#include <stdatomic.h>

struct h4_map_event {
	uint64_t magic;
	uint32_t serial, pid, buffer, action;
	uint64_t usage;
	int64_t start, finish, cpu_start, cpu_finish;
};

_Static_assert(sizeof(struct h4_map_event) == 64, "unexpected H4 mapping layout");
static volatile struct h4_map_event h4_history[1024] __attribute__((aligned(64)));
static uint32_t h4_serial;
static atomic_uint h4_count;

static int64_t h4_now(clockid_t clock)
{
	struct timespec ts;
	return clock_gettime(clock, &ts) ? 0 : (int64_t)ts.tv_sec * 1000000000 + ts.tv_nsec;
}

static bool h4_layout(const struct bo *bo)
{
	const struct bo_metadata *m = &bo->meta;
#ifdef J72_VM_HOME_MAP
	/* Only the translucent CPU Canvas profile of the private KVM guest.
	 * App UIDs change each boot. Match Launcher3's PID again in the audit. */
	const uid_t uid = getuid();
	if (uid < 10000 || uid > 19999 ||
	    m->use_flags != (BO_USE_SW_READ_OFTEN | BO_USE_SW_WRITE_OFTEN | BO_USE_TEXTURE))
		return false;
	const uint32_t format = DRM_FORMAT_ABGR8888;
#else
	const uint32_t format = DRM_FORMAT_XBGR8888;
#endif
	return !bo->is_test_buffer && bo->drv->backend == &backend_adbe &&
	       !bo->drv->backend->bo_flush && !bo->drv->backend->bo_invalidate &&
	       m->width == 1536 && m->height == 2048 && m->format == format &&
	       m->num_planes == 1 && m->strides[0] == 6144 && !m->offsets[0] &&
	       m->sizes[0] == 6144 * 2048 && !m->format_modifier &&
	       !(m->use_flags & (BO_USE_PROTECTED | BO_USE_CAMERA_READ | BO_USE_CAMERA_WRITE |
	                         BO_USE_HW_VIDEO_DECODER | BO_USE_HW_VIDEO_ENCODER));
}

static struct h4_map_event h4_begin(const struct bo *bo, uint32_t flags, uint32_t action)
{
	struct h4_map_event e = {0};
	/* A single writer per process, the Canvas UI thread. */
	if (h4_layout(bo) &&
#ifndef J72_VM_HOME_MAP
	    getuid() == 1000 &&
#endif
	    getpid() == gettid()) {
		e.pid = getpid();
		e.usage = bo->meta.use_flags;
		e.buffer = bo->handle.u32;
		e.action = action | (flags << 8);
		e.cpu_start = h4_now(CLOCK_THREAD_CPUTIME_ID);
		e.start = h4_now(CLOCK_MONOTONIC);
	}
	return e;
}

static void h4_end(struct h4_map_event e, bool held)
{
	if (!e.pid)
		return;
	e.finish = h4_now(CLOCK_MONOTONIC);
	e.cpu_finish = h4_now(CLOCK_THREAD_CPUTIME_ID);
	if (held)
		e.action |= 0x10;
	e.serial = ++h4_serial;
	volatile struct h4_map_event *row = &h4_history[(e.serial-1) % 1024];
	*row = e;
#ifdef J72_VM_HOME_MAP
	row->magic = UINT64_C(0x3150414d4843374a); /* J7CHMAP1 */
#else
	row->magic = UINT64_C(0x3150414d3443374a); /* J7C4MAP1 */
#endif
}

/* Hold one additional reference under the regular mappings lock. The
 * actual lock/unlock path still calls invalidate and flush_or_unmap.
 * Never retain a different permission or grant another CPU access. */
static void h4_hold(struct bo *bo, struct mapping *map, const struct h4_map_event *e)
{
#ifdef J72_VM_HOLD_MAP
	const uint64_t required = BO_USE_SW_READ_OFTEN | BO_USE_SW_WRITE_OFTEN;
	if (!e->pid || bo->h4_map || (bo->meta.use_flags & required) != required ||
	    map->vma->map_flags != BO_MAP_READ_WRITE || map->refcount != 1)
		return;
	if (atomic_fetch_add(&h4_count, 1) >= 4) {
		atomic_fetch_sub(&h4_count, 1);
		return;
	}
	map->refcount++;
	bo->h4_map = map;
#endif
}

static void h4_release(struct bo *bo)
{
	if (!bo->h4_map)
		return;
	drv_bo_unmap(bo, bo->h4_map);
	bo->h4_map = NULL;
	atomic_fetch_sub(&h4_count, 1);
}
