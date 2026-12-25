from pathlib import Path
import time, os, re, socket, struct, zlib, tempfile
from guest import valid as same, private_monitor, pid
folder = Path("preview-boot/frames")
folder.mkdir(mode=0o700, parents=True, exist_ok=True)
def reply(s):
    data=b''
    while not data.endswith(b'(qemu) '):
        part=s.recv(4096)
        if not part:raise IOError("monitor closed")
        data+=part
    return data
def chunk(t,b):return struct.pack('>I',len(b))+t+b+struct.pack('>I',zlib.crc32(t+b))
def snap(n, active, wake):
    with private_monitor(), tempfile.TemporaryDirectory(dir='/dev/shm') as work:
        target=Path(work)/'frame.ppm'
        with socket.socket(socket.AF_UNIX) as sock:
            sock.settimeout(4)
            sock.connect('android.sock')
            assert struct.unpack('3i',sock.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))[0]==pid
            reply(sock)
            if wake:
                sock.sendall(b'system_powerdown\n')
                reply(sock)
            elif active:
                # A single, non-typing Shift tap keeps this disposable guest awake.
                sock.sendall(b'sendkey shift 50\n')
                reply(sock)
            sock.sendall(f'screendump "{target}"\n'.encode())
            reply(sock)
        hdr,size,colors,pix=target.read_bytes().split(b'\n',3)
    if not active and size!=b'1536 2048':
        raise ValueError('Waiting for the Android framebuffer')
    assert (hdr,size,colors,len(pix))==(b'P6',b'1536 2048',b'255',1536*2048*3)
    step=4
    thumb=bytearray()
    for y in range(0,2048,step):
        base=y*1536*3
        scan=pix[base:base+1536*3]
        row=bytearray(1536*3//step)
        for ch in range(3):row[ch::3]=scan[ch::3*step]
        thumb+=b'\0'+row
    png=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',384,512,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(thumb,3))+chunk(b'IEND',b'')
    (folder/f'{n:03d}.png').write_bytes(png)
    print(time.strftime('%H:%M:%S'),n,len(png),pix.count(0),active,wake,flush=True)
    return pix.count(0)>9430000
assert same()
armed=False
black=0
woke=False
for n in range(475):
    if not same():break
    if not armed:
        armed=any(re.search(rb'OnBootPhase_(500|520|550|600)|AppWidgetServiceImpl|FallbackHome|TaskbarManager|StartAppWidgetService|Start proc \d+:com.android.systemui',f.read_bytes()) for f in Path('.').glob('logcat.preview*'))
    try:
        wake=(armed and black>=2 and not woke and any(b'Going to sleep due to timeout' in f.read_bytes() or b'Sleeping power group' in f.read_bytes() for f in Path('.').glob('logcat.preview*')))
        black=black+1 if snap(n,armed,wake) else 0
        if wake:woke=True
    except (OSError,ValueError) as e:print(time.strftime('%H:%M:%S'),type(e).__name__,flush=True)
    time.sleep(5 if armed else 25)
