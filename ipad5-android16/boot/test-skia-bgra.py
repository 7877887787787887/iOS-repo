#!/usr/bin/env python3
"""Exercise the actual Skia mapping source with a small host-side mock.

This checks format selection, not EGL import, rendering or the iPad GPU.
"""
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
patch = runpy.run_path(str(here.parent / 'skia-bgra-patch.py'))
apply = patch['apply']
if len(sys.argv) != 2:
    raise SystemExit('Usage: test-skia-bgra.py AOSP_ROOT')
root = Path(sys.argv[1])
source = (root / 'external/skia/src/gpu/ganesh/gl/AHardwareBufferGL.cpp').read_text()
header = (root / 'frameworks/native/libs/nativewindow/include/vndk/hardware_buffer.h').read_text()
color = (root / 'external/skia/src/gpu/android/AHardwareBufferUtils.cpp').read_text()
if not re.search(r'AHARDWAREBUFFER_FORMAT_B8G8R8A8_UNORM\s*=\s*5\s*,', header):
    raise SystemExit('Unexpected Android BGRA format constant')
if not re.search(r'case AHARDWAREBUFFER_FORMAT_B8G8R8A8_UNORM:\s*return kBGRA_8888_SkColorType;', color):
    raise SystemExit('Unexpected Skia BGRA color-type mapping')
modified = apply(source)
for invalid in (source.replace(patch['ANCHOR'], ''), source + '\n' + patch['ANCHOR'], modified):
    try:
        apply(invalid)
    except ValueError:
        pass
    else:
        raise SystemExit('Patch accepted an unexpected format table')

def function(code, name):
    start = code.index('GrBackendFormat GetGLBackendFormat(')
    end = code.index('\nclass GLTextureHelper', start)
    return code[start:end].replace('GetGLBackendFormat(', name + '(', 1)

mock = r'''
#include <cassert>
#include <cstdint>
enum { AHARDWAREBUFFER_FORMAT_R8G8B8A8_UNORM=1, AHARDWAREBUFFER_FORMAT_R8G8B8X8_UNORM=2,
       AHARDWAREBUFFER_FORMAT_R8G8B8_UNORM=3, AHARDWAREBUFFER_FORMAT_R5G6B5_UNORM=4,
       AHARDWAREBUFFER_FORMAT_B8G8R8A8_UNORM=5, AHARDWAREBUFFER_FORMAT_R16G16B16A16_FLOAT=0x16,
       AHARDWAREBUFFER_FORMAT_R10G10B10A2_UNORM=0x2b, AHARDWAREBUFFER_FORMAT_R8_UNORM=0x38,
       GR_GL_RGBA8=11, GR_GL_RGBA16F=12, GR_GL_RGB565=13, GR_GL_RGB10_A2=14,
       GR_GL_RGB8=15, GR_GL_R8=16, GR_GL_BGRA8=17, GR_GL_TEXTURE_EXTERNAL=18 };
enum class GrBackendApi { kOpenGL, kOther };
struct GrDirectContext { GrBackendApi value; GrBackendApi backend() const { return value; } };
struct GrBackendFormat { int fmt=0, target=0; };
namespace GrBackendFormats { GrBackendFormat MakeGL(int f, int t) { return {f, t}; } }
#define SkUNREACHABLE __builtin_unreachable()
#define __ANDROID_API__ 36
'''
checks = r'''
int main() {
    GrDirectContext gl{GrBackendApi::kOpenGL}, other{GrBackendApi::kOther};
    for (uint32_t fmt : {1u, 2u, 3u, 4u, 0x16u, 0x2bu, 0x38u}) for (bool known : {false, true}) {
        auto a=before(&gl, fmt, known), b=after(&gl, fmt, known);
        assert(a.fmt==b.fmt && a.target==b.target && b.target==GR_GL_TEXTURE_EXTERNAL);
    }
    assert(before(&gl, 5, true).fmt==0);
    assert(before(&gl, 5, false).fmt==GR_GL_RGBA8);
    for (bool known : {false, true}) {
        auto bgra=after(&gl, 5, known);
        assert(bgra.fmt==GR_GL_BGRA8 && bgra.target==GR_GL_TEXTURE_EXTERNAL);
        auto unknown_before=before(&gl, 99, known), unknown_after=after(&gl, 99, known);
        assert(unknown_before.fmt==unknown_after.fmt && unknown_before.target==unknown_after.target);
        assert(after(&other, 5, known).fmt==0);
    }
}
'''
with tempfile.TemporaryDirectory(prefix='j72t-skia-') as directory:
    cpp = Path(directory) / 'test.cpp'
    cpp.write_text('#include <initializer_list>\n' + mock + function(source, 'before') +
                   function(modified, 'after') + checks)
    exe = Path(directory) / 'test'
    subprocess.run(['c++', '-std=c++17', '-Wall', '-Wextra', '-Werror',
                    '-fsanitize=address,undefined', str(cpp), '-o', str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
print('PASS BGRA mapping, unchanged known formats, unknown fallback, non-GL and rejected source drift')
print('LIMIT host-side selection test; no EGL import or physical display')
