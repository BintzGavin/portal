#!/usr/bin/env python3
"""Focused installed source/image sequential buffer controls and rollback."""
import argparse,hashlib,json,os,pathlib,subprocess,tempfile,time
R=pathlib.Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('--kit',type=pathlib.Path,default=R/'kit');p.add_argument('--baseline-kit',type=pathlib.Path,required=True);p.add_argument('--python',type=pathlib.Path,required=True);p.add_argument('--cc',type=pathlib.Path,action='append',required=True);p.add_argument('--out',type=pathlib.Path,required=True);a=p.parse_args()
kit=a.kit.resolve();baseline=a.baseline_kit.resolve();py=a.python.resolve();drivers=[c.resolve() for c in a.cc];out=a.out.resolve();assert not out.exists()
sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest();version='1.22.0-rc.57';manifest=sha(kit/'compiler/bundle/SHA256SUMS');report={'version':version,'scope':'Native Linux installed sequential reader buffer API','source_manifest_sha256':manifest,'cohorts':[]}
def save():out.write_text(json.dumps(report,indent=2)+'\n')
with tempfile.TemporaryDirectory(prefix='portal-rc57-release-') as td:
 w=pathlib.Path(td);env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1');env.pop('PORTAL_INCREMENTAL_PROTOTYPES',None);env.pop('PORTAL_INCREMENTAL_HEADER',None);s=w/'bin';s.mkdir();(s/'python3').symlink_to(py);env['PATH']=str(s)+os.pathsep+env['PATH']
 def run(*args,failed=False):
  q=subprocess.run(list(map(str,args)),cwd=w,env=env,capture_output=True,timeout=180)
  assert (q.returncode!=0)==failed and b'Traceback' not in q.stderr,(args,q.returncode,q.stderr[-1500:],q.stdout[-1000:]);return q
 def j(*args):return json.loads(run(*args).stdout)
 home=w/'managed';run(py,'-B',baseline/'install.py',home,'--doctor');old=(home/'current').resolve();stock=old/'bin/portal';oldid=j(stock,'--version','--json');run(py,'-B',kit/'install.py',home,'--upgrade','--doctor');run(py,'-B',kit/'install.py',home,'--verify');new=(home/'current').resolve()
 image=w/'image';run(py,'-B',kit/'install.py',image,'--precompile','--doctor');run(py,'-B',kit/'install.py',image,'--verify')
 for profile,h in [('source',home),('image',image)]:
  portal=h/'current/bin/portal';identity=j(portal,'--version','--json');assert identity['compiler']==identity['kit']==version and identity['source_sha256']==manifest and identity['image_present']==(profile=='image')
  for cc in drivers:
   t=time.monotonic();support=j(portal,'support','--cc',cc);assert support['ok'] and all(support[k]=='pass' for k in ['doctor','inventory','matrix']);doctor=j(portal,'doctor','--cc',cc);assert doctor['ordinary_native']==doctor['typed_callable_native']=='passed'
   result=run(py,'-B',R/'qa/buffer-read-chunk-native.py',portal,'--baseline',stock,'--cc',cc)
   assert b'public focused sequential buffer native QA PASS' in result.stdout and b'partial host read error PASS' in result.stdout
   run(py,'-B',kit/'install.py',h,'--verify')
   report['cohorts'].append({'profile':profile,'identity':identity,'support':support,'driver':cc.name,'native_output':result.stdout.decode(),'inventory_after_use':'pass','seconds':round(time.monotonic()-t,3)});save();print(profile,support['driver']['family'],'passed',flush=True)
 # Retain prior working native artifact across managed rollback refusal.
 src=w/'app.portal';src.write_text('fn main()->i64{let r:reader=value(try_open(arg(1)));let b:buffer=buffer_new();buffer_append(b,"head:");let n:result<i64>=buffer_read_chunk(b,r,32);if !is_ok(n){return 1;}print(buffer_value(b));return 0;}')
 data=w/'input';data.write_bytes(b'file\x00bytes');exe=w/'app';cc=drivers[0]
 def compile(p,failed=False):return run(p,'compiler','build',src,'--cc',cc,'-o',exe,failed=failed)
 compile(home/'current/bin/portal');before=sha(exe);assert run(exe,data).stdout==b'head:file\x00bytes'
 run(py,'-B',kit/'install.py',home,'--rollback',old.name);run(py,'-B',kit/'install.py',home,'--verify');assert j(home/'current/bin/portal','--version','--json')==oldid;compile(home/'current/bin/portal',True);assert sha(exe)==before and run(exe,data).stdout==b'head:file\x00bytes'
 run(py,'-B',kit/'install.py',home,'--use',new.name);run(py,'-B',kit/'install.py',home,'--verify');compile(home/'current/bin/portal');assert sha(exe)==before
 report['managed_lifecycle']='upgrade/rollback/reselect passed; exact native artifact preserved';save();print('managed lifecycle passed',flush=True)
