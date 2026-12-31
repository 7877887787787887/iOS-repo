#!/usr/bin/env python3
"""Exercise J72t touch decoding with synthetic frames and a host input sink."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess as sp
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--work", type=Path, default=Path(os.environ.get("J72T_WORK", ".")))
parser.add_argument("--zig", type=Path, help="Windows host cross-check with Zig cc and Python fdt")
parser.add_argument("--launch", type=Path, help="H4 trial and pair directory (requires --touch-build)")
parser.add_argument("--touch-build", type=Path, help="Output of build-j72t-touch.sh")
args = parser.parse_args()
if not __debug__ or bool(args.launch) != bool(args.touch_build):
    parser.error("Enable assertions and supply --launch and --touch-build together")
work = args.work
src = work / "kernel-android-source/drivers/input"
dtb = work / "kernel-android-v2/arch/arm64/boot/dts/apple/s8003-j72t.dtb"
driver_path = src / "touchscreen/apple_z2.c"
if args.launch:
    dtb = args.launch / "trial/s8003-j72t.dtb"
    src = args.touch_build / "build/source/drivers/input"
    driver_path = args.touch_build / "module/apple_z2.c"
    def vendor(path):
        return sp.check_output(["debugfs", "-R", "cat " + path, args.launch / "pair/vendor.img"])
    module = vendor("/lib/modules/apple_z2.ko")
    assert module == driver_path.with_suffix(".ko").read_bytes(), "different module in vendor"
    assert hashlib.sha256(module).hexdigest() == "4334d52f166ea1cda67f742d1cf88b0902a859bb1b93e191224fef3565c73f60"
    assert hashlib.sha256(driver_path.read_bytes()).hexdigest() == "c77611b3a10b27b8890482e99778bb88e83735bec2f880f7ad5d6d6e81c3cf34"
    assert hashlib.sha256((src / "touchscreen.c").read_bytes()).hexdigest() == "f8dcfa9d5afd06e6218c6a5edd4634825c64c68695539b07e9151c89187d2563"
panel = "/soc/spi@20a08c000/touchscreen@0"
if args.zig:
    import fdt
    tree = fdt.parse_dtb(dtb.read_bytes())

def dt(node, prop, fmt="s"):
    if args.zig:
        return " ".join(map(str, tree.get_property(prop, node).data))
    return sp.check_output(["fdtget", "-t", fmt, dtb, node, prop], text=True).strip()

assert dt("/", "compatible").split()[:2] == ["apple,j72t", "apple,s8003"]
assert dt(panel, "compatible") == "apple,j71t-touchscreen"
attrs = ([prop.name for prop in tree.get_node(panel).props] if args.zig else
         sp.check_output(["fdtget", "-p", dtb, panel], text=True).splitlines())
assert "touchscreen-inverted-y" in attrs
assert not {"touchscreen-inverted-x", "touchscreen-swapped-x-y"}.intersection(attrs)
width, height = [int(dt(panel, "touchscreen-size-" + axis, "u")) for axis in "xy"]
assert (width, height) == (1536, 2048)
driver = driver_path.read_text()
helpers = (src / "touchscreen.c").read_text()
name = re.search(r'apple_z2_j71t_info\s*=\s*\{\s*\.name = "([^"]+)"', driver)[1]
assert name == "iPad6,11 Touchscreen"
idc = work / "aosp/device/apple/j72t-port/android-hal/input" / (re.sub(r"[^A-Za-z0-9_-]", "_", name) + ".idc")
if args.launch:
    assert name.encode() + b"\0" in module
    assert re.search(r'apple_z2_j71t_info\s*=\s*\{[^}]*\.variant = APPLE_Z2_VARIANT_J71T,', driver)
    assert re.search(r'if \(apple_z2_is_j71t\(z2\)\) \{\s*apple_z2_parse_classic_touches\(', driver)
    print("Matched H4 module and J71T classic report path on J72t")
    config = vendor("/usr/idc/" + idc.name).decode()
else:
    config = idc.read_text()
settings = dict(tuple(s.strip() for s in line.split("=", 1)) for line in config.splitlines() if "=" in line)
assert settings["touch.deviceType"] == "touchScreen" and settings["touch.orientationAware"] == "1"
assert settings["device.internal"] == "1" and settings.get("touch.orientation", "0") == "0"

def function(source, start):
    i = source.index(start)
    return source[i:source.index("\n}", i)+2] + "\n"

code = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef uint8_t u8;
typedef int16_t s16;
typedef uint64_t u64;
typedef int64_t s64;
#define DECLARE_BITMAP(a,n) bool a[n]
#define bitmap_zero(a,n) memset(a,0,n)
static bool test_and_set_bit(u8 bit, bool *a) { bool old=a[bit]; a[bit]=true; return old; }
#define DIV_ROUND_CLOSEST_ULL(n,d) (((n)+(d)/2)/(d))
#define swap(a,b) do { unsigned tmp=(a); (a)=(b); (b)=tmp; } while(0)
#define dev_warn_ratelimited(...) ((void)0)
static unsigned get_unaligned_le16(const u8 *p) { return p[0] | (p[1]<<8); }
enum {MT_TOOL_FINGER, ABS_MT_POSITION_X, ABS_MT_POSITION_Y, ABS_MT_TOUCH_MAJOR,
      ABS_MT_TOUCH_MINOR, ABS_MT_ORIENTATION, ABS_X, ABS_Y};
struct touchscreen_properties { unsigned max_x,max_y; bool invert_x,invert_y,swap_x_y; };
struct input_dev { unsigned slot, frames; bool active[256]; int axes[256][8]; };
struct apple_z2 {
    struct input_dev *input_dev;
    struct touchscreen_properties props;
    bool surface_descriptor_valid;
    s16 sensor_min_x,sensor_max_x,sensor_min_y,sensor_max_y;
};
static int input_mt_get_slot_by_key(struct input_dev *d, int id) { (void)d; return id; }
static void input_mt_slot(struct input_dev *d,int id) { d->slot=id; }
static bool input_mt_report_slot_state(struct input_dev *d,int tool,bool on) {
    assert(tool==MT_TOOL_FINGER); d->active[d->slot]=on; return on;
}
static void input_report_abs(struct input_dev *d,int a,int v) {d->axes[d->slot][a]=v;}
static void input_mt_sync_frame(struct input_dev *d) { (void)d; }
static void input_sync(struct input_dev *d) { d->frames++; }
'''
code += "\n".join(re.findall(r"^#define APPLE_Z2_(?:TOUCH_STARTED|TOUCH_MOVED|CLASSIC_\w+)\s+\S+", driver, re.M)) + "\n"
code += function(helpers, "static void\ntouchscreen_apply_prop_to_x_y(")
code += function(helpers, "void touchscreen_report_pos(")
code += function(driver, "static bool apple_z2_scale_iphone7_coord(")
code += function(driver, "static void apple_z2_parse_classic_touches(")
code += r'''
static void pos(u8 *p,int x,int y) {
    p[4]=x; p[5]=(uint16_t)x>>8; p[6]=y; p[7]=(uint16_t)y>>8;
}
// Sweep every logical row and column in both directions through the same
// parser and orientation code used above. Report order alternates each
// frame so tracking must follow the contact IDs, including at crossings.
static void touch_sweep(struct apple_z2 *d) {
    struct input_dev *input=d->input_dev;
    unsigned frames=input->frames;
    u8 report[62]={0x43,0,22,[16]=2,[17]=20};
    for (unsigned pass=0;pass<8;pass++) {
        unsigned length=(pass&2) ? W : H;
        for (unsigned i=0;i<length;i++) {
            unsigned p=(pass&1) ? length-1-i : i;
            unsigned x=(pass&2) ? p : W/2;
            unsigned y=(pass&2) ? H/2 : p;
            report[0]=i ? 0x44 : 0x43;
            for (unsigned n=0;n<2;n++) {
                u8 *contact=report+22+20*(n^(i&1));
                int col=n ? W-1-x : x;
                int row=n ? H-1-y : y;
                contact[0]=n ? 7 : 3;
                contact[1]=i ? APPLE_Z2_TOUCH_MOVED : APPLE_Z2_TOUCH_STARTED;
                pos(contact,-7500+(col*15000+(W-1)/2)/(W-1),
                    -10000+((H-1-row)*20000+(H-1)/2)/(H-1));
            }
            apple_z2_parse_classic_touches(d,report,sizeof report);
            frames++;
            assert(input->frames==frames && input->active[3] && input->active[7]);
            assert(input->axes[3][ABS_MT_POSITION_X]==(int)x);
            assert(input->axes[3][ABS_MT_POSITION_Y]==(int)y);
            assert(input->axes[7][ABS_MT_POSITION_X]==(int)(W-1-x));
            assert(input->axes[7][ABS_MT_POSITION_Y]==(int)(H-1-y));
        }
        report[0]=0x45;
        report[23]=report[43]=0;
        apple_z2_parse_classic_touches(d,report,sizeof report);
        frames++;
        assert(input->frames==frames && !input->active[3] && !input->active[7]);
    }
    printf("PASS two-contact sweeps: %d position frames and eight releases across %d x %d\n",
           4*(W+H),W,H);
}
int main(void) {
    struct input_dev input={0};
    // Synthetic descriptor endpoints cover the full panel including negative coordinates.
    struct apple_z2 d={&input,{W-1,H-1,false,true,false},true,-7500,7500,-10000,10000};
    u8 buf[62]={0x43,0,22,[16]=2,[17]=20,[22]=3,[23]=3,[42]=7,[43]=3};
    u8 *a=buf+22,*b=buf+42;
    pos(a,-7500,10000); pos(b,7500,-10000);
    apple_z2_parse_classic_touches(&d,buf,sizeof buf);
    assert(input.frames==1 && input.active[3] && input.active[7]);
    assert(input.axes[3][ABS_MT_POSITION_X]==0 && input.axes[3][ABS_MT_POSITION_Y]==0);
    assert(input.axes[7][ABS_MT_POSITION_X]==W-1 && input.axes[7][ABS_MT_POSITION_Y]==H-1);
    a[0]=7; b[0]=3; a[1]=b[1]=4; buf[0]=0x44;
    pos(a,0,0); pos(b,-7500,-10000);
    apple_z2_parse_classic_touches(&d,buf,sizeof buf);
    assert(input.axes[7][ABS_MT_POSITION_X]==W/2 && input.axes[7][ABS_MT_POSITION_Y]==H/2-1);
    assert(input.axes[3][ABS_MT_POSITION_X]==0 && input.axes[3][ABS_MT_POSITION_Y]==H-1);
    pos(a,8000,11000); b[1]=0; buf[0]=0x45;
    apple_z2_parse_classic_touches(&d,buf,sizeof buf);
    assert(!input.active[3] && input.active[7] && input.frames==3);
    assert(input.axes[7][ABS_MT_POSITION_X]==W-1 && input.axes[7][ABS_MT_POSITION_Y]==0);
    for(size_t i=0;i<sizeof buf;i++) apple_z2_parse_classic_touches(&d,buf,i);
    b[0]=7; a[1]=0;
    apple_z2_parse_classic_touches(&d,buf,sizeof buf);
    assert(input.frames==3 && input.active[7]);
    b[0]=3; d.surface_descriptor_valid=false;
    apple_z2_parse_classic_touches(&d,buf,sizeof buf);
    assert(input.frames==3 && input.active[7]);
    d.surface_descriptor_valid=true;
    input=(struct input_dev){0};
    touch_sweep(&d);
    puts("PASS J72t touch parser: corners, center, two IDs, motion, release, bounds and rejected frames");
}
'''
with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    (root / "touch.c").write_text(code)
    if args.zig:
        cc, exe = [str(args.zig.resolve()), "cc"], "touch.exe"
    else:
        cc, exe = ["nice", "-n", "18", "cc", "-fsanitize=address,undefined",
                   "-fno-sanitize-recover=all", "-no-pie"], "touch"
    sp.run([*cc, "-std=c11", "-O1", "-Wall", "-Werror", "-UNDEBUG",
            f"-DW={width}", f"-DH={height}", "touch.c", "-o", exe], cwd=root, check=True)
    sp.run([root / exe], check=True)
