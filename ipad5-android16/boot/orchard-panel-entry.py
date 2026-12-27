"""Check or add a non-default J72t Android trial on the verified Omarchy boot volume."""
import sys
import subprocess
import shutil
from pathlib import Path
import os, runpy, hashlib
def digest(path):
    with open(path,"rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()
def require(ok, reason):
    if not ok: raise RuntimeError(reason)
require(digest('boot_reader.py')=='5845af8d5d3a6ac1c33e8d1ae50d52346593edf53e426a2e110d8b5e3d785e21','Wrong Orchard reader')
r=runpy.run_path("boot_reader.py")
def read_boot(name):
    size=int((Path("/sys/class/block") / name / "queue/logical_block_size").read_text())
    # A cached whole-disk read can miss a just-synced partition write.
    import mmap
    with mmap.mmap(-1,size) as buf, os.fdopen(os.open('/dev/'+name,os.O_RDONLY|os.O_DIRECT),'rb',buffering=0) as disk:
        def block(n):
            count=os.preadv(disk.fileno(),[buf],n*size)
            return buf[:count]
        parts,fat,entries=r['read_boot'](r['Disk'](block,size),'s8003-j72t.dtb')
        default=r['default_entry'](entries,r['loader_default'](fat))
        return default,entries

entry_id = 'dev-j72t-android-6f10b115'
boot = Path('/boot')
directory = boot / entry_id
entry = boot / 'loader/entries' / (entry_id + '.conf')
pins = {
    'linux': 'e04ab87d32fdd6acb734d4a824899c460cddaa9085973ca579de16034b7dd9f8',
    'initrd': '6f10b115d15d3fbc01e19a55b3b8792351baaa5280e5b4975c5f0cf97e453dca',
    's8003-j72t.dtb': 'e7a0a0c4d77849ea73e15e35b755aec563d57eaa8ba56d6138c898f351189358',
}

def main(mode):
    require(mode in ('--check','--add','--verify'), 'Choose --check, --add or --verify')
    require(Path('/proc/device-tree/compatible').read_bytes().split(b'\0')[:2] ==
            [b'apple,j72t', b'apple,s8003'], 'Wrong device')
    namespaces = [p.name for p in Path('/sys/class/block').glob('nvme0n[1-7]')
                  if (p/'nsid').read_text().strip()=='1']
    require(len(namespaces)==1,'Ambiguous NVMe identity')
    disk_name = namespaces[0]
    for mount, part in [('/', '3'), ('/boot', '2')]:
        require(subprocess.check_output(['findmnt','-nro','SOURCE',mount],text=True).strip()
                == '/dev/'+disk_name+'p'+part, 'Unexpected mount')
    require(Path('/sys/kernel/kexec/loaded').read_text().strip()=='0','Kernel already armed')
    require(digest('required-args.txt')=='fb1ea309e40dd4be0ca739b2a3aee14eca5c8d9fe4b01281f465a3ac0b9aab93','Unexpected arguments')
    require(digest('images.sha256')=='6e6911fe43acefbe8c1f49b22e9878722d656c9d0aad2f7750347858bcbef1b5','Manifest mismatch')
    for row in Path('images.sha256').read_text().splitlines():
        pin,name=row.split()
        image=Path('/j72t-android-stage-5a8935f7-98d32674') / name
        require(image.resolve()==image and image.stat().st_dev==Path('/').stat().st_dev and
                digest(image)==pin,'Wrong staged image')
    for name,pin in pins.items():
        require(digest(name)==pin,'Bad input '+name)
    original, entries = read_boot(disk_name)
    require(original and original.id.startswith('omarchy-a-') and not original.problems,'Wrong default')
    require(len(entries)==(2 if mode=='--verify' else 1),'Check current boot entries')
    token = original.root
    require(token and token.lower()==subprocess.check_output(
        ['blkid','-s','PARTUUID','-o','value','/dev/'+disk_name+'p3'],text=True).strip().lower(),'Unexpected root')
    args = Path('required-args.txt').read_text().strip()
    text = (f"title Android 16 J72t trial\nversion 7.3.0-rc1-j72t-android-dev16k\n"
            f"sort-key zz-j72t-trial\narchitecture aa64\nlinux /{entry_id}/linux\n"
            f"initrd /{entry_id}/initrd\ndevicetree /{entry_id}/s8003-j72t.dtb\n"
            f"options root=PARTUUID={token} ro rootflags=noload {args}\n")
    config=boot/'loader/loader.conf'
    pattern = config.read_text().strip()
    require(pattern.startswith('default omarchy-a-') and pattern.endswith('-*') and
            original.id.startswith(pattern[8:-1]),'Unexpected default pattern')
    protected = [config,boot/'loader/entries'/(original.id+'.conf')]
    protected.extend(boot/original.get(key).lstrip('/') for key in ['linux','initrd','devicetree'])
    before = [digest(f) for f in protected]
    require(before[-1]==pins['s8003-j72t.dtb'],'Different installed DTB')
    if mode!='--verify':
        require(not directory.exists() and not entry.exists(),'Entry collision')
        require(shutil.disk_usage(boot).free>64*1024**2,'Insufficient free space')
    print('PASS live board, original Orchard entry, private root binding and verified payloads')
    if mode=='--check':
        return
    created=[]
    made_dir=False
    try:
        if mode=='--add':
            directory.mkdir()
            made_dir=True
            for name in pins:
                path=directory/name
                with open(name,'rb') as src, path.open('xb') as out:
                    created.append(path)
                    shutil.copyfileobj(src,out)
                    out.flush()
                    os.fsync(out.fileno())
            os.sync()
        for name,pin in pins.items():
            require(digest(directory/name)==pin,'Boot readback mismatch')
        if mode=='--add':
            with entry.open('x') as f:
                created.append(entry)
                f.write(text)
                f.flush()
                os.fsync(f.fileno())
            os.sync()
        require(entry.read_text()==text,'Different trial entry')
        after, entries=read_boot(disk_name)
        require(len(entries)==2 and not any(e.problems for e in entries) and
                any(e.id==entry_id for e in entries),'Trial did not validate: '+str([(e.id==entry_id, e.problems) for e in entries]))
        require(after and after.id==original.id and before==[digest(f) for f in protected],
                'Existing installation changed')
        print('PASS Orchard reader accepted both entries. Original files and Omarchy default preserved.')
    except BaseException:
        for path in reversed(created):
            path.unlink()
        if made_dir:
            directory.rmdir()
        os.sync()
        raise

if __name__=='__main__':
    main(sys.argv[1] if len(sys.argv)==2 else '--check')
