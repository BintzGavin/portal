import argparse,os,subprocess,tempfile,pathlib,itertools
from oracle import binary,telemetry,export,verify
p=argparse.ArgumentParser();p.add_argument("--portal",required=True,type=pathlib.Path);p.add_argument("--cc",action="append",default=[]);a=p.parse_args()
r=pathlib.Path(__file__).resolve().parent;compiler=a.portal.resolve();env=os.environ.copy()
builds=cases=0
with tempfile.TemporaryDirectory(prefix='portal-gzip-') as temp:
 d=pathlib.Path(temp);src=d/'src';dest=d/'dest';exe=d/'run'
 for cc in (a.cc or ['gcc']):
  for mode in ([],['--callables'],['--edition','graph-v1']):
   for name in ('binary','telemetry'):
    q=subprocess.run([compiler,'compiler',*mode,'build',r/(name+'.portal'),'--cc',cc,'-o',exe],capture_output=True,env=env,timeout=120);assert q.returncode==0,(cc,mode,name,q.stderr);builds+=1
    def run(data,expected,args):
     global cases
     src.write_bytes(data);q=subprocess.run([exe,src,dest,*map(str,args)],capture_output=True,env=env,timeout=30)
     assert q.returncode==0 and not q.stdout and not q.stderr,(name,args,q.returncode,q.stdout,q.stderr)
     verify(dest.read_bytes(),expected);dest.unlink();cases+=1
    if name=='binary':
     for n,kind,chunk,level in [(0,'random',1,0),(1,'random',1,-1),(32767,'random',16384,6),(32768,'repeated',32768,9),(32769,'random',32768,1),(1048579,'random',1048576,0),(1048579,'repeated',16384,9),(8388613,'random',1048576,6),(8388613,'repeated',32768,-1),(100,'repeated',1,1)]:
      data=binary(n,kind);run(data,data,[chunk,level])
     extras=[([0,6],3),([1048577,6],3),([1024,10],3),([1024,-2],3)]
     args=['32768','6']
    else:
     for n,lf in itertools.product((0,1,200,4096,200000),(True,False)):
      data=telemetry(n,lf);run(data,export(data),[])
     extras=[];args=[]
     src.write_bytes(b'A\t'+b'z'*5000);q=subprocess.run([exe,src,dest],capture_output=True,env=env);assert q.returncode==3 and not dest.exists();cases+=1
    for a,code in extras:
     src.write_bytes(b'data');q=subprocess.run([exe,src,dest,*map(str,a)],capture_output=True,env=env,timeout=10);assert q.returncode==code and not dest.exists(),(a,q.returncode,q.stderr);cases+=1
    src.unlink();q=subprocess.run([exe,src,dest,*args],capture_output=True,env=env);assert q.returncode==3 and not dest.exists();cases+=1
    src.write_bytes(b'data');dest.write_bytes(b'preserve');q=subprocess.run([exe,src,dest,*args],capture_output=True,env=env);assert q.returncode!=0 and dest.read_bytes()==b'preserve';dest.unlink();cases+=1
    print(cc.split('/')[-1],mode,name,'ok',cases,flush=True)
print('actual',builds,'builds',cases,'independent file oracles and negative cases')
