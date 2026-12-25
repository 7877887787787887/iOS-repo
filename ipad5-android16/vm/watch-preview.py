"""Bounded diagnostics for the private, networkless ARM64 bring-up guest."""
import os,subprocess,sys,re,time,datetime
from pathlib import Path
from guest import valid
assert valid()
pattern=re.compile(r'SystemServerTiming: (?:OnBootPhase_[0-9]+(?: took|$)|Start[A-Za-z0-9]+|Make[A-Za-z0-9]+|UpdatePackagesIfNeeded|ActivityManagerReady)|Finished scanning system apps|WATCHDOG KILLING|FATAL EXCEPTION IN SYSTEM PROCESS|Exit zygote because|Fatal signal|Failure starting|Boot is finished|android.intent.action.BOOT_COMPLETED|StartAppWidgetService|AppWidgetServiceImpl:|SystemUserUnlock took|Displayed com.android.launcher3|Start proc [0-9]+:com.android.(?:systemui|launcher3)')
fail=re.compile(r'WATCHDOG KILLING|FATAL EXCEPTION IN SYSTEM PROCESS|Exit zygote because')
for n in range(1,23):
 if not valid():break
 target=Path('logcat.preview'+str(n))
 if target.exists():break
 try:
  with target.open('xb') as fout:
   result=subprocess.run([sys.executable,str(Path(__file__).with_name('readlogs.py'))],stdout=fout,stderr=subprocess.PIPE,timeout=100)
  if result.returncode:raise RuntimeError('monitor busy')
  logs=sorted(set(target.read_text(errors='replace').splitlines()))
  latest=next((x for x in reversed(logs) if pattern.search(x)),None)
  errors=[x for x in logs if fail.search(x) or 'FATAL EXCEPTION: main Process: com.android.launcher3' in x]
  if not valid():break
  print(time.strftime('%H:%M:%S'),target.name,'max sequence',logs[-1][:8] if logs else '?', (errors[-1] if errors else latest or 'no milestone')[:166],flush=True)
  if any('Displayed com.android.launcher3' in x for x in logs):break
 except (subprocess.TimeoutExpired,RuntimeError) as e:
  print('Transient read issue',type(e).__name__,flush=True)
 time.sleep(77)
print('Observation ended',time.strftime('%H:%M:%S'),flush=True)
