#!/bin/bash
# Private ARM64 KVM guest. No network, host block devices or persistent writes.
set -euo pipefail
umask 077
[[ $# == 4 ]] || { echo "Usage: J72_MAPPER_CASE=CASE $0 FIXTURE IMAGE_PAIR IPC_PROBE MAPPER_PROBE" >&2; exit 64; }
mapper_case=${J72_MAPPER_CASE:-success}
case "$mapper_case" in success|bad-suffix|undeclared|missing-service|missing-mapper|suffix-error|not-ready) ;; *) exit 64 ;; esac
fixture=$(realpath "$1")
pair=$(realpath "$2")
probe=$(realpath "$3")
buffers=
buffer_hash=
flip=
module=
if [[ $# == 6 ]]; then
    module=$(realpath "$6")
    set -- "${@:1:5}"
fi
if [[ $# == 5 ]]; then flip=$(realpath "$5"); fi
if [[ $# -ge 4 ]]; then buffers=$(realpath "$4"); fi
here=$(dirname "$(realpath "$0")")
export PATH="/usr/sbin:$PATH"
tmp=$(mktemp -d /dev/shm/ipc.XXXXXXXX)
trap 'rm -rf -- "$tmp"' EXIT
export TMPDIR=$tmp
cd "$tmp"
check() {
    [[ -f "$2" && $(sha256sum <"$2") == "$1  -" ]] || { echo "Unexpected $2" >&2; exit 1; }
}
check 2500add55a5435b21d9aa7e7836fc10707ed200087bc2f1e296360a28016cc5f "$fixture/Image"
check 05e48d2ac9eae2ccb0179a3f616e10633f8ff02c0861dbc3ce12440415f1aec7 "$fixture/guest.gz"
check ca2bddf528e77f6c47d43089b3a4cb115d5eaa7256d2e457b8edec5e5069c057 "$probe"
check 7158b7019d01b9c8684a20b19664f1162bb77652cc158324b492270d4560a774 "$pair/system.img"
check 2e13bba179650c3f809623f92626dacf99a08cb11f9061a05b541cde79e2d1ae "$pair/vendor.img"
debugfs -R 'dump /system/apex/com.android.runtime.apex runtime.apex' "$pair/system.img"
python3 - <<'PY'
import zipfile
with zipfile.ZipFile('runtime.apex') as z:
    z.extract('apex_payload.img')
PY
check 65e66dbc45b336e4bb4476a15175dd6116146f86b99417ba7f33d2bd9b954669 "$here/libj72t_mapper5-declared.so"
check be8d6f970ecd21fe76638b8c4b56744f1423631a5a0f618890bd7b20e877e1ba "$here/libvulkan_powervr_mesa.so"
check fa262490a69fb886644ef804c47bf0fc43ea4fa7b628b182218843c150eb6461 "$here/libj72t_test_allocator.so"
mkdir extra
printf "%s" "$mapper_case" > extra/j72-mapper-case
install -m755 "$here/libj72t_test_allocator.so" extra/libj72t_test_allocator.so
install -m755 "$here/libj72t_mapper5-declared.so" extra/libj72t_mapper5.so
for file in vulkan.j72s.so libvulkan_powervr_mesa.so libpowervr_rogue.so pvr-hal-smoke; do
    install -m755 "$here/$file" "extra/$file"
done
observer=()
fliparg=
if [[ -n "$flip" ]]; then
    check b38f7313758a463d875bc925b0433429aa4f7d999148670aafa6b76aa77b88b2 "$flip"
    install -m755 "$flip" extra/ipc-flip
    observer=(python3 "$here/ipc-preview.py")
    fliparg=" j72vm.flip=1"
fi
if [[ -n "$module" ]]; then
    check 09671083fde56bee90d9a503764b3784f2ffc68e24f1be80fd197230a43470dd "$module"
    install -m600 "$module" extra/j72t-vm-fence.ko
    fliparg+=" j72vm.hold=1"
    touch hold-request
fi
cc -O2 -Wall -Wextra -Werror -static -Wl,-z,max-page-size=16384 -o extra/ipc-user "$here/pvr-gralloc-vm-user.c"
chmod 755 extra/ipc-user
if [[ -n "$buffers" ]]; then
    buffer_hash=$(sha256sum <"$buffers")
    buffer_hash=${buffer_hash%% *}
    if [[ "$mapper_case" == success ]]; then
        [[ "$buffer_hash" == 33192062b590b1cfb604a7609c6966fde641f73bf1df99d3ebff5e5f1e7cf7e9 ]] || exit 1
    else
        [[ "$buffer_hash" == ad29631f29d61af5a4f13387eaec8598194d02f430f0dcdadfe1afbe88337197 ]] || exit 1
    fi
    case "$buffer_hash" in
        26abcd64cc0ea85de27e02074857ab805e4e11450d63541ee04dd0bee62536ff|23dffd6dce812a1086cdec8b716f4cee418b1ef8df0f6c68f72fab50c5f1462a|ac7b5c3ac29e12b8d01ffb4a2856d91a35ab9b7f1e8036834764e1022b0b445a|b7c40d19b05357c452bde998afb593d069fe48352392030224b8c5b0b2ab3760|33192062b590b1cfb604a7609c6966fde641f73bf1df99d3ebff5e5f1e7cf7e9|ad29631f29d61af5a4f13387eaec8598194d02f430f0dcdadfe1afbe88337197) ;;
        *) echo "Unexpected ADBE probe" >&2; exit 1 ;;
    esac
    install -m755 "$buffers" extra/adbe-buffers
    if [[ "$buffer_hash" == 23dffd6dce812a1086cdec8b716f4cee418b1ef8df0f6c68f72fab50c5f1462a || "$buffer_hash" == ac7b5c3ac29e12b8d01ffb4a2856d91a35ab9b7f1e8036834764e1022b0b445a || "$buffer_hash" == b7c40d19b05357c452bde998afb593d069fe48352392030224b8c5b0b2ab3760 || "$buffer_hash" == 33192062b590b1cfb604a7609c6966fde641f73bf1df99d3ebff5e5f1e7cf7e9 || "$buffer_hash" == ad29631f29d61af5a4f13387eaec8598194d02f430f0dcdadfe1afbe88337197 ]]; then
        touch extra/adbe-diagnostic
    fi
fi
install -m755 "$here/pvr-discovery-vm-init.sh" extra/j72t-ipc
install -m755 "$probe" extra/gralloc-ipc
gzip -dc "$fixture/guest.gz" > all
(cd extra; printf '%s\n' * | cpio -o -H newc --owner=0:0 --quiet) >> all
gzip -1 < all >trial.gz
cpu=(-smp 2 -m 2048 -nodefaults -display none -nic none -cpu host -accel kvm)
machine=virt,gic-version=2,highmem=off
qemu-system-aarch64 -machine "$machine",dumpdtb=virt.dtb "${cpu[@]}"
fdtput -t s virt.dtb / compatible apple,j72t apple,s8003 apple,arm-platform linux,dummy-virt
if [[ -n "$module" ]]; then
    fdtput -t s virt.dtb / compatible apple,j72t apple,s8003 apple,arm-platform linux,dummy-virt j72t,ipc-fence-test
fi
node=/reserved-memory/nvme-hmb@0
fdtput -p -t x virt.dtb "$node" reg 8 7ee00000 0 1200000
fdtput virt.dtb "$node" no-map
fdtput -t i virt.dtb /reserved-memory '#address-cells' 2
fdtput -t i virt.dtb /reserved-memory '#size-cells' 2
fdtput virt.dtb /reserved-memory ranges
node=/reserved-memory/j72t-preview@90000000
fdtput -p -t x virt.dtb "$node" reg 0 90000000 0 100000
fdtput virt.dtb "$node" no-map
disks=(-device nvme,id=ctrl,serial=J72VMIPCTEST)
ln -s "$pair/system.img" disk1
ln -s "$pair/vendor.img" disk2
ln -s apex_payload.img disk3
for n in 1 2 3; do
    disks+=(-drive file=disk$n,if=none,id=d$n,format=raw,snapshot=on -device nvme-ns,drive=d$n,bus=ctrl,nsid=$n)
done
touch ram
status=0
"${observer[@]}" timeout -k 3 30 qemu-system-aarch64 -machine "$machine",memory-backend=ram \
    -object memory-backend-file,id=ram,size=2048M,mem-path=ram,share=on "${cpu[@]}" \
    -no-reboot -kernel "$fixture/Image" -dtb virt.dtb -initrd trial.gz \
    -append 'rdinit=/j72t-ipc androidboot.hardware=j72t androidboot.fstab_suffix=j72t nr_cpus=2 j72t_return=420-dual console=null j72vm.ipc=1'"$fliparg" \
    "${disks[@]}" || status=$?
python3 - "$#" "$here" "$buffer_hash" "$mapper_case" <<'PY'
import mmap,re,sys,runpy,os
with open('ram','rb') as f, mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as ram:
    reports=set(re.findall(rb'J72IPC_BEGIN\n([\x20-\x7e\n\t\r]{1,12050}\nRC=\d+\n)J72IPC_END\n',ram))
    if len(reports)!=1:
        raise SystemExit("Missing or conflicting guest reports")
    report=reports.pop().decode('ascii')
    print(report,flush=True)
    rows=re.findall(r'^PASS (BGRA|RGBA) shared across PIDs (\d+) and (\d+)$',report,re.M)
    expected=['1536x2048 RGBA','1536x2048 BGRA','2048x1536 RGBA','2047x1535 RGBA',
              '1535x2047 RGBA','1536x48 RGBA','128x128 RGBA','1233x48 RGBA','1233x128 RGBA']
    if ([s for s in report.splitlines() if s.startswith('PASS texture ')]!=
        ['PASS texture '+s for s in expected] or
        report.splitlines().count('PASS portrait retained through 8 replacements and final release')!=1 or
        [r[0] for r in rows]!=[s.split()[1] for s in expected] or
        len({r[1:] for r in rows})!=1 or rows[0][1]==rows[0][2] or '0' in rows[0][1:] or
        'PASS Binder RPC 1536x48 128x128 1233x48 1233x128 RGBA row guards' not in report or
        'PASS two-process Android Binder RPC RGBA BGRA 3145728 pixels each' not in report or
        not report.endswith('\nRC=0\n')):
        raise SystemExit("Incomplete guest test")
    lines=report.splitlines()
    expected_users=['PASS image allocator composer system graphics drmrpc DRM 0666',
                    'PASS graphics denied EACCES 0600']
    names=['gralloc-ipc', 'pvr-hal-smoke'] + (['adbe-buffers'] if sys.argv[1] in ('4','5') else [])
    if sys.argv[1]=='5': names.append('ipc-flip')
    if lines.count('PASS experimental HAL opened and enumerated 6 instance extensions') != 1:
        raise SystemExit('HAL smoke failed')
    if lines.count('PASS experimental HAL created instance and found no physical GPU') != 1:
        raise SystemExit('HAL instance test failed')
    expected_users.extend('PASS uid=1000 gid=1003 groups=1026 caps=0 nnp=1 /data/'+n for n in names)
    if [s for s in lines if s.startswith(('PASS image ','PASS graphics denied','PASS uid='))]!=expected_users:
        raise SystemExit("Missing graphics credential evidence")
    metadata = [line for line in lines if line.startswith("UGRALLOC ")]
    if len(metadata) != 7 or any("type=5 result=0" not in line or "modifier=00ffffffffffffff" not in line or "fd_match=1 offset=0" not in line or "actual_modifier=0000000000000000" not in line for line in metadata):
        raise SystemExit("Unexpected allocator metadata")
    print("PASS allocator fallback reports unknown modifier for 7 observed linear buffers")
    if sys.argv[3] in ("ac7b5c3ac29e12b8d01ffb4a2856d91a35ab9b7f1e8036834764e1022b0b445a", "b7c40d19b05357c452bde998afb593d069fe48352392030224b8c5b0b2ab3760", "33192062b590b1cfb604a7609c6966fde641f73bf1df99d3ebff5e5f1e7cf7e9", "ad29631f29d61af5a4f13387eaec8598194d02f430f0dcdadfe1afbe88337197"):
        expected_mapper = [
            (1536,48,"34324241",6144,294912),
            (128,128,"34324241",512,65536),
            (1233,48,"34324241",5120,245760),
            (1233,128,"34324241",5120,655360),
        ] + [(1536,2048,"34325241",6144,12582912)] * 3
        expected_lines = [f"MAPPER verified {w}x{h} fourcc={fmt} modifier=0000000000000000 planes=1 offset=0 stride={stride} size={size}" for w,h,fmt,stride,size in expected_mapper]
        if [line for line in lines if line.startswith("MAPPER verified ")] != expected_lines:
            raise SystemExit("Mapper metadata mismatch or missing records")
        print("PASS Mapper 5 metadata matches all seven allocator records")
        prefix = "PROVIDER verified " if sys.argv[4] == "success" else "PROVIDER no-service rejected "
        expected_provider = [f"{prefix}{w}x{h}" for w,h,fmt,stride,size in expected_mapper]
        if [line for line in lines if line.startswith("PROVIDER ")] != expected_provider:
            raise SystemExit("Provider results did not match test case")
        print("PASS simulated allocator case " + sys.argv[4])
    if sys.argv[1] in ('4','5'):
        if (lines.count('PASS ADBE RGBA imports 128x128 1233x48 1233x128 released')!=1 or
            lines.count('PASS SystemUI 1536x48 import and three simultaneous ADBE 1536x2048 framebuffers released')!=1 or
            [line for line in lines if line.startswith('ADBE native ')]!=['ADBE native AR24 registered 3/3']):
            raise SystemExit("Missing DRM results or AR24 registration failed")
        expected=[(1536,48,1536),(128,128,128),(1233,48,1280),(1233,128,1280)]+[(1536,2048,1536)]*3
        layout=[f'ADBE {w}x{h} pitch={s*4} pixels={s} plane={s*h*4}' for w,h,s in expected]
        if sys.argv[1]=='5':
            layout.extend(layout[-3:])
            runpy.run_path(sys.argv[2]+'/ipc-preview.py')['atomic_evidence'](lines)
            holds=[s for s in lines if s.startswith('PASS VKMS held')]
            if len(holds)!=int(os.path.exists('hold-request')):
                raise SystemExit("Wrong producer evidence count")
            if holds:
                match=re.fullmatch(r'PASS VKMS held (\d+) release (\d+)',holds[0])
                if not match: raise SystemExit("Bad hold record")
                with open('hold-times','w') as out:
                    print(*match.groups(),file=out)
            ids=re.findall(r'^PASS VKMS frame (\d+) id (\d+)$',report,re.M)
            if [n for n,_ in ids]!=['0','1','2']:
                raise SystemExit("Missing display events")
            ticks=re.findall(r'^V (\d+) (\d+) (\d+) (\d{6})$',report,re.M)
            if len(ticks)!=181 or [t[0] for t in ticks]!=[ids[i%3][1] for i in range(181)]:
                raise SystemExit("Missing or unordered page flips")
            with open('ticks','w') as out:
                for _,seq,sec,usec in ticks:
                    print(seq,int(sec)*1000000+int(usec),file=out)
            with open('ids','w') as out:
                print(*(fb for _,fb in ids),file=out)
        if [line for line in lines if line.startswith('ADBE ') and 'pitch=' in line]!=layout:
            raise SystemExit("Incorrect imported buffer layout")
PY
if [[ -n "$flip" ]]; then
    read -ra ids <ids
    python3 "$here/ipc-preview.py" verify "${ids[@]}"
fi
exit "$status"
