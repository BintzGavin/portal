#!/usr/bin/env python3
"""Installed source/image and managed lifecycle controls for direct arity diagnostics."""
import argparse,hashlib,json,os,pathlib,subprocess,tempfile
R=pathlib.Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('--baseline-kit',type=pathlib.Path,required=True);p.add_argument('--python',type=pathlib.Path,required=True);p.add_argument('--clang',type=pathlib.Path,required=True);p.add_argument('--out',type=pathlib.Path,required=True);a=p.parse_args();kit=R/'kit';oldkit=a.baseline_kit.resolve();py=a.python.resolve();out=a.out.resolve();assert not out.exists()
report={'version':'1.22.0-rc.60','scope':'Linux native checked direct ordinary module arity diagnostics','source_manifest_sha256':hashlib.sha256((kit/'compiler/bundle/SHA256SUMS').read_bytes()).hexdigest(),'cohorts':[]}
def save():out.write_text(json.dumps(report,indent=2)+'\n')
with tempfile.TemporaryDirectory(prefix='portal-rc60-release-') as tmp:
 w=pathlib.Path(tmp);env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'};s=w/'bin';s.mkdir();(s/'python3').symlink_to(py);env['PATH']=str(s)+os.pathsep+env['PATH']
 for k in ('CPATH','C_INCLUDE_PATH','CPLUS_INCLUDE_PATH','COMPILER_PATH','GCC_EXEC_PREFIX','LIBRARY_PATH','PORTAL_INCREMENTAL_HEADER','PORTAL_INCREMENTAL_PROTOTYPES'):env.pop(k,None)
 def run(*args,failed=False):
  q=subprocess.run(list(map(str,args)),cwd=w,env=env,capture_output=True,timeout=180);assert (q.returncode!=0)==failed and b'Traceback' not in q.stderr,(args,q.returncode,q.stderr[-1500:],q.stdout[-1000:]);return q
 def j(*args):return json.loads(run(*args).stdout)
 home=w/'managed';run(py,'-B',oldkit/'install.py',home,'--doctor');old=(home/'current').resolve();stock=old/'bin/portal';oldid=j(stock,'--version','--json')
 run(py,'-B',kit/'install.py',home,'--upgrade','--doctor');new=(home/'current').resolve();image=w/'image';run(py,'-B',kit/'install.py',image,'--precompile','--doctor')
 for profile,h in [('source',home),('image',image)]:
  portal=h/'current/bin/portal';identity=j(portal,'--version','--json');assert identity['compiler']==identity['kit']==report['version'] and identity['source_sha256']==report['source_manifest_sha256'] and identity['image_present']==(profile=='image')
  for cc in [pathlib.Path('/usr/bin/gcc'),a.clang.resolve()]:
   result=run(py,'-B',R/'qa/direct-call-arity.py',portal,'--baseline',stock,'--cc',cc)
   assert b'direct-call arity controls PASS 3' in result.stdout
   native=json.loads(result.stdout.decode().splitlines()[0]);assert len(native)==3
   report['cohorts'].append({'profile':profile,'driver':cc.name,'identity':identity,'native_controls':native});save();print(profile,cc.name,'passed',flush=True)
  run(py,'-B',kit/'install.py',h,'--verify');report['cohorts'][-1]['inventory_after_use']='pass';save()
 # The same actual invalid input shows prior and new diagnostics after selection.
 (w/'rate.portal').write_text('pub fn rate(x:i64,y:i64)->i64{return x+y;}')
 src=w/'main.portal';src.write_text('use "rate.portal" as price;fn main()->i64{return price::rate(1);}')
 def diagnostic(portal):return run(portal,'compiler','check',src,'--source-root',w,failed=True).stderr
 current=home/'current/bin/portal';assert b'price::rate: wrong argument count (expected 2, got 1)' in diagnostic(current)
 run(py,'-B',kit/'install.py',home,'--rollback',old.name);run(py,'-B',kit/'install.py',home,'--verify');assert j(current,'--version','--json')==oldid and b'__m_' in diagnostic(current)
 run(py,'-B',kit/'install.py',home,'--use',new.name);run(py,'-B',kit/'install.py',home,'--verify');assert j(current,'--version','--json')['compiler']==report['version'] and b'price::rate: wrong argument count (expected 2, got 1)' in diagnostic(current)
 report['managed_lifecycle']='upgrade/rollback/reselect, actual old/new diagnostics and source inventory passed';save();print('managed lifecycle passed',flush=True)
