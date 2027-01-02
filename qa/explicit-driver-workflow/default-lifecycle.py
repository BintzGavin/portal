"""Targeted default GCC managed source/image selection lifecycle (RC98 -> RC99)."""
from pathlib import Path
import argparse,hashlib,json,subprocess,sys,tempfile
p=argparse.ArgumentParser();p.add_argument('--prior-kit',type=Path,required=True);p.add_argument('--kit',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
old=a.prior_kit.resolve();new=a.kit.resolve();out=a.out.resolve()
def run(args):
 z=subprocess.run(list(map(str,args)),capture_output=True,timeout=120)
 assert z.returncode==0,(args,z.stdout,z.stderr)
 return z.stdout
def install(k,h,*flags):return run([sys.executable,'-B',k/'install.py',h,*flags])
def slot(h):return(h/'current').resolve().name
def check(h,version,profile):
 P=h/'current/bin/portal'
 assert run([P,'--version']).strip()==version.encode()
 assert ((h/'current/FRONTEND.bin').is_file())==(profile=='image')
 install(new,h,'--verify')
def doctor_report(data):
 lines=[json.loads(x)for x in data.decode().splitlines()if x.startswith('{')]
 assert len(lines)==1,lines
 r=lines[0]
 assert r['ordinary_native']==r['typed_callable_native']=='passed'
 assert 'gcc' in r and r['target']=='x86_64-linux-gnu',r
 return {k:r[k]for k in ('python','target','ordinary_native','typed_callable_native')}
rows=[]
with tempfile.TemporaryDirectory(prefix='portal-default-driver-lifecycle-')as td:
 for profile,flag in [('source','--source-only'),('image','--precompile')]:
  h=Path(td)/profile
  # Existing default GCC doctor; no explicit --cc at any stage.
  before=doctor_report(install(old,h,flag,'--doctor'))
  old_slot=slot(h);check(h,'1.22.0-rc.98',profile)
  after=doctor_report(install(new,h,'--upgrade',flag,'--doctor'))
  new_slot=slot(h);assert old_slot!=new_slot;check(h,'1.22.0-rc.99',profile)
  install(new,h,'--rollback',old_slot);assert slot(h)==old_slot;check(h,'1.22.0-rc.98',profile)
  install(new,h,'--use',new_slot);assert slot(h)==new_slot;check(h,'1.22.0-rc.99',profile)
  rows.append(dict(profile=profile,previous_slot=old_slot,new_slot=new_slot,previous_default_gcc_doctor=before,new_default_gcc_doctor=after,verified_upgrade=True,verified_rollback=True,verified_reselection=True))
out.write_text(json.dumps(rows,indent=2)+'\n')
print('Default GCC source/image RC98 to RC99 upgrade, rollback, reselection PASS.')

