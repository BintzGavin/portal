"""RC100 extracted kit, managed source GCC and image Clang, native held apps and rollback."""
from pathlib import Path
import argparse,hashlib,json,os,subprocess,sys,tempfile
p=argparse.ArgumentParser()
for k in ('prior-kit','kit','fixtures','out'):p.add_argument('--'+k,type=Path,required=True)
p.add_argument('--clang',required=True);p.add_argument('--pin-cpu',type=int,default=8);a=p.parse_args()
old=a.prior_kit.resolve();new=a.kit.resolve();f=a.fixtures.resolve();out=a.out.resolve()
os.sched_setaffinity(0,{a.pin_cpu});os.environ['PYTHONDONTWRITEBYTECODE']='1'
def sha(b):return hashlib.sha256(b).hexdigest()
assert sha((f/'frozen.json').read_bytes())=='a1b8895669172922003fa62c3d9bb5760ca4b9c71d2a7d07d74e47aa2b39f42b'
m=json.loads((f/'frozen.json').read_text())
for row in m['files']:
 b=(f/row['path']).read_bytes();assert len(b)==row['bytes'] and sha(b)==row['sha256'],row
def run(cmd):
 z=subprocess.run(list(map(str,cmd)),capture_output=True,timeout=120);assert z.returncode==0,(cmd,z.stdout,z.stderr);return z.stdout
def install(k,h,*flags):return run([sys.executable,'-B',k/'install.py',h,*flags])
def slot(h):return(h/'current').resolve().name
def check(h,version,image):
 P=h/'current/bin/portal';assert run([P,'--version']).strip()==version.encode()
 assert (h/'current/FRONTEND.bin').is_file()==image
 install(new,h,'--verify')
def doctor(data):
 reports=[json.loads(x)for x in data.decode().splitlines()if x.startswith('{')]
 assert len(reports)==1 and reports[0]['ordinary_native']==reports[0]['typed_callable_native']=='passed'
 r=reports[0];return {k:r[k]for k in ('target','ordinary_native','typed_callable_native')}
rows=[]
with tempfile.TemporaryDirectory(prefix='portal-wire-release-')as td:
 d=Path(td)
 for profile,flag,cc,opt in [('source','--source-only','gcc',[]),('image','--precompile',a.clang,['--cc',a.clang])]:
  home=d/profile; is_image=profile=='image'
  before=doctor(install(old,home,flag,'--doctor',*opt));prior=slot(home);check(home,'1.22.0-rc.99',is_image)
  after=doctor(install(new,home,'--upgrade',flag,'--doctor',*opt));current=slot(home);assert current!=prior;check(home,'1.22.0-rc.100',is_image)
  P=home/'current/bin/portal';passed=[]
  for workload in ('samples','ids'):
   src=f/(workload+'-bulk.portal')
   for name,mode in [('ordinary',[]),('typed',['--callables']),('graph',['--edition','graph-v1'])]:
    exe=d/(profile+'-'+workload+'-'+name)
    run([P,'compiler',*mode,'build',src,'--source-root',src.parent,'--cc',cc,'--opt','O2','-o',exe])
    for case in m['contracts']:
     if case['workload']!=workload:continue
     z=subprocess.run([exe,f/case['input']],capture_output=True,timeout=120)
     expected=(f/case['expected']).read_bytes()if case['expected']else b''
     assert (z.returncode,z.stdout,z.stderr)==(case['exit'],expected,b'')
     passed.append(dict(workload=workload,mode=name,case=case['case'],exit=z.returncode,stdout_sha256=sha(z.stdout)))
  for mode in ([],['--callables'],['--edition','graph-v1']):
   src=f/'controls.portal';exe=d/(profile+'-controls');run([P,'compiler',*mode,'build',src,'--source-root',src.parent,'--cc',cc,'--opt','O2','-o',exe]);assert run([exe])==b'OK'
  install(new,home,'--rollback',prior);assert slot(home)==prior;check(home,'1.22.0-rc.99',is_image)
  install(new,home,'--use',current);assert slot(home)==current;check(home,'1.22.0-rc.100',is_image)
  rows.append(dict(profile=profile,driver=Path(cc).name,old_slot=prior,new_slot=current,old_doctor=before,new_doctor=after,held_cases=passed,all_widths_modes=3,upgrade=True,rollback=True,reselection=True))
out.write_text(json.dumps(rows,indent=2)+'\n');print('Installed source GCC/image Clang held applications and RC99 upgrade/rollback/reselection PASS.')

