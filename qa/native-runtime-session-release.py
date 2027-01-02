#!/usr/bin/env python3
"""Focused installed local session checks; no native header binaries distributed."""
import argparse,hashlib,json,os,pathlib,subprocess,tempfile,time
R=pathlib.Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('--baseline-kit',type=pathlib.Path,required=True);p.add_argument('--python',type=pathlib.Path,required=True);p.add_argument('--out',type=pathlib.Path,required=True);a=p.parse_args();kit=R/'kit';oldkit=a.baseline_kit.resolve();py=a.python.resolve();out=a.out.resolve();assert not out.exists()
report={'version':'1.22.0-rc.59','scope':'Trusted local Linux GCC check session','source_manifest_sha256':hashlib.sha256((kit/'compiler/bundle/SHA256SUMS').read_bytes()).hexdigest(),'cohorts':[]}
def save():out.write_text(json.dumps(report,indent=2)+'\n')
with tempfile.TemporaryDirectory(prefix='portal-rc59-release-') as tmp:
 w=pathlib.Path(tmp);env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'};s=w/'bin';s.mkdir();(s/'python3').symlink_to(py);env['PATH']=str(s)+os.pathsep+env['PATH']
 for k in ('CPATH','C_INCLUDE_PATH','CPLUS_INCLUDE_PATH','COMPILER_PATH','GCC_EXEC_PREFIX','LIBRARY_PATH','PORTAL_INCREMENTAL_HEADER','PORTAL_INCREMENTAL_PROTOTYPES'):env.pop(k,None)
 def run(*args,failed=False):
  q=subprocess.run(list(map(str,args)),cwd=w,env=env,capture_output=True,timeout=180);assert (q.returncode!=0)==failed and b'Traceback' not in q.stderr,(args,q.returncode,q.stderr[-1500:],q.stdout[-1000:]);return q
 def j(*args):return json.loads(run(*args).stdout)
 home=w/'managed';run(py,'-B',oldkit/'install.py',home,'--doctor');old=(home/'current').resolve();stock=old/'bin/portal';oldid=j(stock,'--version','--json')
 run(py,'-B',kit/'install.py',home,'--upgrade','--doctor');new=(home/'current').resolve();image=w/'image';run(py,'-B',kit/'install.py',image,'--precompile','--doctor')
 for profile,h in [('source',home),('image',image)]:
  portal=h/'current/bin/portal';identity=j(portal,'--version','--json');assert identity['compiler']==identity['kit']==report['version'] and identity['source_sha256']==report['source_manifest_sha256'] and identity['image_present']==(profile=='image')
  result=run(py,'-B',R/'qa/native-runtime-session.py',portal,'--baseline',stock)
  assert b'native runtime session controls PASS 21' in result.stdout
  run(py,'-B',kit/'install.py',h,'--verify');report['cohorts'].append({'profile':profile,'identity':identity,'native_output':result.stdout.decode(),'inventory_after_use':'pass'});save();print(profile,'runtime session passed',flush=True)
 run(py,'-B',kit/'install.py',home,'--rollback',old.name);run(py,'-B',kit/'install.py',home,'--verify');assert j(home/'current/bin/portal','--version','--json')==oldid
 run(py,'-B',kit/'install.py',home,'--use',new.name);run(py,'-B',kit/'install.py',home,'--verify');assert j(home/'current/bin/portal','--version','--json')['compiler']==report['version']
 report['managed_lifecycle']='upgrade/rollback/reselect and source inventory passed';save();print('managed lifecycle passed',flush=True)
