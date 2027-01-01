"""Combined package enum callbacks and exact source memo controls."""
from pathlib import Path
import argparse,hashlib,json,os,shutil,subprocess,sys,tempfile
p=argparse.ArgumentParser();p.add_argument('candidate',type=Path);p.add_argument('--baseline',type=Path,required=True);p.add_argument('--cc',required=True);a=p.parse_args()
P=a.candidate.resolve();B=a.baseline.resolve();CC=a.cc;R=Path(__file__).resolve().parents[1]
def run(cmd,rc=0,cwd=None):
 q=subprocess.run(list(map(str,cmd)),capture_output=True,cwd=cwd,timeout=120)
 assert q.returncode==rc,(cmd,q.returncode,q.stdout[-1000:],q.stderr[-1500:]);return q
def cli(exe,root,op,out=None,code=0):
 args=[exe,'compiler','--edition','graph-v1',op,root/'src/main.portal','--source-root',root,'--cc',CC]
 if out:args+=['-o',out]
 return run(args,code)
with tempfile.TemporaryDirectory(prefix='portal-enum-package-')as td:
 w=Path(td)
 # An actual source-export/locked package of the independently frozen jobs API.
 lib=w/'jobs';run([P,'--edition','graph-v1','new',lib])
 frozen=R/'qa/enum-callables-frozen/jobs'
 (lib/'src/jobs.portal').write_bytes((frozen/'jobs.portal').read_bytes())
 exported=w/'jobs-1';run([P,'package','--project',lib,'--entry','src/jobs.portal','--version','1.0.0','--out',exported])
 app=w/'consumer';run([P,'--edition','graph-v1','new',app])
 run([P,'add',exported,'--alias','jobs'],cwd=app)
 (app/'src/main.portal').write_text((frozen/'held.portal').read_text().replace('"jobs.portal"','"pkg:jobs"'))
 run([P,'package-check'],cwd=app)
 exe=w/'app';cli(P,app,'build',exe);assert run([exe]).stdout==b'done'
 good=exe.read_bytes()
 # A mutated pinned source is refused before replacing the previously valid artifact.
 vend=app/'.portal-vendor/jobs';sources=[x for x in vend.rglob('*.portal')if x.is_file()]
 assert sources
 f=sources[0];original=f.read_bytes();f.write_bytes(original+b'\n// changed')
 r=cli(P,app,'build',exe,code=1);assert exe.read_bytes()==good and b'vendor content drift' in r.stderr,r.stderr
 f.write_bytes(original);cli(P,app,'build',exe);assert exe.read_bytes()==good
 # Independent previously supported graph package application: exact C,
 # binary and result, plus malformed source diagnostic, relative vendor drift.
 routing=w/'routing';shutil.copytree(R/'examples/routing',routing)
 entry=routing/'main.portal'
 def route(exe,op,out=None,rc=0):
  cmd=[exe,'compiler','--edition','graph-v1',op,entry,'--source-root',routing,'--cc',CC,'--opt','O2']
  if out:cmd+=['-o',out]
  return run(cmd,rc)
 assert route(B,'emit-c').stdout==route(P,'emit-c').stdout
 old=w/'old';new=w/'new';route(B,'build',old);route(P,'build',new);assert old.read_bytes()==new.read_bytes()
 data=w/'route.json';data.write_text(json.dumps({'nodes':3,'start':0,'edges':[{'source':0,'target':1,'cost':9},{'source':0,'target':2,'cost':1},{'source':2,'target':1,'cost':2}]}))
 assert json.loads(run([old,data]).stdout)==json.loads(run([new,data]).stdout)==[0,3,1]
 saved=new.read_bytes();prior=entry.read_bytes();entry.write_bytes(prior+b'\nfn malformed(\n')
 err0=route(B,'build',old,1).stderr;err1=route(P,'build',new,1).stderr
 assert err0==err1 and new.read_bytes()==saved and old.read_bytes()==saved,(err0,err1)
 entry.write_bytes(prior)
 vendor=[f for f in (routing/'.portal-vendor').rglob('*.portal')if f.is_file()][0];raw=vendor.read_bytes();vendor.write_bytes(raw+b'\n// drift')
 err0=route(B,'build',old,1).stderr;err1=route(P,'build',new,1).stderr
 assert err0==err1 and new.read_bytes()==saved and old.read_bytes()==saved,(err0,err1)
 vendor.write_bytes(raw)
 print('Locked package enum callable output, pin drift retains artifact; packaged routing exact C/binary/oracle, malformed source and pin diagnostic parity PASS')
