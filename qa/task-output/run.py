#!/usr/bin/env python3
"""Native successful, retained, append, and error output checks."""
import argparse,pathlib,subprocess,tempfile
from oracle import oracle
p=argparse.ArgumentParser();p.add_argument('--portal',type=pathlib.Path,required=True);p.add_argument('--cc',action='append',default=[]);a=p.parse_args()
root=pathlib.Path(__file__).resolve().parent
def run(args):
 q=subprocess.run(list(map(str,args)),capture_output=True,timeout=120);assert q.returncode==0,(args,q.returncode,q.stderr);return q
count=0
with tempfile.TemporaryDirectory(prefix='portal-task-output-') as tmp:
 for driver in a.cc or ['gcc']:
  for mode in ([],['--callables'],['--edition','graph-v1']):
   for kind in 'ab':
    e=pathlib.Path(tmp)/'native';run([a.portal.resolve(),'compiler',*mode,'build',root/f'{kind}.portal','--cc',driver,'-o',e])
    for n,w,f,reuse in [(0,4,-1,0),(128,1,-1,0),(128,4,-1,128),(8192,4,-1,128),(128,4,20 if kind=='a'else 62,128),(128,0,-1,0),(65536,4,-1,0)]:
     q=run([e,n,w,f,reuse]);assert not q.stderr and q.stdout==oracle(kind.upper(),n,w,f,reuse);count+=1
 for driver in a.cc or ['gcc']:
  for kind in 'ab':
   e=pathlib.Path(tmp)/'native';run([a.portal.resolve(),'compiler','build',root/f'{kind}-append.portal','--cc',driver,'-o',e])
   for n in (8191,32769,65535):
    count0,total,weight=map(int,oracle(kind.upper(),n,4,-1,0).split())
    want=f'{count0+1} {total+(7 if kind=="a" else 21)} {weight+(7 if kind=="a" else 4)*(n+1)}\n'.encode()
    q=run([e,n,4,-1,0]);assert not q.stderr and q.stdout==want;count+=1
print(count,'native exact task and append controls')
