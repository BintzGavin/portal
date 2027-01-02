#!/usr/bin/env python3
"""Reproduce the two synthetic offline adoption workloads in a new directory."""
import argparse, hashlib, json, os, pathlib, shutil, subprocess, sys
P=pathlib.Path
here=P(__file__).resolve().parent
a=argparse.ArgumentParser(description=__doc__)
for name in ('portal','blood','gcc','clang','strip','blood-home','out'):
    a.add_argument('--'+name,required=True,type=P)
args=a.parse_args()
tools={name:getattr(args,name.replace('-','_')).resolve(strict=True)
       for name in ('portal','blood','gcc','clang','strip','blood-home')}
for name,path in tools.items():
    if name=='blood-home':
        assert path.is_dir(),name
    else:
        assert path.is_file() and os.access(path,os.X_OK),name
out=args.out.absolute()
out.mkdir(parents=True,exist_ok=False)
src=["contract.md","freeze.py","cases.json","precommit.json","portal/catalog.portal","portal/worker.portal","blood-catalog/package.blood","blood-catalog/src/main.blood","blood-worker/package.blood","blood-worker/src/main.blood","verify.py","supplemental.py","wait.c","measure.py"]
for name in src:
    dest=out/name
    dest.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(here/name,dest)
# Do not inherit compiler/prototype/cache customization. Existing absolute
# tool paths and installed Blood home are caller-selected, no package install.
env={'PATH':os.defpath,'HOME':os.environ.get('HOME',str(out)),
     'LANG':'C.UTF-8','LC_ALL':'C.UTF-8','PYTHONDONTWRITEBYTECODE':'1'}
env.update({'ADOPTION_'+name.replace('-','_').upper():str(path)
            for name,path in tools.items()})
def run(cmd):
    subprocess.run(cmd,cwd=out,env=env,check=True)
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
original=(out/'precommit.json').read_bytes()
cases=(out/'cases.json').read_bytes()
run([sys.executable,'-B','freeze.py'])
assert (out/'precommit.json').read_bytes()==original,'fixture oracle changed'
assert (out/'cases.json').read_bytes()==cases,'case inventory changed'
(out/'bin').mkdir()
run([tools['gcc'],'-O2','-o',out/'wait',out/'wait.c'])
versions={}
for name in ('portal','blood','gcc','clang','strip'):
    flag=['version'] if name=='portal' else ['--version']
    q=subprocess.run([tools[name],*flag],cwd=out,env=env,capture_output=True,text=True,timeout=15)
    versions[name]={'exit':q.returncode,'stdout':q.stdout,'stderr':q.stderr}
(out/'tool-versions.json').write_text(json.dumps(versions,indent=2)+'\n')
run([sys.executable,'-B','measure.py'])
for lang in ('portal','blood'):
    for task in ('catalog','worker'):
        shutil.copyfile(out/'fresh-builds'/f'{lang}-{task}-0-stripped',out/'bin'/f'{lang}-{task}')
        (out/'bin'/f'{lang}-{task}').chmod(0o700)
run([sys.executable,'-B','verify.py'])
run([sys.executable,'-B','supplemental.py'])
for row in json.loads((out/'supplemental-receipt.json').read_text()):
    assert row['status']==0 and row['frames']==row['expected']==14 and not row['mismatches'] and not row['stderr'],row
print('PASS: frozen fixtures, native and live controls, supplemental controls, timed native runs')
