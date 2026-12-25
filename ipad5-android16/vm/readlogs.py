"""Extract Android log records only from the isolated guest. Keep results private."""
import os, subprocess, tempfile
from guest import private_monitor, connect
lock = private_monitor()
s = connect()
data = b""
while not data.endswith(b"(qemu) "):
    block = s.recv(4096)
    if not block:
        raise RuntimeError("Monitor closed")
    data += block
with tempfile.TemporaryDirectory(dir='/dev/shm') as d:
 path=d+'/trace'
 for addr in range(0x40000000,0x1c0000000,0x4000000):
  s.sendall(f'pmemsave {addr:#x} 0x4000000 "{path}"\n'.encode())
  data=b''
  while not data.endswith(b'(qemu) '):
   b=s.recv(16384)
   if not b:raise RuntimeError()
   data+=b
  if not os.path.isfile(path) or os.stat(path).st_size != 0x4000000:raise RuntimeError('Incomplete diagnostic block')
  subprocess.run(['./decode',path],check=True)
  os.unlink(path)
