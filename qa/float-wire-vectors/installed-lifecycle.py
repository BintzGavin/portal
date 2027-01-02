#!/usr/bin/env python3
"""Verify an extracted finite-wire source kit, managed source/image and old/new parity."""
from pathlib import Path
import argparse,hashlib,json,os,subprocess,sys,tempfile
p=argparse.ArgumentParser()
for k in ('prior-kit','kit','fixtures','out'):p.add_argument('--'+k,type=Path,required=True)
p.add_argument('--clang',required=True);p.add_argument('--pin-cpu',type=int,default=8)
p.add_argument('--independent-fixtures',type=Path);p.add_argument('--independent-pin');p.add_argument('--independent-out',type=Path)
a=p.parse_args();old=a.prior_kit.resolve();new=a.kit.resolve();f=a.fixtures.resolve();out=a.out.resolve()
if a.pin_cpu in os.sched_getaffinity(0):os.sched_setaffinity(0,{a.pin_cpu})
os.environ['PYTHONDONTWRITEBYTECODE']='1'
sha=lambda b:hashlib.sha256(b).hexdigest()
def manifest(root,pin):
 assert sha((root/'frozen.json').read_bytes())==pin
 m=json.loads((root/'frozen.json').read_text())
 for row in m['files']:
  b=(root/row['path']).read_bytes();assert len(b)==row['bytes'] and sha(b)==row['sha256'],row
 return m
m=manifest(f,'d729a132994e381bc006aec9a8c4f5129c8e538db8ec825b4a50ff0ca29c7789')
if a.independent_fixtures:
 assert a.independent_pin and a.independent_out
 independent=a.independent_fixtures.resolve();im=manifest(independent,a.independent_pin)
else:independent=None
def run(cmd,success=True):
 z=subprocess.run(list(map(str,cmd)),capture_output=True,timeout=120)
 if success:assert z.returncode==0,(cmd,z.stdout,z.stderr)
 return z
def install(k,h,*flags):return run([sys.executable,'-B',k/'install.py',h,*flags]).stdout
def slot(h):return (h/'current').resolve().name
def check(h,version,image):
 P=h/'current/bin/portal';assert run([P,'--version']).stdout.strip()==version.encode()
 assert (h/'current/FRONTEND.bin').is_file()==image
 install(new,h,'--verify')
def doctor(data):
 reports=[json.loads(x)for x in data.decode().splitlines()if x.startswith('{')]
 assert len(reports)==1 and reports[0]['ordinary_native']==reports[0]['typed_callable_native']=='passed'
 return {k:reports[0][k]for k in ('target','ordinary_native','typed_callable_native')}
modes=[('ordinary',[]),('typed',['--callables']),('graph',['--edition','graph-v1'])]
def cases(P,cc,root,m,d,tag,suffix=''):
 rows=[]
 for workload in sorted({case['workload'] for case in m['contracts']}):
  src=root/(workload+suffix+'.portal')
  for mode,flags in modes:
   exe=d/f'{tag}-{workload}-{mode}'
   run([P,'compiler',*flags,'build',src,'--source-root',root,'--cc',cc,'--opt','O2','-o',exe])
   for case in m['contracts']:
    if case['workload']!=workload:continue
    z=run([exe,root/case['input']],False)
    assert z.returncode==case['exit'] and not z.stderr and len(z.stdout)==case['stdout_bytes'] and sha(z.stdout)==case['stdout_sha256'],case
    rows.append(dict(mode=mode,workload=workload,case=case['case'],exit=z.returncode,stdout_sha256=sha(z.stdout)))
 return rows
rows=[];private=[]
with tempfile.TemporaryDirectory(prefix='portal-float-release-') as td:
 d=Path(td);parity=d/'stock-parity.portal'
 parity.write_text('fn main()->i64{let b:buffer=buffer_new();let f:result<i64>=buffer_write_f64(b,-0.0,true);let i:result<vec<u16>>=read_vector<u16>(buffer_value(b),0,4,true);return value(buffer_write_vector<u16>(b,value(i),false))-8;}\n')
 for profile,flag,cc,opt in [('source','--source-only','gcc',[]),('image','--precompile',a.clang,['--cc',a.clang])]:
  h=d/profile;image=profile=='image'
  old_doc=doctor(install(old,h,flag,'--doctor',*opt));prior=slot(h);check(h,'1.22.0-rc.100',image)
  P=h/'current/bin/portal'
  old_c={name:sha(run([P,'compiler',*flags,'emit-c',parity,'--source-root',d]).stdout) for name,flags in modes}
  new_doc=doctor(install(new,h,'--upgrade',flag,'--doctor',*opt));current=slot(h);assert current!=prior;check(h,'1.22.0-rc.101',image)
  P=h/'current/bin/portal';parity_hash={}
  for name,flags in modes:
   actual=sha(run([P,'compiler',*flags,'emit-c',parity,'--source-root',d]).stdout);assert actual==old_c[name];parity_hash[name]=actual
  passed=cases(P,cc,f,m,d,profile)
  for name,flags in modes:
   exe=d/f'{profile}-controls-{name}';src=f/'controls.portal'
   run([P,'compiler',*flags,'build',src,'--source-root',f,'--cc',cc,'--opt','O2','-o',exe]);assert run([exe]).stdout==b'OK'
  # Exact inherited scalar+integer emitter and effect boundaries.
  negatives={
   'worker-read':'fn f(x:i64)->i64{let r:result<vec<f32>>=read_vector<f32>("abcd",0,1,false);return 1;}fn main()->i64{let v:vec<i64>=vec_new<i64>();push(v,1);let w:vec<i64>=parallel_map(v,f,1);return 0;}',
   'worker-write':'fn f(x:i64)->i64{let v:vec<f64>=vec_new<f64>();let b:buffer=buffer_new();let r:result<i64>=buffer_write_vector<f64>(b,v,false);return 1;}fn main()->i64{let v:vec<i64>=vec_new<i64>();push(v,1);let w:vec<i64>=parallel_map(v,f,1);return 0;}',
   'bool':'fn main()->i64{let r:result<vec<bool>>=read_vector<bool>("a",0,1,false);return 0;}',
   'wrong-vector':'fn main()->i64{let b:buffer=buffer_new();let v:vec<f64>=vec_new<f64>();let r:result<i64>=buffer_write_vector<f32>(b,v,false);return 0;}'
  }
  for key,src in negatives.items():(d/(key+'.portal')).write_text(src)
  refusal=[]
  for name,flags in modes:
   for key in negatives:
    z=run([P,'compiler',*flags,'check',d/(key+'.portal'),'--cc',cc],False);assert z.returncode!=0
    if key.startswith('worker'):assert b'forbidden effect' in z.stderr
    refusal.append(dict(mode=name,case=key,refused=True))
  incremental=[]
  for name,flags in [modes[0],modes[2]]:
   work=d/f'{profile}-{name}-inc';work.mkdir();src=work/'wire.portal';main=work/'main.portal';exe=work/'app';cache=work/'objects'
   code='pub fn recode(data:str)->str{let r:result<vec<f32>>=read_vector<f32>(data,0,2,false);let b:buffer=buffer_new();if !is_ok(r){return "";}if !is_ok(buffer_write_vector<f32>(b,value(r),true)){return "";}return buffer_take(b);}\n'
   main.write_text('use "wire.portal" as wire;fn main()->i64{print(wire::recode("abcdefgh"));return 0;}\n')
   seen=[]
   for change,want in [(False,b'dcbahgfe'),(False,b'dcbahgfe'),(True,b'abcdefgh'),(False,b'dcbahgfe')]:
    src.write_text(code.replace('0,2,false','0,2,true') if change else code)
    run([P,'compiler',*flags,'build',main,'--source-root',work,'--cc',cc,'--opt','O2','-o',exe,'--incremental-dir',cache])
    z=run([exe]);assert z.stdout==want and not z.stderr;seen.append(sha(exe.read_bytes()))
   assert seen[0]==seen[1]==seen[3] and seen[2]!=seen[0]
   incremental.append(dict(mode=name,binary_sha256=seen))
  if independent:private.append(dict(profile=profile,driver=Path(cc).name,held_cases=cases(P,cc,independent,im,d,profile+'-independent','-bulk')))
  install(new,h,'--rollback',prior);assert slot(h)==prior;check(h,'1.22.0-rc.100',image)
  install(new,h,'--use',current);assert slot(h)==current;check(h,'1.22.0-rc.101',image)
  rows.append(dict(profile=profile,driver=Path(cc).name,old_slot=prior,new_slot=current,old_doctor=old_doc,new_doctor=new_doc,held_cases=passed,float_controls_modes=3,old_scalar_integer_emitted_C_sha256=parity_hash,refusals=refusal,incremental=incremental,upgrade=True,rollback=True,reselection=True))
  print('PASS installed',profile,Path(cc).name,len(passed),'synthetic contracts',flush=True)
out.write_text(json.dumps(rows,indent=2)+'\n')
if independent:a.independent_out.write_text(json.dumps(private,indent=2)+'\n')
print('Installed source/GCC and image/Clang RC100 upgrade, rollback and reselection PASS.')
