"""Exercise the actual staged ADBE startup functions with simulated DRM ownership."""
from pathlib import Path
import subprocess
import sys
import tempfile

stage = Path(sys.argv[1])
allocator = (stage / "minigbm/cros_gralloc/cros_gralloc_driver.cc").read_text()
composer = (stage / "drm_hwcomposer/hwc2_device/HwcDisplay.cpp").read_text()


def body(src, prefix):
    start = src.index(prefix)
    return src[start:src.index("\n}", start) + 2]


code = r"""
#include <cassert>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <cstdio>
#include <utility>
#include <fcntl.h>
struct driver { const char *name; } adbe{"adbe"}, other{"other"};
static driver *selected;
static int master, drop_result, drops, destroys, closes, queries;
int test_open(const char *, int, int) { return 17; }
int test_close(int fd) { assert(fd==17); ++closes; return 0; }
#define open test_open
#define close test_close
#define DRM_DIR_NAME "/dev/dri"
driver *drv_create(int fd) { assert(fd==17); return selected; }
const char *drv_get_name(driver *d) { return d->name; }
void drv_destroy(driver *d) { assert(d == selected); ++destroys; }
int drmIsMaster(int fd) { assert(fd==17); ++queries; return master; }
int drmDropMaster(int fd) { assert(fd==17); ++drops; return drop_result; }
""" + body(allocator, "static struct driver *init_try_node(") + r"""
struct HwcDisplay {
    bool headless = true;
    bool IsInHeadlessMode() { return headless; }
    int handle_ = 0;
    struct { int mm_width = 135; } configs_;
    struct EDID {
        std::pair<int,int> bounds{135, 180};
        auto GetBoundsMm() { return bounds; }
    } edid;
    EDID *GetEdid() { assert(!headless); return &edid; }
    auto GetDisplayBoundsMm() -> std::pair<int,int>;
};
#define ALOGE(...) (void)0
""" + body(composer, "auto HwcDisplay::GetDisplayBoundsMm()") + r"""
void alloc(driver *chosen, int owns, int err, driver *expected,
           int checks, int calls, int freed, int closed) {
    selected = chosen;
    master = owns;
    drop_result = err;
    queries = drops = destroys = closes = 0;
    assert(init_try_node(0, "%s/card%d") == expected);
    assert(queries==checks && drops==calls && destroys==freed && closes==closed);
}
int main() {
    alloc(nullptr, 0, 0, nullptr, 0, 0, 0, 1);
    alloc(&other, 1, 0, &other, 0, 0, 0, 0);
    alloc(&adbe, 0, 0, &adbe, 1, 0, 0, 0);
    alloc(&adbe, 1, 0, &adbe, 1, 1, 0, 0);
    alloc(&adbe, 1, -1, nullptr, 1, 1, 1, 1);
    HwcDisplay display;
    assert(display.GetDisplayBoundsMm() == std::make_pair(-1,-1));
    display.headless = false;
    assert(display.GetDisplayBoundsMm() == std::make_pair(135,180));
    display.edid.bounds = {-1,-1};
    assert(display.GetDisplayBoundsMm() == std::make_pair(135,-1));
}
"""
with tempfile.TemporaryDirectory() as tmp:
    exe = Path(tmp) / "display-test"
    subprocess.run(["g++", "-std=c++17", "-Wall", "-Werror", "-x", "c++", "-", "-o", exe],
                   input=code, text=True, check=True)
    subprocess.run([exe], check=True)
    print("PASS five DRM allocation scenarios and three display dimension scenarios")
