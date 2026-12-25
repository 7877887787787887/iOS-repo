# Inspect only matching compiled idmap tables in our disposable QEMU test.
import mmap,struct,os,tempfile,socket,time
from pathlib import Path
expected={b'previews':(b'framework-res.apk',0x01110140), b'display':(b'SystemUI.apk',0x7f0b002d), b'idle':(b'SettingsProvider.apk',0x7f06001a)}
seen=set()
def check(block):
 with block.open('rb') as handle,mmap.mmap(handle.fileno(),0,access=mmap.ACCESS_READ) as v:
  i=0
  while True:
   k=v.find(b'IDMP\x0b\x00\x00\x00',i)
   if k<0:break
   i=k+8
   off=k+24
   fields=[]
   try:
    for _ in range(4):
     n=struct.unpack_from('<I',v,off)[0]
     if n>4096:break
     off+=4
     fields.append(v[off:off+n])
     off+=(n+3)&~3
    if len(fields)!=4:continue
    target,overlay,_,debug=fields
    for name,(base,rid) in expected.items():
     if not target.endswith(b'/'+base) or not overlay.endswith(b'/J72tVm'+name+b'.apk'): continue
     cnt=struct.unpack_from('<I',v,off)[0]
     if cnt>128:continue
     off+=4+8*cnt
     size,inline,_,_,rev,_=struct.unpack_from('<6I',v,off)
     fields=struct.unpack_from('<4I',v,off+24)
     good=bool(size==1 and inline==0 and fields[:2]==(rid,0x7f010000) and (rev==0 or (rev==1 and fields[2:]==(0x7f010000,rid))))
     result=(name.decode(),hex(rid),good,len(debug),size,inline,rev,hex(fields[0]),hex(fields[1]))
     if result not in seen:print('found map',*result,flush=True)
     seen.add(result)
   except struct.error:pass
def response(s):
 data=b''
 while not data.endswith(b'(qemu) '):
  buf=s.recv(16384)
  if not buf:raise IOError()
  data+=buf
 return data
from guest import private_monitor, connect
with private_monitor(), connect() as s, tempfile.TemporaryDirectory(dir='/dev/shm') as d:
 response(s)
 p=Path(d)/'tmp'
 for addr in range(0x40000000,0x1c0000000,0x4000000):
  s.sendall(f'pmemsave {addr:#x} 0x4000000 "{p}"\n'.encode())
  response(s)
  check(p)
  p.unlink()
  if len({v[0] for v in seen if v[2]})==3:break
print('matching tables',len({v[0] for v in seen if v[2]}))
