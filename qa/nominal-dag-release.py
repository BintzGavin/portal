#!/usr/bin/env python3
"""Compare installed Portal frontends on compositional record programs."""
import argparse, pathlib, subprocess, tempfile
from nominal_dag_generator import program, oracle
p=argparse.ArgumentParser()
p.add_argument('--baseline',required=True,type=pathlib.Path)
p.add_argument('--candidate',required=True,type=pathlib.Path)
p.add_argument('--cc',action='append',required=True)
a=p.parse_args()
def run(args,code=0):
 q=subprocess.run(list(map(str,args)),capture_output=True,timeout=180)
 assert q.returncode==code,(args,q.returncode,q.stderr[-1500:])
 return q
builds=outputs=pairs=0
with tempfile.TemporaryDirectory(prefix='portal-nominal-dag-') as tmp:
 root=pathlib.Path(tmp)
 for mode in ([],['--callables'],['--edition','graph-v1']):
  for kind in 'AB':
   for depth in (1,4,8,12):
    src=root/f'{kind}-{depth}.portal';src.write_text(program(kind,depth))
    c=[run([x.resolve(),'compiler',*mode,'emit-c',src]).stdout for x in (a.baseline,a.candidate)]
    assert c[0]==c[1],(kind,depth,mode)
    pairs+=1
    if depth!=8:continue
    for driver in a.cc:
     for x in (a.baseline,a.candidate):
      exe=root/'native';run([x.resolve(),'compiler',*mode,'build',src,'--cc',driver,'-o',exe]);builds+=1
      for value in ('7','-3','0','127','bad',None):
       code,want=oracle(kind,depth,value)
       q=run([exe]+([value]if value is not None else []),code)
       assert q.stdout==want and not q.stderr
       outputs+=1
print(f'{pairs} exact C pairs, {builds} native builds, {outputs} native outputs')
