from pathlib import Path
import os,subprocess,json,time,tempfile,shutil,statistics,hashlib
import argparse
arg=argparse.ArgumentParser();arg.add_argument('portal',type=Path);arg.add_argument('--baseline',type=Path,required=True);a=arg.parse_args()
P=a.portal.resolve();B=a.baseline.resolve();R=Path(tempfile.mkdtemp(prefix='portal-native-session-qa-'));base=r'use "rates.portal" as rates;fn shipment_total(n:i64,r:i64)->result<i64>{return try_i64_mul(n,r);}fn main()->i64{let total:result<i64>=shipment_total(6,rates::unit_rate());if !is_ok(total){return 1;}print_i64(value(total));print("\n");return 0;}';rates='pub fn unit_rate()->i64{return 5;}';E={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'}

for k in ('CPATH','C_INCLUDE_PATH','CPLUS_INCLUDE_PATH','COMPILER_PATH','GCC_EXEC_PREFIX','LIBRARY_PATH','PORTAL_INCREMENTAL_HEADER','PORTAL_INCREMENTAL_PROTOTYPES'):E.pop(k,None)
rows=[]
class Session:
 def __init__(self,d,opt=True,over=None):
  self.root=d;self.temp=tempfile.TemporaryDirectory(dir=R);self.env={**E,'TMPDIR':self.temp.name,**(over or {})};arg=[P,'check-session','--workspace',d]+(['--native-runtime-check'] if opt else [])
  self.p=subprocess.Popen(list(map(str,arg)),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,env=self.env);self.ready=json.loads(self.p.stdout.readline());assert self.ready['ready'],self.ready
 def call(self,mode):
  q={'source':str(self.root/'main.portal'),'root':str(self.root)}
  if mode=='graph':q['edition']='graph-v1'
  if mode=='callables':q['callables']=True
  start=time.monotonic_ns();self.p.stdin.write(json.dumps(q)+'\n');self.p.stdin.flush();r=json.loads(self.p.stdout.readline());r['wall_ms']=(time.monotonic_ns()-start)/1e6;return r
 def close(self):
  self.p.stdin.write('{"quit":true}\n');self.p.stdin.flush();assert json.loads(self.p.stdout.readline())['bye'];self.p.stdin.close();self.p.wait(timeout=10);assert self.p.returncode==0;self.temp.cleanup()
def direct(d,mode,cmd='check'):
 opts={'ordinary':[],'callables':['--callables'],'graph':['--edition','graph-v1']}[mode];start=time.monotonic_ns();q=subprocess.run(list(map(str,[B,'compiler',*opts,cmd,d/'main.portal','--source-root',d])),capture_output=True,text=True,env=E,timeout=60);return q,(time.monotonic_ns()-start)/1e6
def equal(q,d):
 assert (q['exit'],q.get('stdout',''),q.get('stderr',''))==(d.returncode,d.stdout,d.stderr),(q,d.returncode,d.stdout,d.stderr)
with tempfile.TemporaryDirectory(dir=R) as root:
 root=Path(root);w=root/'work';w.mkdir();src=w/'main.portal';dep=w/'rates.portal';src.write_text(base);dep.write_text(rates)
 session=Session(w);assert all(session.ready['native_runtime_headers'].values()),session.ready
 try:
  for mode in ['ordinary','callables','graph']:
   header='runtime_base.h' if mode=='graph' else 'runtime.h'
   for step,main,rr,out in [('base',base,rates,30),('local',base.replace('shipment_total(6','shipment_total(9'),rates,45),('import',base.replace('shipment_total(6','shipment_total(9'),rates.replace('return 5','return 11'),99),('bad-import',base,rates.replace('return 5','return "five"'),None),('bad-call',base.replace('shipment_total(6','shipment_total("six"'),rates,None),('restore',base,rates,30)]:
    src.write_text(main);dep.write_text(rr);q=session.call(mode);stock,ms=direct(w,mode);equal(q,stock)
    if out is not None:
     assert q['exit']==0 and q.get('native_runtime_header')==header and not q.get('cached'),q
     gen,_=direct(w,mode,'emit-c');assert q.get('generated_sha256')==hashlib.sha256(gen.stdout.encode()).hexdigest()
    else:assert q['exit']!=0
    rows.append({'mode':mode,'step':step,'pch':q.get('native_runtime_header'),'session_ms':q['wall_ms'],'direct_ms':ms,'expected':out,'exact':True})
   print(mode,'independent edit parity PASS',flush=True)
   # Actual binary semantics after restore.
   opts={'ordinary':[],'callables':['--callables'],'graph':['--edition','graph-v1']}[mode]
   ex=w/'run';subprocess.run(list(map(str,[P,'compiler',*opts,'build',src,'--cc','/usr/bin/gcc','-o',ex])),env=E,check=True,capture_output=True);assert subprocess.check_output([ex])==b'30\n'
  artifacts=list(Path(session.temp.name).rglob('runtime.h.gch'));assert len(artifacts)==1,artifacts
  f=artifacts[0];st=f.stat();with_open=open(f,'r+b');with_open.seek(10);v=with_open.read(1);with_open.seek(10);with_open.write(bytes([v[0]^1]));with_open.close();os.utime(f,ns=(st.st_atime_ns,st.st_mtime_ns))
  src.write_text(base.replace('shipment_total(6','shipment_total(8'));q=session.call('ordinary');stock,ms=direct(w,'ordinary');equal(q,stock);assert not q.get('native_runtime_header') and q.get('cached'),q
  q=session.call('ordinary');assert q.get('cache')=='hit',q
  q=session.call('graph');assert q.get('native_runtime_header')=='runtime_base.h',q
  rows.append({'control':'private corruption, correct ordinary fallback, graph unaffected','passed':True})
 finally:session.close()
 src.write_text(base);dep.write_text(rates);default=Session(w,False)
 try:
  q=default.call('ordinary');r=default.call('ordinary');assert q.get('cached') and r.get('cache')=='hit';rows.append({'control':'default exact cache','passed':True})
 finally:default.close()
 inc=root/'include';inc.mkdir();override=Session(w,True,{'CPATH':str(inc)})
 try:assert not any(override.ready['native_runtime_headers'].values());q=override.call('ordinary');assert q['exit']==0 and not q.get('native_runtime_header');rows.append({'control':'CPATH fallback','passed':True})
 finally:override.close()
print(json.dumps(rows));shutil.rmtree(R);print('native runtime session controls PASS',len(rows))
