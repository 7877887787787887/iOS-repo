#include "pvr-mapper5-adapter.h"
#include "pvr-mapper5-fixture.h"
#include <assert.h>
#include <stdio.h>

struct mock { int imported, freed, calls, fail_import, null_import, fail_type, oversize, fail_free, corrupt; };
static int import_buffer(void *ctx, const void *original, void **out) {
    struct mock *m = ctx; assert(original == m); m->imported++;
    if (m->fail_import) return -1;
    *out = m->null_import ? NULL : m; return 0;
}
static int metadata(void *ctx, const void *handle, int64_t type, void *out, size_t cap) {
    struct mock *m = ctx; assert(handle == m); m->calls++;
    if (m->fail_type == type) return -1;
    if (m->oversize == type) return (int)cap + 1;
    const unsigned char *data; size_t size;
    if (type == 7) { data = fixture_7; size = sizeof fixture_7; }
    else if (type == 8) { data = fixture_8; size = sizeof fixture_8; }
    else { assert(type == 15); data = fixture_15; size = sizeof fixture_15; }
    assert(size <= cap); memcpy(out, data, size);
    if (m->corrupt == type) ((unsigned char *)out)[0] ^= 1;
    return (int)size;
}
static int release_buffer(void *ctx, const void *handle) {
    struct mock *m = ctx; assert(handle == m); m->freed++; return m->fail_free ? -1 : 0;
}
static bool query(struct mock *m, struct j72_m5_layout *out) {
    struct j72_m5_ops ops = {m, import_buffer, metadata, release_buffer};
    return j72_m5_query(&ops,m,0x34324241,1536,48,6144,out);
}
int main(void) {
    struct mock m = {0}; struct j72_m5_layout out = {1,2,3};
    assert(query(&m,&out)); assert(m.imported==1 && m.calls==3 && m.freed==1);
    assert(out.fourcc==0x34324241 && out.stride==6144 && out.size==294912);
    const int types[] = {7,8,15};
    for (unsigned i=0;i<3;i++) for (int mode=0;mode<3;mode++) {
        m=(struct mock){0}; out=(struct j72_m5_layout){1,2,3};
        if (mode==0) m.fail_type=types[i]; else if (mode==1) m.oversize=types[i]; else m.corrupt=types[i];
        assert(!query(&m,&out)); assert(m.imported==1 && m.calls==3 && m.freed==1);
        assert(out.fourcc==1 && out.stride==2 && out.size==3);
    }
    m=(struct mock){.fail_import=1}; assert(!query(&m,&out)); assert(m.imported==1 && !m.calls && !m.freed);
    m=(struct mock){.null_import=1}; assert(!query(&m,&out)); assert(m.imported==1 && !m.calls && !m.freed);
    m=(struct mock){.fail_free=1}; out=(struct j72_m5_layout){1,2,3};
    assert(!query(&m,&out)); assert(m.imported==1 && m.calls==3 && m.freed==1 && out.fourcc==1);
    assert(!j72_m5_query(NULL,&m,0x34324241,1536,48,6144,&out));
    puts("PASS Mapper 5 adapter success, metadata errors, cleanup and ownership");
}
