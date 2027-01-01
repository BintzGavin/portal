"""Focused installed reusable positional buffer reads and duplicate entry-parse removal."""
import argparse,hashlib,json,os,pathlib,subprocess,tempfile,time
R=pathlib.Path(__file__).resolve().parents[1]
def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--kit',type=pathlib.Path,required=True);p.add_argument('--python',type=pathlib.Path,required=True)
 p.add_argument('--cc',type=pathlib.Path,action='append',required=True)
 p.add_argument('--profile',choices=('source','image'),action='append')
 p.add_argument('--out',type=pathlib.Path,required=True);p.add_argument('--baseline',type=pathlib.Path,required=True);a=p.parse_args()
 kit=a.kit.resolve(strict=True);py=a.python.resolve(strict=True);drivers=[c.resolve(strict=True) for c in a.cc]
 assert len(set(drivers))==len(drivers) and not a.out.exists()
 profiles=a.profile or ['source','image'];assert len(set(profiles))==len(profiles)
 manifest=hashlib.sha256((kit/'compiler/bundle/SHA256SUMS').read_bytes()).hexdigest()
 assert manifest==hashlib.sha256((R/'kit/compiler/bundle/SHA256SUMS').read_bytes()).hexdigest()
 version=json.loads((kit/'DEPENDENCIES.json').read_text())['kit'];assert version=='1.22.0-rc.39'
 report={'schema':1,'source_manifest_sha256':manifest,'scope':'Focused installed RC39 positional buffer read and entry parse reuse with target, native and legacy controls; historical full matrix remains distinct','cohorts':[]}
 with tempfile.TemporaryDirectory(prefix='portal-buffer-patch-release-') as td:
  w=pathlib.Path(td);shims=w/'bin';shims.mkdir();(shims/'python3').symlink_to(py)
  env=dict(os.environ,PATH=str(shims)+os.pathsep+os.environ['PATH'],PYTHONDONTWRITEBYTECODE='1')
  def run(*args):
   z=subprocess.run(list(map(str,args)),cwd=w,env=env,capture_output=True,timeout=600)
   assert z.returncode==0,(args,z.returncode,z.stdout[-1000:].decode(errors='replace'),z.stderr[-2000:].decode(errors='replace'));return z.stdout
  python=run(py,'-c','import platform;print(platform.python_version())').decode().strip()
  for profile in profiles:
   home=w/profile;run(py,'-B',kit/'install.py',home,'--doctor',*(['--precompile'] if profile=='image'else[]));run(py,'-B',kit/'install.py',home,'--verify')
   portal=home/'current/bin/portal';identity=json.loads(run(portal,'--version','--json'));assert identity['compiler']==identity['kit']==version and identity['source_sha256']==manifest and identity['image_present']==(profile=='image')
   for cc in drivers:
    start=time.monotonic();support=json.loads(run(portal,'support','--cc',cc));assert support['ok'] and support['version']==identity and all(support[k]=='pass'for k in ('doctor','inventory','matrix'))
    doctor=json.loads(run(portal,'doctor','--cc',cc));assert doctor['python']==python and doctor['ordinary_native']==doctor['typed_callable_native']=='passed'
    checks={'native_doctor':'pass'}
    print(profile,support['driver'],flush=True)
    result=run(py,'-B',R/'qa/buffer-read-at-native.py',portal,'--cc',cc,'--baseline',a.baseline).decode();print(result.strip(),flush=True);checks['buffer_read_native']='pass'
    tiny=w/'tiny';tiny.write_bytes(b'ABCDEFGH')
    fault=w/'fault';run(cc,'-std=c11','-O2','-I'+str(portal.parent.parent/'lib'),R/'qa/buffer-read-at-fault.c','-o',fault)
    print(run(fault,tiny).decode().strip(),flush=True);checks['buffer_read_fault']='pass'
    result=run(py,'-B',R/'qa/parse-once-native.py','--baseline',a.baseline,'--candidate',portal,'--cc',cc).decode();print(result.strip(),flush=True);checks['parse_once_native']='pass'
    result=run(py,'-B',R/'qa/buffer-read-at-target.py',portal.parent.parent).decode();print(result.strip(),flush=True);checks['target_source_controls']='pass'
    # Fixed builtin/effect inventory: these scripts query actual installed frontend.
    for name in ('builtin-discovery','batch-discovery'):
     result=run(py,'-B',R/'qa'/f'{name}.py',portal.parent.parent if name=='builtin-discovery' else portal).decode()
     print(name,result.strip(),flush=True);checks[name]='pass'
    run(py,'-B',kit/'install.py',home,'--verify');checks['installed_inventory_after_use']='pass'
    report['cohorts'].append({'python':python,'frontend':profile,'identity':identity,'checks':checks,'support':support,'seconds':round(time.monotonic()-start,3)})
    print('cohort complete',len(checks),flush=True)
    # A crash between cohorts leaves the completed exact receipt, not an inferred pass.
    a.out.write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':main()
