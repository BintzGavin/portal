#!/usr/bin/env python3
"""Independent numeric input and native allocation controls on an installed Portal."""
import argparse,hashlib,json,os,pathlib,subprocess,tempfile,runpy
p=argparse.ArgumentParser()
p.add_argument('--portal',required=True,type=pathlib.Path)
p.add_argument('--cc',default='gcc')
a=p.parse_args()
portal=a.portal.resolve(); lib=portal.parent.parent/'lib'; f=pathlib.Path(__file__).resolve().parent/'decimal-scratch'
g=runpy.run_path(str(f/'generate.py'))
frozen=json.loads((f/'frozen-fixtures.json').read_text())
def run(args):
 q=subprocess.run(list(map(str,args)),capture_output=True,timeout=120)
 assert q.returncode==0,(q.returncode,q.stderr[-1000:],q.stdout[-1000:]);return q
with tempfile.TemporaryDirectory(prefix='portal-decimal-scratch-') as td:
 w=pathlib.Path(td); exe=w/'direct'
 run([a.cc,'-std=c11','-O2','-I'+str(lib),f/'decimal-native.c','-lm','-o',exe])
 q=run([exe,'candidate']);assert b'decimal controls=' in q.stdout and b'tracked blocks=0 readers=0' in q.stderr
 print(q.stdout.decode().strip(),q.stderr.decode().strip())
 for n in [0,37,5003,200003]:
  d=w/str(n);d.mkdir()
  for k,v in g['fixtures'](n).items():
   z=frozen[str(n)][k];assert len(v)==z['size'] and hashlib.sha256(v).hexdigest()==z['sha256'];(d/k).write_bytes(v)
 for mode in ((),('--callables',),('--edition','graph-v1')):
  for app,inp in [('telemetry','telemetry.jsonl'),('reconciliation','reconciliation.txt')]:
   exe=w/'app';run([portal,'compiler',*mode,'build',f/(app+'.portal'),'--cc',a.cc,'-o',exe])
   for n in (0,37,5003,200003):
    d=w/str(n);q=run([exe,d/inp]);assert q.stdout==(d/(app+'.expected')).read_bytes() and not q.stderr
 print('All 24 application outputs match independent frozen oracles.')
