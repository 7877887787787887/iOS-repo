#include "pvr-mapper5-layout.h"
#include "pvr-mapper5-fixture.h"
#include <assert.h>
#include <stdio.h>

static uint8_t f[sizeof(fixture_7)], m[sizeof(fixture_8)], p[sizeof(fixture_15)];
static struct j72_m5_layout out;
static void reset(void) { memcpy(f, fixture_7, sizeof f); memcpy(m, fixture_8, sizeof m); memcpy(p, fixture_15, sizeof p); }
static bool check(size_t fs, size_t ms, size_t ps) {
    return j72_m5_decode(f, fs, m, ms, p, ps, 0x34324241, 1536, 48, 6144, &out);
}
static void set64(size_t at, uint64_t x) { for (unsigned i=0;i<8;i++) p[at+i]=(uint8_t)(x>>(i*8)); }
int main(void) {
    reset(); assert(check(sizeof f, sizeof m, sizeof p));
    assert(out.fourcc==0x34324241 && out.stride==6144 && out.size==294912);
    assert(j72_m5_fits_backing(&out,294912));
    assert(j72_m5_fits_backing(&out,294913));
    assert(!j72_m5_fits_backing(&out,294911));
    assert(!j72_m5_fits_backing(&out,0));
    assert(!j72_m5_fits_backing(&out,-1));
    assert(!j72_m5_fits_backing(NULL,294912));
    for(size_t n=0;n<sizeof f;n++) assert(!check(n,sizeof m,sizeof p));
    for(size_t n=0;n<sizeof m;n++) assert(!check(sizeof f,n,sizeof p));
    for(size_t n=0;n<sizeof p;n++) assert(!check(sizeof f,sizeof m,n));
    reset(); f[69]^=1; assert(!check(sizeof f,sizeof m,sizeof p));
    reset(); memset(f+69, 0, 4); assert(!j72_m5_decode(f,sizeof f,m,sizeof m,p,sizeof p,0,1536,48,6144,&out));
    reset(); m[69]=1; assert(!check(sizeof f,sizeof m,sizeof p));
    reset(); p[0]=255; assert(!check(sizeof f,sizeof m,sizeof p));
    reset(); p[61]^=1; assert(!check(sizeof f,sizeof m,sizeof p));
    reset(); set64(69,2); assert(!check(sizeof f,sizeof m,sizeof p));
    reset(); set64(77,5); assert(!check(sizeof f,sizeof m,sizeof p));
    reset(); set64(85,UINT64_MAX); assert(!check(sizeof f,sizeof m,sizeof p));
    /* A valid plane must describe the actual channels, not just their count. */
    const size_t component=85, entry=8+57+24, fields=8+57;
    reset(); set64(component+fields,2048); assert(!check(sizeof f,sizeof m,sizeof p));
    reset(); set64(component+fields,1); assert(!check(sizeof f,sizeof m,sizeof p));
    reset(); set64(component+fields+8,16); assert(!check(sizeof f,sizeof m,sizeof p));
    reset(); set64(component+fields+16,16); assert(!check(sizeof f,sizeof m,sizeof p));
    /* BGRA's red and blue components are in opposite byte positions. */
    reset(); f[70]='R';
    set64(component+fields,4096); set64(component+2*entry+fields,1024);
    assert(j72_m5_decode(f,sizeof f,m,sizeof m,p,sizeof p,0x34325241,1536,48,6144,&out));
    set64(component+fields,1024);
    assert(!j72_m5_decode(f,sizeof f,m,sizeof m,p,sizeof p,0x34325241,1536,48,6144,&out));
    /* RGBX has no alpha component; remove the captured fourth entry. */
    reset(); f[69]='X'; set64(77,3);
    memmove(p+component+3*entry,p+component+4*entry,sizeof p-(component+4*entry));
    assert(j72_m5_decode(f,sizeof f,m,sizeof m,p,sizeof p-entry,0x34324258,1536,48,6144,&out));
    set64(component+fields,1073741824);
    assert(!j72_m5_decode(f,sizeof f,m,sizeof m,p,sizeof p-entry,0x34324258,1536,48,6144,&out));
    /* Four component entries, each with an eight-byte length, 57-byte name,
       and three eight-byte fields, precede the plane fields. */
    const size_t plane=69+16+4*(8+57+24);
    reset(); set64(plane,1); assert(!check(sizeof f,sizeof m,sizeof p));
    reset(); set64(plane+8,16); assert(!check(sizeof f,sizeof m,sizeof p));
    reset(); set64(plane+16,1); assert(!check(sizeof f,sizeof m,sizeof p));
    reset(); set64(plane+24,1535); assert(!check(sizeof f,sizeof m,sizeof p));
    reset(); set64(plane+32,49); assert(!check(sizeof f,sizeof m,sizeof p));
    reset(); set64(plane+40,1); assert(!check(sizeof f,sizeof m,sizeof p));
    reset(); set64(plane+48,2); assert(!check(sizeof f,sizeof m,sizeof p));
    reset(); set64(plane+56,2); assert(!check(sizeof f,sizeof m,sizeof p));
    reset(); assert(!j72_m5_decode(NULL,sizeof f,m,sizeof m,p,sizeof p,0x34324241,1536,48,6144,&out));
    assert(!j72_m5_decode(f,sizeof f,m,sizeof m,p,sizeof p,0x34324241,1536,48,6144,NULL));
    puts("PASS Mapper 5 captured metadata and malformed inputs");
}
