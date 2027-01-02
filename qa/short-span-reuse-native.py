"""Native optional immutable short-span reuse and unchanged default compiler."""
from pathlib import Path
import argparse,os,subprocess,tempfile
a=argparse.ArgumentParser();a.add_argument('--candidate',required=True,type=Path);a.add_argument('--baseline',required=True,type=Path);a.add_argument('--cc',default='/usr/bin/gcc');args=a.parse_args()
root=Path(__file__).resolve().parent/'short-span-reuse-fixtures'; env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1')
for x in ['CPATH','C_INCLUDE_PATH','CPLUS_INCLUDE_PATH','PORTAL_INCREMENTAL_FUNCTION_SHARDS']:env.pop(x,None)
def run(*v):return subprocess.run([str(x) for x in v],env=env,capture_output=True,timeout=120)
count=0
with tempfile.TemporaryDirectory(prefix='portal-short-span-')as td:
 d=Path(td)
 for mode in ([],['--callables'],['--edition','graph-v1']):
  for n,expected,argv in [('owns',b'ownership ok\n',[]),('worker',b'workers ok\n',[]),('borrow',b'borrow ok\n',[root/'borrow-input'])]:
   f=root/(n+'.portal')
   old=run(args.baseline,'compiler',*mode,'emit-c',f);new=run(args.candidate,'compiler',*mode,'emit-c',f)
   assert old.returncode==new.returncode==0 and old.stdout==new.stdout,(mode,n,old.stderr,new.stderr);count+=1
   exe=d/'candidate';q=run(args.candidate,'compiler',*mode,'build',f,'--cc',args.cc,'--short-span-reuse','-o',exe)
   assert q.returncode==0,(mode,n,q.stderr)
   q=run(exe,*argv);assert (q.returncode,q.stdout,q.stderr)==(0,expected,b''),(mode,n,q);count+=1
  q=run(args.candidate,'compiler',*mode,'check',root/'owns.portal','--cc',args.cc,'--short-span-reuse');assert q.returncode==0,q.stderr;count+=1
  for cmd,extra in [('build',['--incremental-dir',d/'never-dir','-o',d/'never-exe']),('build',['--debug','-o',d/'never-exe']),('build-policy',['-o',d/'never.so']),('effects',[])]:
   q=run(args.candidate,'compiler',*mode,cmd,root/'no-use.portal','--short-span-reuse',*extra)
   assert q.returncode and b'short-span-reuse' in q.stderr,(mode,cmd,q.stderr)
   assert not any((d/x).exists() for x in ['never-dir','never-exe','never.so']);count+=1
print('PASS',count,'default identity, native ownership/reader/worker and explicit mode-gate controls')
