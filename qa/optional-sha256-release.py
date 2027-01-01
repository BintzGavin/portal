"""Qualify optional SHA-256 on installed source/image; not the full matrix."""
import argparse,hashlib,json,os,pathlib,subprocess,tempfile,time
R=pathlib.Path(__file__).resolve().parents[1]
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--kit',type=pathlib.Path,required=True);p.add_argument('--python',type=pathlib.Path,required=True);p.add_argument('--cc',type=pathlib.Path,action='append',required=True);p.add_argument('--out',type=pathlib.Path,required=True);a=p.parse_args()
 kit=a.kit.resolve(strict=True);py=a.python.resolve(strict=True);drivers=[c.resolve(strict=True) for c in a.cc];assert len(set(drivers))==len(drivers) and not a.out.exists()
 manifest=hashlib.sha256((kit/'compiler/bundle/SHA256SUMS').read_bytes()).hexdigest();assert manifest==hashlib.sha256((R/'kit/compiler/bundle/SHA256SUMS').read_bytes()).hexdigest()
 version=json.loads((kit/'DEPENDENCIES.json').read_text())['kit'];assert version=='1.22.0-rc.34'
 report={'schema':1,'source_manifest_sha256':manifest,'scope':'Focused optional curated OpenSSL SHA-256 source release; RC33 retains the earlier full integrated matrix; no new full matrix or host claim','cohorts':[]}
 with tempfile.TemporaryDirectory(prefix='portal-optional-digest-') as td:
  w=pathlib.Path(td);shims=w/'bin';shims.mkdir();(shims/'python3').symlink_to(py)
  env=dict(os.environ,PATH=str(shims)+os.pathsep+os.environ['PATH'],PYTHONDONTWRITEBYTECODE='1')
  def run(*args):
   z=subprocess.run(list(map(str,args)),cwd=w,env=env,capture_output=True,timeout=600)
   assert z.returncode==0,(args,z.returncode,z.stdout.decode(errors='replace'),z.stderr.decode(errors='replace'));return z.stdout
  python=run(py,'-c','import platform;print(platform.python_version())').decode().strip()
  for profile in ('source','image'):
   home=w/profile;run(py,'-B',kit/'install.py',home,'--doctor',*(['--precompile'] if profile=='image'else[]));run(py,'-B',kit/'install.py',home,'--verify')
   portal=home/'current/bin/portal';identity=json.loads(run(portal,'--version','--json'));assert identity['compiler']==identity['kit']==version and identity['source_sha256']==manifest and identity['image_present']==(profile=='image')
   for cc in drivers:
    start=time.monotonic();support=json.loads(run(portal,'support','--cc',cc));assert support['ok'] and support['version']==identity and all(support[k]=='pass'for k in ('doctor','inventory','matrix'))
    doctor=json.loads(run(portal,'doctor','--cc',cc));assert doctor['python']==python and doctor['ordinary_native']==doctor['typed_callable_native']=='passed'
    result=run(py,'-B',R/'qa/optional-sha256-native.py',portal,'--cc',cc).decode();print(profile,support['driver'],result,flush=True);assert result.count('20 native digest/limit cases')==2 and 'graph/incremental/policy/worker guards and unrelated link absence passed' in result
    run(py,'-B',kit/'install.py',home,'--verify')
    report['cohorts'].append({'python':python,'frontend':profile,'identity':identity,'checks':{'native_doctor':'pass','native_optional_sha256':'pass','installed_inventory_after_use':'pass'},'support':support,'seconds':round(time.monotonic()-start,3)})
 with a.out.open('x') as f: f.write(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':main()
