#!/usr/bin/env python3
"""Focused installed source/image checks for optional stable function shards."""
import argparse,array,hashlib,json,os,pathlib,shutil,socket,subprocess,tempfile
p=argparse.ArgumentParser()
p.add_argument('--baseline',type=pathlib.Path,required=True)
p.add_argument('--candidate',type=pathlib.Path,required=True)
p.add_argument('--cc',default='gcc')
a=p.parse_args()
base=a.baseline.resolve();cand=a.candidate.resolve()
RUNTIME="fn acquire(path:str)->result<reader>{return open_input(path);}\nfn release(r:reader)->result<i64>{return reader_close(r);}\nfn regular(path:str)->result<reader>{return try_open_regular(path);}\nfn extra0()->i64{return 0;}\nfn extra1()->i64{return 1;}\nfn extra2()->i64{return 2;}\nfn extra3()->i64{return 3;}\nfn extra4()->i64{return 4;}\nfn extra5()->i64{return 5;}\nfn extra6()->i64{return 6;}\nfn extra7()->i64{return 7;}\nfn extra8()->i64{return 8;}\nfn extra9()->i64{return 9;}\nfn main()->i64{\n let path:str=arg(1);\n let a:reader=value(acquire(path));let b:reader=value(acquire(path));\n let c:reader=value(acquire(path));let d:reader=value(acquire(path));\n let e:reader=value(acquire(path));let f:reader=value(acquire(path));\n let g:reader=value(acquire(path));let h:reader=value(acquire(path));\n if is_ok(acquire(path)){return 1;}\n if !is_ok(release(a)){return 2;}\n let i:reader=value(acquire(path));\n if !is_ok(release(b))||!is_ok(release(c))||!is_ok(release(d))||!is_ok(release(e))||\n !is_ok(release(f))||!is_ok(release(g))||!is_ok(release(h))||!is_ok(release(i)){return 3;}\n arena{\n  let j:reader=value(regular(path));\n  if is_ok(regular(path)){return 4;}\n  if !is_ok(release(j)){return 5;}\n  if is_ok(regular(path)){return 6;}\n }\n arena{\n  let k:reader=value(regular(path));\n  if !is_ok(release(k)){return 7;}\n }\n print(\"shared-ok\");return 0;\n}\n"
POOL="fn finish(req:http_request)->result<i64>{return http_pool_done(req);}\nfn work()->result<i64>{\n let req:http_request=http_pool_next()?;\n if !http_reply(req,200,\"local-ok\"){return err<i64>(\"reply failed\");}\n return finish(req);\n}\nfn extra0()->i64{return 0;}\nfn extra1()->i64{return 1;}\nfn extra2()->i64{return 2;}\nfn extra3()->i64{return 3;}\nfn extra4()->i64{return 4;}\nfn extra5()->i64{return 5;}\nfn extra6()->i64{return 6;}\nfn extra7()->i64{return 7;}\nfn extra8()->i64{return 8;}\nfn extra9()->i64{return 9;}\nfn extra10()->i64{return 10;}\nfn extra11()->i64{return 11;}\nfn main()->i64{\n let r:result<i64>=work();\n if !is_ok(r){eprint(error(r));return 2;}\n let second:result<i64>=work();\n if !is_ok(second){eprint(error(second));return 3;}\n print(\"done\");return 0;\n}\n"
E={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'}
for k in ('PORTAL_INCREMENTAL_FUNCTION_SHARDS','PORTAL_INCREMENTAL_HEADER','PORTAL_INCREMENTAL_PROTOTYPES','CPATH','C_INCLUDE_PATH','COMPILER_PATH','GCC_EXEC_PREFIX','SDKROOT','CLANG_CONFIG_FILE_SYSTEM_DIR','CLANG_CONFIG_FILE_USER_DIR','LD_PRELOAD','LD_AUDIT'):
 E.pop(k,None)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def project(d,src):
 d.mkdir();(d/'portal.json').write_text('{"name":"shards","edition":"graph-v1","entry":"main.portal","tests":[]}\n')
 (d/'main.portal').write_text(src);(d/'input.txt').write_text('hello\n')
 return d/'.portal/bin/shards'
def build(portal,d,on=False,jobs=1,extra=None,fail=False):
 env={**E,**(extra or {})}
 if on:env['PORTAL_INCREMENTAL_FUNCTION_SHARDS']='1'
 q=subprocess.run([portal,'build','--incremental','--jobs',str(jobs),'--cc',a.cc],cwd=d,env=env,capture_output=True,timeout=120)
 assert (q.returncode!=0)==fail,(q.returncode,q.stdout,q.stderr)
 return q if fail else json.loads(q.stdout.splitlines()[0])
def run(exe,d,expected):
 q=subprocess.run([exe,'input.txt'],cwd=d,capture_output=True,timeout=20)
 assert (q.returncode,q.stdout,q.stderr)==(0,expected,b''),(q.returncode,q.stdout,q.stderr)
def active(r):
 assert r['function_shards'] and not r.get('function_shard_fallback'),r
def fallback(r,why):
 assert not r['function_shards'] and r['function_shard_fallback']==why,r
def pool(exe):
 parent,child=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET);parent.settimeout(5)
 q=subprocess.Popen([exe],stdin=child,stdout=subprocess.PIPE,stderr=subprocess.PIPE);child.close()
 try:
  assert parent.recv(1)==b'Y'
  for _ in range(2):
   with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as server:
    server.bind(('127.0.0.1',0));server.listen(1)
    with socket.create_connection(server.getsockname(),timeout=3) as c:
     conn,_=server.accept()
     with conn:
      c.sendall(b'GET /local HTTP/1.1\r\nHost: localhost\r\n\r\n')
      parent.sendmsg([b'R'],[(socket.SOL_SOCKET,socket.SCM_RIGHTS,array.array('i',[conn.fileno()]))])
     response=b''
     while True:
      data=c.recv(4096)
      if not data:break
      response+=data
     assert b'local-ok' in response
     assert parent.recv(1)==b'A'
  out,err=q.communicate(timeout=5);assert (q.returncode,out,err)==(0,b'done',b'')
 finally:
  parent.close()
  if q.poll() is None:q.kill();q.wait()
with tempfile.TemporaryDirectory(prefix='portal-installed-shards-') as tmp:
 d=pathlib.Path(tmp); stock=d/'stock';old=project(stock,RUNTIME);build(base,stock);run(old,stock,b'shared-ok')
 off=d/'off';old2=project(off,RUNTIME);r=build(cand,off);run(old2,off,b'shared-ok');assert sha(old)==sha(old2) and 'function_shards' not in r
 on=d/'on';exe=project(on,RUNTIME);r=build(cand,on,True);active(r);run(exe,on,b'shared-ok');units=set(r['compiled']);assert len(units)>=2
 warm=build(cand,on,True);active(warm);assert not warm['compiled'] and set(warm['reused'])==units,warm
 edit=RUNTIME.replace('print("shared-ok")','print("shared-next")');assert edit!=RUNTIME
 (on/'main.portal').write_text(edit);r=build(cand,on,True);active(r);run(exe,on,b'shared-next');assert len(r['compiled'])==1 and set(r['reused'])==units-set(r['compiled']),r
 abi=edit.replace('fn extra0()->i64{return 0;}','fn extra0(x:i64)->i64{return x;}');assert abi!=edit
 (on/'main.portal').write_text(abi);r=build(cand,on,True);active(r);run(exe,on,b'shared-next');assert not r['reused'],r
 retained=sha(exe);(on/'main.portal').write_text('fn main()->i64{return @;}')
 build(cand,on,True,fail=True);assert sha(exe)==retained
 four=d/'four';e=project(four,RUNTIME);r=build(cand,four,True,4);active(r);run(e,four,b'shared-ok')
 include=d/'include';include.mkdir();cp=d/'cp';e=project(cp,RUNTIME);r=build(cand,cp,True,extra={'CPATH':str(include)});fallback(r,'unreviewed native include/tool overrides');run(e,cp,b'shared-ok');assert sha(e)==sha(old)
 # Mutate only a disposable copy of the SDK, never the managed installation.
 copied=d/'unknown-sdk';shutil.copytree(cand.parent.parent,copied,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
 h=copied/'lib/runtime_i64.h';h.write_bytes(h.read_bytes()+b'\n/* unknown library edit */\n')
 unk=d/'unknown';e=project(unk,RUNTIME);r=build(copied/'bin/portal',unk,True);fallback(r,'unreviewed compiler library identity');run(e,unk,b'shared-ok');assert sha(e)==sha(old)
 for name,portal,on in [('pool-base',base,False),('pool-on',cand,True),('pool-off',cand,False)]:
  pd=d/name;pe=project(pd,POOL);r=build(portal,pd,on);pool(pe)
  if on:fallback(r,'translation-unit-owned runtime state')
  if name=='pool-base':pool_sha=sha(pe)
  else:assert sha(pe)==pool_sha
 for opt,val in [('PORTAL_INCREMENTAL_HEADER','pch'),('PORTAL_INCREMENTAL_PROTOTYPES','reachable')]:
  d2=d/val;project(d2,RUNTIME);build(cand,d2,True,extra={opt:val},fail=True)
 print('stable function shards: default bytes, actual active/warm/body/ABI/failed artifact, jobs4, CPATH, unknown library, native pool A/A, unsupported combos PASS')
