"""Check or add a non-default J72t Android trial on the verified Omarchy boot volume."""
import sys
import subprocess
import shutil
from pathlib import Path
import os, runpy, hashlib, uuid
def digest(path):
    with open(path,"rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()
def require(ok, reason):
    if not ok: raise RuntimeError(reason)
require(digest('boot_reader.py')=='5845af8d5d3a6ac1c33e8d1ae50d52346593edf53e426a2e110d8b5e3d785e21','Wrong Orchard reader')
r=runpy.run_path("boot_reader.py")
def read_boot(name, *, details=False):
    size=int((Path("/sys/class/block") / name / "queue/logical_block_size").read_text())
    # A cached whole-disk read can miss a just-synced partition write.
    import mmap
    with mmap.mmap(-1,size) as buf, os.fdopen(os.open('/dev/'+name,os.O_RDONLY|os.O_DIRECT),'rb',buffering=0) as disk:
        def block(n):
            count=os.preadv(disk.fileno(),[buf],n*size)
            return buf[:count]
        parts,fat,entries=r['read_boot'](r['Disk'](block,size),'s8003-j72t.dtb')
        default=r['default_entry'](entries,r['loader_default'](fat))
        if details:
            roots = {str(p.guid) for p in parts if p.type_guid == r["ROOT_ARM64"]}
            return default, entries, roots, r["loader_default"](fat)
        return default,entries

boot = Path('/boot')
base_pins = {
    'linux': 'e04ab87d32fdd6acb734d4a824899c460cddaa9085973ca579de16034b7dd9f8',
    'initrd': '6f10b115d15d3fbc01e19a55b3b8792351baaa5280e5b4975c5f0cf97e453dca',
    's8003-j72t.dtb': 'e7a0a0c4d77849ea73e15e35b755aec563d57eaa8ba56d6138c898f351189358',
}

fast_pin = '40e0d80b9fcfad1133544820d26e2f2ac60abb7d6cc5d5d8285616934709fa47'

profiles = {
    'panel': (base_pins['initrd'], 'Android 16 J72t trial'),
    'fast': (fast_pin, 'Android 16 J72t fast trial'),
    'storage': ('eb48b5ab092f970af1ef35190a5846bb7030f4d0c540ccee11b2d0ca28690139', 'Android 16 J72t storage trace'),
    'handoff': ('75d69a92ebb4768644afeb0affbfbffce460604365a7a80b961cbfa773e08400', 'Android 16 J72t init handoff'),
    'usb-recovery': ('8e0edbdb59ce1fda049e01558c0549e33a426f204e760dd6b598d168030b1d63', 'Android 16 J72t USB recovery'),
    'pvr-recovery': ('7f0a3c10d660baef2f337bc3fdccaf28a7248cce2602a3f0564a4bcd2d47206a', 'Android 16 J72t PowerVR recovery'),
    'opaque-scanout': ('5c71dd13ab78cbabd23cce470db1a5b8bd84d7955dd5708b891cfb165eb842be', 'Android 16 J72t XRGB recovery'),
    'responsive': ('f50348460a2b1924e7ae92488184317fe00237f6b9dceb7edea632eb5e5a6d5f', 'Android 16 J72t touch trial'),
    'responsive-cleanup': ('66736250a3ec1d652c466bcc2dd692510c4401b6df2037f8f2362b60073f5ae5', 'Android 16 J72t cleanup trial'),
    'firmware': ('c1e357f616fe5394cb144b6b3c746014e8e2bd6a9a1c85ae109631c94a515d83', 'Android 16 J72t firmware trial'),
    'builtin': ('12beb16a3f08242c2ce64a05bb22f85dd145da4784ccb7f321245095dc250a8c', 'Android 16 J72t embedded firmware trial'),
    'service': ('82a606a8980867d680c2a100e3872adadf6142a0b790dfe4f8dc3c8e95fd95dd', 'Android 16 J72t USB service 420s'),
    'adbe': ('02173e7d92348100ad81f11d0e43a26e018467a6d89055623c945d2170bc6396', 'Android 16 J72t ADBE 420s'),
    'h4': ('02173e7d92348100ad81f11d0e43a26e018467a6d89055623c945d2170bc6396', 'Android 16 J72t H4 420s'),
}

def profile(kind):
    pins = dict(base_pins)
    pins['initrd'] = profiles[kind][0]
    if kind in ('service', 'adbe'):
        pins['linux'] = '35847d97b19a2fee814bc235866ef98973171db753a11687e7743c6b55b99de2'
    if kind == 'h4':
        pins['linux'] = '91d64777e76181e80999b0377a490e84079c05fb9ce73854479f2de3fe844971'
    if kind == 'builtin':
        pins['linux'] = '1a477ef0b5f78e28999cb141d066700c85c9ba33c550248be94bb3c57d873650'
    name = 'dev-j72t-android-' + pins['linux' if kind == 'h4' else 'initrd'][:8]
    return name, boot / name, boot / 'loader/entries' / (name + '.conf'), pins

def main(mode, kind='panel'):
    entry_id, directory, entry, pins = profile(kind)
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
    args_pin = ('0fe109598a910701318d3c4ea81177d7c17b7b6a0601b754996316e50e526ce0' if kind == 'h4' else
                'b2e3d30dcff51d5f0089cd9252e6ae78beba329ac84b8caac46b007e4c220473' if kind in ('service', 'adbe') else
                'fb1ea309e40dd4be0ca739b2a3aee14eca5c8d9fe4b01281f465a3ac0b9aab93')
    require(digest('required-args.txt') == args_pin, 'Unexpected arguments')
    pvr = kind == 'pvr-recovery'
    opaque = kind == 'opaque-scanout'
    manifest = ('a8335561e42e34a994bc1e81029b94d48b54c4bf1eaea92aa343a0afe3bbed44' if pvr else
                '6e6911fe43acefbe8c1f49b22e9878722d656c9d0aad2f7750347858bcbef1b5')
    if opaque:
        manifest = '766587640656a87d7226a1a92fba92f678afee3a3f7d48dbdbc6990f63a6c0c3'
    if kind in ('responsive', 'responsive-cleanup'):
        manifest = '1a26d7ae77486380221653e2ce65bf3f6e235dabf3d30789ee6d55659936c75f'
    if kind in ('firmware', 'builtin'):
        manifest = '507cddff5c91ade654b173de4b3632af29702cda3337eebee64ddb04fb3c5461'
    if kind == 'service':
        manifest = '9ec9eb4413f062410af91fd8d2a7b22163049314ab2e9ec348a008a363af9083'
    if kind in ('adbe', 'h4'):
        manifest = '08ecc771054839ca8ae32071b74fca7d4db4d54dab901b6355e6b4544526aae5'
    require(digest('images.sha256') == manifest, 'Manifest mismatch')
    stage = Path('/j72t-android-stage-5a8935f7-' + ('5584243c' if pvr else '98d32674'))
    if opaque:
        stage = Path('/j72t-android-stage-5a8935f7-b08b039a')
    if kind in ('responsive', 'responsive-cleanup'):
        stage = Path('/j72t-android-stage-3c384513')
    if kind in ('firmware', 'builtin'):
        stage = Path('/j72t-android-stage-205e0e30')
    if kind == 'service':
        stage = Path('/j72t-android-stage-d2c6a2bc')
    if kind in ('adbe', 'h4'):
        stage = Path('/j72t-android-stage-ef78dcf8')
    for row in Path('images.sha256').read_text().splitlines():
        pin,name=row.split()
        image=stage / name
        require(image.resolve()==image and image.stat().st_dev==Path('/').stat().st_dev and
                digest(image)==pin,'Wrong staged image')
    for name,pin in pins.items():
        require(digest(name)==pin,'Bad input '+name)
    original, entries = read_boot(disk_name)
    require(original and original.id.startswith('omarchy-a-') and not original.problems,'Wrong default')
    expected = {original.id}
    if mode=='--verify':
        expected.add(entry_id)
    siblings = []
    for other in profiles:
        if other == kind:
            continue
        name, folder, conf, hashes = profile(other)
        # The two XRGB trials are alternative successors of the same PowerVR entry.
        if kind in ('responsive', 'responsive-cleanup', 'firmware', 'builtin', 'service', 'adbe', 'h4') and other == 'opaque-scanout' and not conf.exists():
            require(not folder.exists(), 'Incomplete XRGB trial')
            continue
        if list(profiles).index(other) < list(profiles).index(kind) or (mode=='--verify' and conf.exists()):
            expected.add(name)
            siblings.append((other, name, folder, conf, hashes))
    require(len(entries)==len(expected) and {e.id for e in entries}==expected and
            not any(e.problems for e in entries), 'Check current boot entries')
    token = original.root
    require(token and token.lower()==subprocess.check_output(
        ['blkid','-s','PARTUUID','-o','value','/dev/'+disk_name+'p3'],text=True).strip().lower(),'Unexpected root')
    args = Path('required-args.txt').read_text().strip()
    def config_text(entry_id, variant):
        title = profiles[variant][1]
        verbose = 'console=tty0 fbcon=nodefer loglevel=7'
        options = args.replace('console=null', verbose).replace('j72t_return=420', 'j72t_return=300')
        if variant in ('service', 'adbe', 'h4'):
            options = options.replace('j72t_return=300', 'j72t_return=420')
        if variant == 'h4':
            options = options.replace(verbose, 'console=null')
        return (f"title {title}\nversion 7.3.0-rc1-j72t-android-dev16k\n"
            f"sort-key zz-j72t-trial\narchitecture aa64\nlinux /{entry_id}/linux\n"
            f"initrd /{entry_id}/initrd\ndevicetree /{entry_id}/s8003-j72t.dtb\n"
            f"options root=PARTUUID={token} ro rootflags=noload {options}\n")
    text = config_text(entry_id, kind)
    config=boot/'loader/loader.conf'
    pattern = config.read_text().strip()
    require(pattern.startswith('default omarchy-a-') and pattern.endswith('-*') and
            original.id.startswith(pattern[8:-1]),'Unexpected default pattern')
    protected = [config,boot/'loader/entries'/(original.id+'.conf')]
    protected.extend(boot/original.get(key).lstrip('/') for key in ['linux','initrd','devicetree'])
    require(digest(protected[-1])==pins['s8003-j72t.dtb'],'Different installed DTB')
    for other, other_id, other_dir, other_entry, other_pins in siblings:
        require(other_entry.read_text()==config_text(other_id, other),'Unexpected sibling entry')
        protected.append(other_entry)
        for name, pin in other_pins.items():
            require(digest(other_dir/name)==pin, 'Unexpected sibling payload')
            protected.append(other_dir/name)
    before = [digest(f) for f in protected]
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
        expected.add(entry_id)
        require(len(entries)==len(expected) and not any(e.problems for e in entries) and
                {e.id for e in entries}==expected,'Trial did not validate')
        require(after and after.id==original.id and before==[digest(f) for f in protected],
                'Existing installation changed')
        print('PASS Orchard reader accepted all entries. Original files and Omarchy default preserved.')
    except BaseException:
        for path in reversed(created):
            path.unlink()
        if made_dir:
            directory.rmdir()
        os.sync()
        raise

LAUNCH_PROFILES = {
    'launch104': ('7374c43ab7eaf48661f2344eedad72454d5648ac130c237776ebbd3f7da2ca58', 14934793),
    'tablet321': ('652778c45a525a538e5aa4a753ebeb4bf8ddf57e5189fc59daf82732c59b1ac7', 14934848),
    'prime-diagnostic': ('6af9c6a1003631d35ccb3e4e9ccf6dc564e20d3dc4b57c4125b349c58e3ea8ed', 14934831),
    'display-diagnostic': ('4c10ce1e97143931bb1de869e11ff8f0bd803155a86bf51fdb19995c2aa2efaa', 14934828),
    'layers-diagnostic': ('03f0fc6c8010538d4efcaa671b590f3df8109aef7d74ea53ea98123d5460223a', 14934847),
    'yuv-diagnostic': ('ace95cc644b2bfe8d3372366b9488ae6172eab3fdc575b6f38f0c33b274c2bcb', 14934848),
    'search-diagnostic': ('0eca65f4d6223be0ab2bf1be0678bd1279384d556275f71f881c69fa500d3bd4', 14934883),
    'startup-diagnostic': ('f31b584057482c7884b764172ca71ee9ef1be3020869242526af34171b2084f2', 14934891),
    'preopt-diagnostic': ('fdc56e1f3e78b10b2663687224aa9741e62c51ee46a27b890e49721d7b9eb585', 14934868),
    'panel-diagnostic': ('d1aac18a1a734bcbe834e4506e813cc3bce834540616e2d0d58cb439ba4bfa9e', 14934849),
    'revalidate-diagnostic': ('621fcaf5dd40ba1a1100b054600c264eeabaed48f8fdf21d93496a28a916389d', 14934849),
    'opaque-diagnostic': ('d46cc8aa10941ac2ce558f97cb0b19bcc9cd1906b4e81ddd8b61618cf6f37f78', 14934882),
    'scroll-tiles-diagnostic': ('1126b9b973ff66b77be07ae5847f44b0a70aa5d155d5b21e0a3bc8ce7366cf02', 14934863),
    'launch-rows-diagnostic': ('c59f64054e5f946b56edb8aee0c742cda10e9283ee10f1d87eea7602f5dbe467', 14934862),
    'bar-blend-diagnostic': ('98f2fdd6b1da24267655184edd2f9f0e9371eab54efe1787c2bd25a07a6a3f3e', 14934846),
    'restore-diagnostic': ('c220b5c66378494de79674cfb06be50a77ee465403fcfcd8d9a9f460b92bf2a7', 14934867),
    'flat-fade-diagnostic': ('3a976b76ccba2d49b5ab324afde657482b6e506f71a5de16a33bf164fe211d31', 14934845),
    'workspace-diagnostic': ('d1db87eb45e7733af7c121291965c2ce4e0407768dc09889f9d8044fb870527e', 14934831),
    'rows-diagnostic': ('51b5632fa370e35839d63ea7c0bce4103dd5a8d0e985dfbbeeed281ec1eb826e', 14934848),
    'fade-diagnostic': ('31b665d231859a2c0ca4c1223a47be38e50183457ca03a510fb6cd3e4cafc0ea', 14934862),
    'lift-diagnostic': ('187ac93da2ac7d957ce752eb956587869c9a8a428d0da8306206d9c70cf41f46', 14934861),
    'shade-diagnostic': ('72746d16b6421eadf6f18aa3ca4673edc3e2624c80e80bf86df25fd020e7f112', 14934847),
    'bands-diagnostic': ('a2eee7549a1662e3cf1a28852536fe5cf673b88682dfebb5b46cc8797f818737', 14934867),
}
LAUNCH_NAMES = ('linux', 'initrd', 's8003-j72t.dtb', 'images.sha256', 'required-args.txt', 'HOST-ONLY.txt')
TRIAL_TITLES = {
    'tablet321': 'tablet321',
    'prime-diagnostic': 'PRIME diagnostic',
    'display-diagnostic': 'display diagnostic',
    'layers-diagnostic': 'layers diagnostic',
    'yuv-diagnostic': 'YUV diagnostic',
    'search-diagnostic': 'search diagnostic',
    'startup-diagnostic': 'startup diagnostic',
    'preopt-diagnostic': 'preopt diagnostic',
    'panel-diagnostic': 'panel diagnostic',
    'revalidate-diagnostic': 'display revalidation',
    'bands-diagnostic': 'dual CPU display',
    'shade-diagnostic': 'lock screen display',
    'fade-diagnostic': 'short splash display',
    'opaque-diagnostic': 'opaque taskbar display',
    'restore-diagnostic': 'app restore display',
    'bar-blend-diagnostic': 'status and taskbar display',
    'scroll-tiles-diagnostic': 'scroll tile display',
    'launch-rows-diagnostic': 'launch row display',
    'flat-fade-diagnostic': 'repeated-row display',
    'workspace-diagnostic': 'workspace background',
    'rows-diagnostic': 'scanline Home display',
    'lift-diagnostic': 'raised taskbar display',
}


def launch_files(files, root, profile='launch104'):
    require(profile in LAUNCH_PROFILES, 'Unknown launch profile')
    if profile != 'launch104':
        require(set(files) == set(LAUNCH_NAMES), 'Unexpected trial files')
        listing = ''.join(f"{hashlib.sha256(files[name]).hexdigest()}  {name}\n" for name in LAUNCH_NAMES).encode('ascii')
        require(hashlib.sha256(listing).hexdigest() == LAUNCH_PROFILES[profile][0], 'Wrong trial payloads')
        root = str(uuid.UUID(root))
        require(root != str(uuid.UUID(int=0)), 'Root PARTUUID must not be nil')
        # The display diagnostic historically uses the vendor digest prefix.
        suffix = 'f11dd516' if profile == 'display-diagnostic' else hashlib.sha256(files['initrd']).hexdigest()[:8]
        tag = 'dev-j72t-android-' + suffix
        board = 's8003-j72t.dtb'
        title = f'Android 16 J72t {TRIAL_TITLES[profile]} trial'
        text = (f'title {title}\n'
                f'version 7.3.0-rc1-j72t-android-dev16k\n'
                f'sort-key zz-j72t-trial\narchitecture aa64\n'
                f'linux /{tag}/linux\ninitrd /{tag}/initrd\n'
                f'devicetree /{tag}/{board}\n'
                f'options root=PARTUUID={root} ro rootflags=noload '
                + files['required-args.txt'].decode('ascii').strip() + '\n')
        return tag, {f'/{tag}/{n}': files[n] for n in ('linux', 'initrd', board)}, text
    tag = "dev-j72t-android-65acc02e"
    board = "s8003-j72t.dtb"
    text = (f"title Android 16 J72t H4 dual 420s\nversion 7.3.0-rc1-j72t-android-dev16k\n"
            f"sort-key zz-j72t-trial\narchitecture aa64\nlinux /{tag}/linux\n"
            f"initrd /{tag}/initrd\ndevicetree /{tag}/{board}\n"
            f"options root=PARTUUID={root} ro rootflags=noload "
            + files["required-args.txt"].decode("ascii"))
    return tag, {f"/{tag}/{n}": files[n] for n in ("linux", "initrd", board)}, text


def publish_launch(volume, files, root, verify, profile='launch104'):
    """Write payloads first, then publish a complete entry without replacing any file."""
    tag, blobs, text = launch_files(files, root, profile)
    directory = volume / tag
    entry = volume / "loader/entries" / (tag + ".conf")
    pending = entry.with_suffix(".pending")
    require(not any(os.path.lexists(path) for path in (directory, entry, pending)),
            "Launch path occupied")
    created = []

    def put(path, data):
        with path.open("xb") as out:
            created.append(path)
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        require(path.read_bytes() == data, "Readback failed")

    directory.mkdir()
    try:
        for path, data in blobs.items():
            put(volume / path.lstrip("/"), data)
        put(pending, text.encode("ascii"))
        subprocess.run(["sync", "-f", volume], check=True)
        # Linux renameat2(RENAME_NOREPLACE) fails on a concurrent entry.
        import ctypes
        rename = ctypes.CDLL(None, use_errno=True).renameat2
        if rename(-100, os.fsencode(pending), -100, os.fsencode(entry), 1):
            raise OSError(ctypes.get_errno(), "Cannot publish launch entry")
        created[-1] = entry
        subprocess.run(["sync", "-f", volume], check=True)
        verify()
    except BaseException:
        for path in reversed(created):
            path.unlink()
        directory.rmdir()
        subprocess.run(["sync", "-f", volume], check=True)
        raise


def read_launch(stream, profile='launch104'):
    require(profile in LAUNCH_PROFILES, 'Unknown launch profile')
    sizes = {"linux": 11251509, "initrd": LAUNCH_PROFILES[profile][1], "s8003-j72t.dtb": 54509,
             "images.sha256": 154, "required-args.txt": 137, "HOST-ONLY.txt": 41}
    listing = stream.read(470)
    require(hashlib.sha256(listing).hexdigest() == LAUNCH_PROFILES[profile][0],
            "Wrong launch trial")
    files = {}
    for row in listing.decode("ascii").splitlines():
        pin, name = row.split()
        data = stream.read(sizes[name])
        require(hashlib.sha256(data).hexdigest() == pin, "Bad launch " + name)
        files[name] = data
    require(not stream.read(1) and files.keys() == sizes.keys(), "Unexpected launch stream")
    return files


def simulate_launch(stream, profile='launch104'):
    """Validate new payloads in memory. This path never calls the entry writer."""
    files = read_launch(stream, profile)
    # The installed single-core H4 trial and every existing sibling must still verify.
    main("--verify", "h4")
    disk = subprocess.check_output(["findmnt", "-nro", "SOURCE", "/"], text=True).strip()
    original, entries, roots, pattern = read_boot(Path(disk).name.removesuffix("p3"), details=True)
    require(original and original.id.startswith("omarchy-a-") and original.root in roots
            and not any(e.problems for e in entries), "Unexpected live boot inventory")
    tag, blobs, text = launch_files(files, original.root, profile)
    entry = boot / 'loader/entries' / (tag + '.conf')
    require(len(entries) < r["MAX_ENTRIES"] and all(e.id.lower() != tag for e in entries)
            and not os.path.lexists(boot / tag) and not os.path.lexists(entry)
            and not os.path.lexists(entry.with_suffix('.pending')),
            "Launch entry collision")
    if profile == 'launch104':
        stage = Path('/j72t-android-stage-65f9956e')
    else:
        # read_launch verified images.sha256 against the pinned trial listing.
        pins = {name: pin for pin, name in (line.split() for line in files['images.sha256'].decode('ascii').splitlines())}
        stage = Path('/j72t-android-stage-' + pins['system.img'][:8] + '-' + pins['vendor.img'][:8])
    needed = 1409286144 + 134217728
    if os.path.lexists(stage):
        require(stage.is_dir() and stage.resolve() == stage and stage.stat().st_uid == 0
                and stage.stat().st_mode & 0o777 == 0o700 and
                {p.name for p in stage.iterdir()} == {"system.img", "vendor.img"}, "Invalid existing stage")
        for row in files["images.sha256"].decode("ascii").splitlines():
            pin, name = row.split()
            image = stage / name
            info = image.lstat()
            require(image.resolve() == image and image.is_file() and info.st_uid == 0
                    and info.st_dev == Path("/").stat().st_dev and info.st_nlink == 1
                    and info.st_mode & 0o777 == 0o400 and digest(image) == pin, "Invalid launch " + name)
        needed = 0
        print("PASS independent staged launch images on the live root")
    else:
        print("NOTE launch images are not staged; installation and boot are not ready")
    require(shutil.disk_usage(boot).free > sum(map(len, files.values())) + (64 << 20)
            and shutil.disk_usage("/").free > needed + (256 << 20), "Storage headroom")
    board = "s8003-j72t.dtb"

    class Pending:
        def file(self, path):
            if path not in blobs:
                raise r["BootDiskError"]("Missing launch payload")
            return [], len(blobs[path])

    def parse(content, allowed, device):
        entry = r["parse_entry"](tag, content)
        r["validate"](entry, Pending(), allowed, device)
        return entry

    future = parse(text, roots, board)
    require(not future.problems and future.root == original.root, "Reader rejected trial")
    require(parse(text, set(), board).problems and parse(text, roots, "s8000-j72s.dtb").problems
            and parse(text.replace("/initrd", "/missing"), roots, board).problems,
            "Invalid simulated trial accepted")
    ordered = r["sort_entries"]([*entries, future])
    require(r["default_entry"](ordered, pattern).id == original.id, "Default would change")
    print(f"PASS {len(entries)} live entries plus one in-memory launch candidate, unchanged default")
    print("PASS board, root, missing payload controls and storage space. No install or boot.")

if __name__=='__main__':
    profiles_for_simulation = {'--simulate-launch': 'launch104',
                               **{'--simulate-' + profile: profile for profile in TRIAL_TITLES}}
    if len(sys.argv) == 2 and sys.argv[1] in profiles_for_simulation:
        simulate_launch(sys.stdin.buffer, profiles_for_simulation[sys.argv[1]])
        sys.exit(0)
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    for mode in ('--check', '--add', '--verify'):
        group.add_argument(mode, action='store_const', const=mode, dest='mode')
    variants = parser.add_mutually_exclusive_group()
    for kind in list(profiles)[1:]:
        variants.add_argument('--'+kind, action='store_const', const=kind, dest='variant')
    args = parser.parse_args()
    main(args.mode or '--check', args.variant or 'panel')
