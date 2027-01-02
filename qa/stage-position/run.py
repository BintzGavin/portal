#!/usr/bin/env python3
"""Two ordinary binary writers using bounded staged backpatching."""
import argparse,pathlib,subprocess,tempfile
from oracle import input_bytes,archive,raster
p=argparse.ArgumentParser();p.add_argument('--portal',required=True,type=pathlib.Path);p.add_argument('--cc',action='append',default=[]);a=p.parse_args()
root=pathlib.Path(__file__).resolve().parent;portal=a.portal.resolve()
builds=cases=0
with tempfile.TemporaryDirectory(prefix='portal-stage-position-') as td:
 d=pathlib.Path(td)
 for driver in a.cc or ['gcc']:
  for mode in ([],['--callables'],['--edition','graph-v1']):
   for name,oracle,sizes in (('archive',archive,(0,1,32767,32768,32769,1048583,8388611)),('raster',raster,(4,8,4096,32768,1048576))):
    exe=d/'native';q=subprocess.run([portal,'compiler',*mode,'build',root/f'{name}.portal','--cc',driver,'-o',exe],capture_output=True,timeout=120);assert q.returncode==0,q.stderr;builds+=1
    src=d/'input';dest=d/'output'
    for n in sizes:
     data=input_bytes(n);src.write_bytes(data)
     q=subprocess.run([exe,src,dest],capture_output=True,timeout=30);assert q.returncode==0 and not q.stdout and not q.stderr;assert dest.read_bytes()==oracle(data);dest.unlink();cases+=1
    if name=='raster':
     for n in (0,1,3,5,4097):
      src.write_bytes(input_bytes(n));q=subprocess.run([exe,src,dest],capture_output=True);assert q.returncode==3 and not dest.exists();cases+=1
    src.unlink();q=subprocess.run([exe,src,dest],capture_output=True);assert q.returncode==3 and not dest.exists();cases+=1
    src.write_bytes(input_bytes(8));dest.write_bytes(b'preserve');q=subprocess.run([exe,src,dest],capture_output=True);assert q.returncode!=0 and dest.read_bytes()==b'preserve';dest.unlink();cases+=1
    q=subprocess.run([exe,src,d/'missing'/'x'],capture_output=True);assert q.returncode!=0 and not(d/'missing').exists();cases+=1
print(builds,'native builds,',cases,'exact byte and no-publication controls')
