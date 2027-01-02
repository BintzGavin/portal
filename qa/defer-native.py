#!/usr/bin/env python3
"""Native scoped cleanup, including eager captures, checked errors and retained artifacts."""
from pathlib import Path
import subprocess,hashlib,json,os,argparse,tempfile,shutil
arg=argparse.ArgumentParser();arg.add_argument('portal',type=Path);arg.add_argument('--baseline',type=Path,required=True);arg.add_argument('--cc',required=True);a=arg.parse_args()
P=a.portal.resolve();B=a.baseline.resolve();L=P.parent.parent/'lib';F=Path(__file__).resolve().parent/'defer-native-fixtures';E={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'}
for k in ('PORTAL_INCREMENTAL_HEADER','PORTAL_INCREMENTAL_PROTOTYPES'):E.pop(k,None)
modes=[[],['--callables'],['--edition','graph-v1']]
def run(*args,code=0,env=E):
 q=subprocess.run(list(map(str,args)),stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,timeout=120);assert q.returncode==code and b'Traceback' not in q.stderr,(args,q.returncode,q.stderr[-1000:]);return q
fixtures=[(F/'direct.portal',[],b'EE2:1:9|E2:1:error|V3:|E4:8|5:bad'),(F/'imported/main.portal',[F/'imported/input'],b'release|closed|line\n|release|closed|error'),(F/'void.portal',[],b'ff')]
with tempfile.TemporaryDirectory(prefix='portal-defer-qa-') as temp:
 N=Path(temp);legacy=N/'legacy.portal';legacy.write_text('fn defer(x:i64)->i64{return x;}fn main()->i64{return defer(0);}')
 bad=N/'bad.portal';exe=N/'run';c=N/'emitted.c'
 negative=[
  'fn f()->void{}fn main()->i64{if true{defer f();}return 0;}',
  'fn f()->void{}fn main()->i64{for i in range(0,2){defer f();}return 0;}',
  'fn f()->void{}fn main()->i64{arena{defer f();}return 0;}',
  'fn f()->i64{return 0;}fn main()->i64{defer f();return 0;}',
  'fn main()->i64{defer print("no");return 0;}',
  'fn f(x:i64)->void{}fn main()->i64{defer f();return 0;}',
  'fn f(x:i64)->void{}fn main()->i64{defer f("wrong");return 0;}',
 ]
 for mode in modes:
  assert run(P,'compiler',*mode,'emit-c',legacy).stdout==run(B,'compiler',*mode,'emit-c',legacy).stdout
  for src,argv,want in fixtures:
   run(P,'compiler',*mode,'build',src,'--cc',a.cc,'-o',exe);q=run(exe,*argv);assert q.stdout==want and not q.stderr
   c.write_bytes(run(P,'compiler',*mode,'emit-c',src).stdout);run(a.cc,'-std=c11','-O2','-DLT_TRACK','-I'+str(L),c,'-lm','-o',exe);q=run(exe,*argv);assert q.stdout==want and b'tracked blocks=0 readers=0' in q.stderr
  prior=hashlib.sha256(exe.read_bytes()).digest()
  for body in negative:
   bad.write_text(body);run(P,'compiler',*mode,'build',bad,'--cc',a.cc,'-o',exe,code=1);assert hashlib.sha256(exe.read_bytes()).digest()==prior
  print(mode,'three native fixtures, zero tracked resources, exact legacy C, seven retained-artifact negative controls PASS',flush=True)
 for mode in [modes[0],modes[2]]:
  d=N/('graph' if mode else 'ordinary');shutil.copytree(F/'imported',d);src=d/'main.portal';dep=d/'cleanup.portal';cache=d/'cache';e={**E,'PORTAL_INCREMENTAL_PROTOTYPES':'reachable'}
  cmd=[P,'compiler',*mode,'build',src,'--cc',a.cc,'-o',exe,'--incremental-dir',cache]
  cold=json.loads(run(*cmd,env=e).stdout);assert len(cold['compiled'])>=2 and run(exe,d/'input').stdout==fixtures[1][2]
  warm=json.loads(run(*cmd,env=e).stdout);assert not warm['compiled']
  dep.write_text(dep.read_text().replace('"closed|"','"done|"'));edit=json.loads(run(*cmd,env=e).stdout);assert edit['compiled'] and run(exe,d/'input').stdout==fixtures[1][2].replace(b'closed|',b'done|')
  effect=json.loads(run(P,'compiler',*mode,'effects',src).stdout);assert effect['functions']
  print(mode,'incremental cold/warm/edit and effect graph PASS',flush=True)
print('public scoped defer native QA PASS')
