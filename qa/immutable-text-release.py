"""Focused RC35 installed allocation/lifetime regression; no new full matrix."""
import argparse,hashlib,json,os,pathlib,shutil,subprocess,tempfile,time
R=pathlib.Path(__file__).resolve().parents[1]
FIX=R/'qa/immutable-text-fixtures'
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--kit',type=pathlib.Path,required=True);p.add_argument('--python',type=pathlib.Path,required=True);p.add_argument('--cc',type=pathlib.Path,action='append',required=True);p.add_argument('--out',type=pathlib.Path,required=True);a=p.parse_args()
 kit=a.kit.resolve(strict=True);py=a.python.resolve(strict=True);drivers=[c.resolve(strict=True) for c in a.cc];assert len(set(drivers))==len(drivers) and not a.out.exists()
 manifest=hashlib.sha256((kit/'compiler/bundle/SHA256SUMS').read_bytes()).hexdigest();assert manifest==hashlib.sha256((R/'kit/compiler/bundle/SHA256SUMS').read_bytes()).hexdigest()
 version=json.loads((kit/'DEPENDENCIES.json').read_text())['kit'];assert version=='1.22.0-rc.35'
 report={'schema':1,'source_manifest_sha256':manifest,'scope':'Focused installed RC35 immutable text allocation/lifetime and application controls, not a full release matrix; prior RC34 and RC33 receipts preserve their own scopes','cohorts':[]}
 with tempfile.TemporaryDirectory(prefix='portal-immutable-release-') as td:
  w=pathlib.Path(td);shims=w/'bin';shims.mkdir();(shims/'python3').symlink_to(py)
  env=dict(os.environ,PATH=str(shims)+os.pathsep+os.environ['PATH'],PYTHONDONTWRITEBYTECODE='1')
  def run(*args):
   z=subprocess.run(list(map(str,args)),cwd=w,env=env,capture_output=True,timeout=600)
   assert z.returncode==0,(args,z.returncode,z.stdout[-1000:].decode(errors='replace'),z.stderr[-2000:].decode(errors='replace'));return z.stdout
  python=run(py,'-c','import platform;print(platform.python_version())').decode().strip()
  fixture=w/'fixtures';shutil.copytree(FIX,fixture);run(py,fixture/'generate.py')
  for line in (fixture/'frozen.sha256').read_text().splitlines():
   digest,name=line.split('  ',1);assert hashlib.sha256((fixture/name).read_bytes()).hexdigest()==digest,name
  for profile in ('source','image'):
   home=w/profile;run(py,'-B',kit/'install.py',home,'--doctor',*(['--precompile'] if profile=='image'else[]));run(py,'-B',kit/'install.py',home,'--verify')
   portal=home/'current/bin/portal';identity=json.loads(run(portal,'--version','--json'));assert identity['compiler']==identity['kit']==version and identity['source_sha256']==manifest and identity['image_present']==(profile=='image')
   for cc in drivers:
    start=time.monotonic();support=json.loads(run(portal,'support','--cc',cc));assert support['ok'] and support['version']==identity and all(support[k]=='pass'for k in ('doctor','inventory','matrix'))
    doctor=json.loads(run(portal,'doctor','--cc',cc));assert doctor['python']==python and doctor['ordinary_native']==doctor['typed_callable_native']=='passed'
    checks={'native_doctor':'pass'}
    print(profile,support['driver'],flush=True)
    for name in ('immutable-text-native','concat-fusion-native','file-slab-native','width-format','integer-reader-lifetime-native','byte-codecs-native'):
     result=run(py,'-B',R/'qa'/f'{name}.py',portal,'--cc',cc).decode()
     print(name,result.strip(),flush=True);checks[name]='pass'
    for app in ('shipment-labels','log-export'):
     src=fixture/f'{app}.portal'
     for mode in ('ordinary','typed','graph'):
      exe=w/f'{app}-{mode}';args=[] if mode=='ordinary' else ['--callables'] if mode=='typed' else ['--edition','graph-v1']
      run(portal,'compiler',*args,'build',src,'--cc',cc,'-o',exe)
      for seed in ('base','held'):
       assert run(exe,fixture/f'{app}.{seed}.in')==(fixture/f'{app}.{seed}.expected').read_bytes(),(app,mode,seed)
     checks['native_'+app]='pass'
    run(py,'-B',kit/'install.py',home,'--verify');checks['installed_inventory_after_use']='pass'
    report['cohorts'].append({'python':python,'frontend':profile,'identity':identity,'checks':checks,'support':support,'seconds':round(time.monotonic()-start,3)})
    print('cohort complete',len(checks),flush=True)
 with a.out.open('x') as f:f.write(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':main()
