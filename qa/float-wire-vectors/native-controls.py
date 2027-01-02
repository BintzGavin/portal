#!/usr/bin/env python3
"""Compile the exact emitted float wire C and run finite/guard controls."""
from pathlib import Path
import argparse,hashlib,json,os,subprocess,tempfile
p=argparse.ArgumentParser();p.add_argument('--portal',type=Path,required=True);p.add_argument('--clang',required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
root=Path(__file__).resolve().parent;P=a.portal.resolve();lib=P.parents[1]/'lib';sha=lambda b:hashlib.sha256(b).hexdigest()
m=json.loads((root/'frozen.json').read_text())
for row in m['files']:
 if row['path'] in ('controls.portal','guards.c'):
  b=(root/row['path']).read_bytes();assert len(b)==row['bytes'] and sha(b)==row['sha256']
os.environ['PYTHONDONTWRITEBYTECODE']='1'
def run(cmd):
 z=subprocess.run(list(map(str,cmd)),capture_output=True,timeout=120);assert z.returncode==0,(cmd,z.stdout,z.stderr);return z
rows=[]
with tempfile.TemporaryDirectory(prefix='portal-float-controls-') as td:
 d=Path(td)
 emitted=run([P,'compiler','emit-c',root/'controls.portal','--source-root',root]).stdout
 src=d/'controls.c';src.write_bytes(emitted)
 anchor=b'int main(int argc,char **argv)';assert emitted.count(anchor)==1
 guard=d/'guards.c';guard.write_bytes(emitted.replace(anchor,b'int portal_fixture_main(int argc,char **argv)',1)+b'\n'+(root/'guards.c').read_bytes())
 for cc in ['gcc',a.clang]:
  name=Path(cc).name
  for mode,flags in [('native',[]),('portable',['-DLT_PORTABLE_READS=1'])]:
   for case,path in [('finite-controls',src),('atomic-guards',guard)]:
    exe=d/f'{case}-{name}-{mode}'
    run([cc,'-std=c11','-O2','-DLT_TRACK=1','-I',lib,*flags,path,'-o',exe])
    z=run([exe])
    if case=='finite-controls':assert z.stdout==b'OK' and b'tracked blocks=0 readers=0' in z.stderr
    else:assert z.stdout==b'OK writer/read nonfinite atomic, guard page, allocation delta 0\n' and not z.stderr
    rows.append(dict(cc=name,mode=mode,case=case,stdout_sha256=sha(z.stdout),passed=True,zero_allocations_on_invalid_float=case=='atomic-guards'))
a.out.write_text(json.dumps(rows,indent=2)+'\n');print('PASS',len(rows),'native/portable GCC/Clang controls')
