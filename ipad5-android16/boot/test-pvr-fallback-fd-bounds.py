#!/usr/bin/env python3
"""Compile the actual Mesa fallback functions with controlled gralloc stubs."""
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
if len(sys.argv) != 2:
    raise SystemExit('Expected the pinned Mesa source directory')
source = Path(sys.argv[1]).resolve(strict=True) / 'src/util/u_gralloc/u_gralloc_fallback.c'
with tempfile.TemporaryDirectory(prefix='j72-fallback-check-') as temp:
    root = Path(temp)
    target = root / 'src/util/u_gralloc/u_gralloc_fallback.c'
    target.parent.mkdir(parents=True)
    target.write_bytes(source.read_bytes())
    subprocess.run(['patch','-s','-d',str(root),'-p1','-i',
                    str(HERE / 'pvr-fallback-fd-bounds.patch')], check=True)
    text = target.read_text()
    start = text.index('static unsigned\nget_native_buffer_fds(')
    end = text.index('\nstatic int\ndestroy(', start)
    functions = text[start:end]
    prefix = r"""
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef struct { int numFds; int data[5]; } native_handle_t;
struct u_gralloc { int placeholder; };
struct u_gralloc_buffer_handle { native_handle_t *handle; int hal_format, pixel_stride; };
struct u_gralloc_buffer_basic_info { int num_planes, fds[4], drm_fourcc, strides[4]; uint64_t modifier; };
struct android_ycbcr { int placeholder; };
typedef struct gralloc_module {
  int (*lock_ycbcr)(const struct gralloc_module *, native_handle_t *, int, int, int, int, int, struct android_ycbcr *);
  int (*unlock)(const struct gralloc_module *, native_handle_t *);
} gralloc_module_t;
struct fallback_gralloc { struct u_gralloc base; gralloc_module_t *gralloc_module; };
#define HAL_PIXEL_FORMAT_IMPLEMENTATION_DEFINED 100
#define DRM_FORMAT_MOD_INVALID UINT64_MAX
#define mesa_logw(...) ((void)0)
#define mesa_loge(...) ((void)0)
static int wanted_planes;
static int mock_lock(const gralloc_module_t *g,native_handle_t *h,int a,int b,int c,int d,int e,struct android_ycbcr *o)
{ (void)g;(void)h;(void)a;(void)b;(void)c;(void)d;(void)e;(void)o;return 0; }
static int mock_unlock(const gralloc_module_t *g,native_handle_t *h) { (void)g;(void)h;return 0; }
static int bufferinfo_from_ycbcr(struct android_ycbcr *v,struct u_gralloc_buffer_handle *h,struct u_gralloc_buffer_basic_info *o)
{ (void)v;(void)h;o->num_planes=wanted_planes;return 0; }
static int is_hal_format_yuv(int format) { return format == 7; }
static int get_fourcc_from_hal_format(int format) { return format; }
static int get_hal_format_bpp(int format) { (void)format;return 4; }
"""
    suffix = r"""
int main(void) {
    native_handle_t n={.numFds=1,.data={10,11,12,13,14}};
    struct u_gralloc_buffer_handle h={.handle=&n,.hal_format=7,.pixel_stride=8};
    struct u_gralloc_buffer_basic_info out;
    gralloc_module_t module={.lock_ycbcr=mock_lock,.unlock=mock_unlock};
    struct fallback_gralloc gr={.gralloc_module=&module};
    assert(fallback_gralloc_get_buffer_info(&gr.base,NULL,&out)==-EINVAL);
    assert(fallback_gralloc_get_buffer_info(&gr.base,&h,NULL)==-EINVAL);
    native_handle_t *saved=h.handle;h.handle=NULL;
    assert(fallback_gralloc_get_buffer_info(&gr.base,&h,&out)==-EINVAL);h.handle=saved;
    int invalid[]={-1,0,4,INT_MAX};
    for (unsigned i=0;i<sizeof(invalid)/sizeof(invalid[0]);i++) {
        n.numFds=invalid[i];
        assert(fallback_gralloc_get_yuv_info(&gr.base,&h,&out)==-EINVAL);
    }
    n.numFds=1;wanted_planes=3;memset(&out,0,sizeof(out));
    assert(!fallback_gralloc_get_yuv_info(&gr.base,&h,&out));
    assert(out.fds[0]==10 && out.fds[1]==10 && out.fds[2]==10);
    n.numFds=2;wanted_planes=2;memset(&out,0x55,sizeof(out));
    assert(!fallback_gralloc_get_yuv_info(&gr.base,&h,&out));
    assert(out.fds[0]==10 && out.fds[1]==11 && out.fds[2]==0x55555555);
    n.numFds=3;wanted_planes=3;
    assert(!fallback_gralloc_get_yuv_info(&gr.base,&h,&out));
    assert(out.fds[0]==10 && out.fds[1]==11 && out.fds[2]==12);
    n.numFds=2;wanted_planes=3;
    assert(fallback_gralloc_get_yuv_info(&gr.base,&h,&out)==-EINVAL);
    n.numFds=1;wanted_planes=0;
    assert(fallback_gralloc_get_yuv_info(&gr.base,&h,&out)==-EINVAL);
    wanted_planes=4;
    assert(fallback_gralloc_get_yuv_info(&gr.base,&h,&out)==-EINVAL);
    wanted_planes=2;module.unlock=NULL;
    assert(fallback_gralloc_get_yuv_info(&gr.base,&h,&out)==-EINVAL);
    module.unlock=mock_unlock;h.hal_format=8;
    assert(!fallback_gralloc_get_buffer_info(&gr.base,&h,&out));
    assert(out.num_planes==1 && out.fds[0]==10 && out.strides[0]==32);
    puts("PASS malformed handle counts, plane counts and mismatched descriptors rejected");
    puts("PASS single-FD, two-plane, three-plane and RGB fallback paths");
    return 0;
}
"""
    test = root / 'test.c'
    test.write_text(prefix + functions + suffix)
    binary = root / 'test'
    subprocess.run(['cc','-std=c11','-O1','-g','-Wall','-Wextra','-Werror',
                    '-fsanitize=address,undefined','-fno-omit-frame-pointer',
                    str(test),'-o',str(binary)], check=True)
    subprocess.run([str(binary)], check=True)
    old = source.read_text()
    begin = old.index('static unsigned\nget_native_buffer_fds(')
    end = old.index('\nstatic int\nfallback_gralloc_get_yuv_info(', begin)
    baseline = root / 'baseline.c'
    baseline.write_text('''#include <stdint.h>
typedef struct { int numFds; int data[5]; } native_handle_t;
''' + old[begin:end] + '''
int main(void) {
  native_handle_t h = {.numFds=4,.data={1,2,3,4}};
  int out[3];
  return (int)get_native_buffer_fds(&h,out);
}
''')
    old_binary = root / 'baseline'
    subprocess.run(['cc','-std=c11','-O1','-g','-fsanitize=address,undefined',
                    '-fno-omit-frame-pointer',str(baseline),'-o',str(old_binary)],check=True)
    result = subprocess.run([str(old_binary)],capture_output=True,text=True)
    if result.returncode == 0 or 'stack-buffer-overflow' not in result.stderr:
        raise SystemExit('Baseline control did not demonstrate the overflow')
    print('PASS unpatched four-FD control detected a stack buffer overflow')
    print('LIMIT mocked gralloc functions; no YUV GPU import or physical iPad tested')
