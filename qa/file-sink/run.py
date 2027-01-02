"""Independent ordinary binary and inventory application output and lifetime controls."""
import argparse,os,itertools,subprocess,tempfile,pathlib
from oracle import binary,block_archive,inventory
p=argparse.ArgumentParser();p.add_argument('--portal',required=True,type=pathlib.Path);p.add_argument('--cc',action='append',default=[]);a=p.parse_args()
r=pathlib.Path(__file__).resolve().parent; compiler=a.portal.resolve();env=os.environ.copy();cases=builds=0
with tempfile.TemporaryDirectory(prefix='portal-file-sink-') as dt:
 d=pathlib.Path(dt);src=d/'input';dest=d/'output';aux=d/'second';exe=d/'run'
 def call(args,expected=0,stdout=b''):
  global cases
  q=subprocess.run([exe,*map(str,args)],capture_output=True,env=env,timeout=30)
  assert q.returncode==expected and (expected!=0 or (q.stdout==stdout and not q.stderr)),q
  cases+=1
 for cc,mode,name in itertools.product(a.cc or ['gcc'],((),('--callables',),('--edition','graph-v1')),('blocks','inventory','controls')):
  q=subprocess.run([compiler,'compiler',*mode,'build',r/(name+'.portal'),'--cc',cc,'-o',exe],capture_output=True,env=env,timeout=120);assert q.returncode==0,q.stderr;builds+=1
  if name=='blocks':
   for n,b in itertools.product((0,1,32767,32768,32769,1048579,8388613),(4096,32768,1048576)):
    data=binary(n);src.write_bytes(data);dest.unlink(missing_ok=True);call([src,dest,b]);assert dest.read_bytes()==block_archive(data,b)
   dest.unlink();src.write_bytes(b'data')
   for b in ('0','1048577'):
    call([src,dest,b],3);assert not dest.exists()
   src.unlink();call([src,dest,'4096'],3);assert not dest.exists()
   src.write_bytes(b'data');dest.write_bytes(b'preserve');call([src,dest,'4096'],3);assert dest.read_bytes()==b'preserve'
  elif name=='inventory':
   for n in (0,1,200,4096,200000):
    data,expected,stdout=inventory(n);src.write_bytes(data);dest.write_bytes(b'prior');call([src,dest],stdout=stdout);assert dest.read_bytes()==expected
   src.write_bytes(b'A\t'+b'x'*5000);dest.write_bytes(b'prior');call([src,dest],3);assert dest.read_bytes()==b'prior'
   src.unlink();call([src,dest],3);assert dest.read_bytes()==b'prior'
  else:
   dest.unlink(missing_ok=True);aux.unlink(missing_ok=True);call([dest,aux]);assert dest.read_bytes()==b'oldnew' and aux.read_bytes()==b'aXYdeold'
  print(cc,mode,name,'passed',cases,flush=True)
print('PASS',builds,'native builds',cases,'oracle/negative controls')
