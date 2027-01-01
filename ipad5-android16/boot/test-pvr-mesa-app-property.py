#!/usr/bin/env python3
"""Compile the patched Mesa option lookup against a controlled property stub."""
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
if len(sys.argv) != 2:
    raise SystemExit('Expected the pinned Mesa source directory')
source = Path(sys.argv[1]).resolve(strict=True)
path = source / 'src/util/os_misc.c'
with tempfile.TemporaryDirectory(prefix='j72-mesa-property-') as temp:
    root = Path(temp)
    target = root / 'src/util/os_misc.c'
    target.parent.mkdir(parents=True)
    target.write_bytes(path.read_bytes())
    subprocess.run(['patch', '-s', '-d', str(root), '-p1', '-i',
                    str(HERE / 'pvr-mesa-app-property.patch')], check=True)
    text = target.read_text()
    start = text.index('static char *\nos_get_android_option(')
    end = text.index('\n#endif', start)
    function = text[start:end]
    harness = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#define PROPERTY_VALUE_MAX 92
#define PROPERTY_KEY_MAX 128
#define ARRAY_SIZE(a) ((int)(sizeof(a)/sizeof((a)[0])))
#define thread_local _Thread_local
static unsigned current_uid;
static const char *available;
static int vendor_reads, debug_reads, plain_reads;
static unsigned getuid(void) { return current_uid; }
static size_t strlcpy(char *dst, const char *src, size_t cap) {
    size_t n = strlen(src); if (cap) { size_t k = n < cap - 1 ? n : cap - 1; memcpy(dst, src, k); dst[k]=0; } return n;
}
static size_t strlcat(char *dst, const char *src, size_t cap) {
    size_t n = strlen(dst); return n + (n < cap ? strlcpy(dst+n,src,cap-n) : strlen(src));
}
static int property_get(const char *key, char *out, const char *unused) {
    (void)unused;
    if (!strncmp(key,"debug.",6)) debug_reads++;
    else if (!strncmp(key,"vendor.",7)) vendor_reads++;
    else plain_reads++;
    if (available && !strcmp(key,available)) { strcpy(out,"test"); return 4; }
    return 0;
}
#include <ctype.h>
""" + function + r"""
static void reset(unsigned uid,const char *key) {
    current_uid=uid; available=key; vendor_reads=debug_reads=plain_reads=0;
}
int main(void) {
    unsigned apps[] = {10000, 10123, 99000, 110123, 199000};
    for (int i=0;i<ARRAY_SIZE(apps);i++) {
        reset(apps[i],"vendor.mesa.example");
        assert(os_get_android_option("MESA_EXAMPLE")==NULL);
        assert(debug_reads==1 && vendor_reads==0 && plain_reads==1);
        reset(apps[i],"debug.mesa.example");
        assert(!strcmp(os_get_android_option("MESA_EXAMPLE"),"test"));
        assert(debug_reads==1 && vendor_reads==0 && plain_reads==0);
        reset(apps[i],"mesa.example");
        assert(!strcmp(os_get_android_option("MESA_EXAMPLE"),"test"));
        assert(debug_reads==1 && vendor_reads==0 && plain_reads==1);
    }
    unsigned services[] = {0,1000,2000,101000};
    for (int i=0;i<ARRAY_SIZE(services);i++) {
        reset(services[i],"vendor.mesa.example");
        assert(!strcmp(os_get_android_option("MESA_EXAMPLE"),"test"));
        assert(debug_reads==1 && vendor_reads==1 && plain_reads==0);
    }
    puts("PASS app and isolated UIDs skip restricted vendor.mesa lookup");
    puts("PASS app debug and unprefixed options and graphics service vendor option preserved");
    return 0;
}
"""
    src = root / 'test.c'
    src.write_text(harness)
    exe = root / 'test'
    subprocess.run(['cc', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
                    str(src), '-o', str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
    print('LIMIT property stub and UID classification; no SELinux runtime or physical GPU tested')
