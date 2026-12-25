#!/bin/bash
python3 - <<'PY'
import os,glob,fcntl,struct,json
for path in sorted(glob.glob('/dev/video*')):
    fd=os.open(path,os.O_RDONLY|os.O_NONBLOCK)
    try:
        buf=bytearray(104)
        fcntl.ioctl(fd,0x80685600,buf,True)
        driver,card,bus,version,caps,devicecaps=struct.unpack_from('16s32s32sIII',buf)
        effective=devicecaps if caps & 0x80000000 else caps
        print(json.dumps({'node':path,'driver':driver.rstrip(b'\0').decode(),'card':card.rstrip(b'\0').decode(),'capabilities':hex(effective),'video_capture':bool(effective & 1),'video_capture_multiplanar':bool(effective & 0x1000),'memory_to_memory':bool(effective & (0x4000|0x8000))}))
    except OSError as ex:
        print(json.dumps({'node':path,'error':str(ex)}))
    finally: os.close(fd)
PY
printf '\nCAMERA SENSOR BINDINGS\n'
find /sys/bus/i2c/drivers -maxdepth 1 -type d -name '*ov*' -o -name '*imx*'
printf '\nKERNEL CAMERA LOG\n'
dmesg | grep -Ei 'camera|sensor|apple-msr|apple-vxd|isp' | tail -20
