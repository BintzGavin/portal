#!/usr/bin/env python3
"""Native process-configuration controls for the read-only environment lookup."""
import json,pathlib,subprocess,sys,tempfile
P=pathlib.Path(sys.argv[1]).resolve()
BASE=pathlib.Path(sys.argv[2]).resolve() if len(sys.argv)>2 else None
count=0
INGEST='''
fn main()->i64{
 let path:result<str>=env_get("PORTAL_IMPORT_PATH");
 if !is_ok(path){return 2;}
 let data:result<str>=try_read_file(value(path));
 if !is_ok(data){return 3;}
 print(format("bytes={}\\n",len(value(data))));
 return 0;
}
'''
SERVICE='''
fn main()->i64{
 let host:result<str>=env_get("PORTAL_BIND_HOST");
 var label:str="localhost";
 if is_ok(host){label=value(host);}
 let port:result<str>=env_get("PORTAL_BIND_PORT");
 if !is_ok(port){return 2;}
 let n:result<i64>=parse_i64(value(port));
 if !is_ok(n){return 3;}
 if value(n)<1||value(n)>65535{return 3;}
 print(format("bind=[{}]:{}\\n",label,value(n)));
 return 0;
}
'''
with tempfile.TemporaryDirectory(prefix='portal-env-recovery-') as td:
 root=pathlib.Path(td)
 def run(args,code=0,p=P,cwd=root):
  global count
  r=subprocess.run([str(p),*map(str,args)],cwd=cwd,capture_output=True)
  assert r.returncode==code,(args,r.returncode,r.stdout[:500],r.stderr[:1000])
  count+=1;return r
 def proc(path,env,want,code=0,args=()):
  global count
  # No ambient user environment is exposed to these fixtures.
  r=subprocess.run([str(path),*args],env=env,cwd=root,capture_output=True)
  assert (r.returncode,r.stdout,r.stderr)==(code,want,b''),(path,r.returncode,r.stdout[:500],r.stderr,want[:500])
  count+=1
 def build(src,out,mode=(),more=(),p=P):
  return run(['compiler',*mode,'build',src,'-o',out,*more],p=p)
 payloads={'stock café.csv':b'item,qty\nbolt,2\n','empty.csv':b'','binary.bin':b'\xff\x00\x0a'}
 for name,data in payloads.items():(root/name).write_bytes(data)
 fixtures={
  'ingest': [({},b'',2),({'PORTAL_IMPORT_PATH':''},b'',3),({'PORTAL_IMPORT_PATH':'missing.csv'},b'',3),
   *[({'PORTAL_IMPORT_PATH':name},f'bytes={len(data)}\n'.encode(),0) for name,data in payloads.items()]],
  'service': [({},b'',2),({'PORTAL_BIND_PORT':''},b'',3),({'PORTAL_BIND_PORT':'x'},b'',3),
   ({'PORTAL_BIND_PORT':'65536'},b'',3),({'PORTAL_BIND_PORT':'-1'},b'',3),
   ({'PORTAL_BIND_PORT':'18446744073709551615'},b'',3),
   ({'PORTAL_BIND_PORT':'443'},b'bind=[localhost]:443\n',0),
   ({'PORTAL_BIND_PORT':'1','PORTAL_BIND_HOST':''},b'bind=[]:1\n',0),
   ({'PORTAL_BIND_PORT':'65535','PORTAL_BIND_HOST':'::1'},b'bind=[::1]:65535\n',0),
   ({'PORTAL_BIND_PORT':'8080','PORTAL_BIND_HOST':'café'},'bind=[café]:8080\n'.encode(),0)]}
 for name,s in {'ingest':INGEST,'service':SERVICE}.items():
  f=root/(name+'.portal');f.write_text(s)
  if BASE:
   r=run(['compiler','build',f,'-o',root/'old'],1,p=BASE)
   assert b'unknown function env_get' in r.stderr
  for mode,tag in (((),'ordinary'),(('--callables',),'typed'),(('--edition','graph-v1'),'graph')):
   exe=root/(name+'-'+tag);build(f,exe,mode)
   for env,out,code in fixtures[name]:proc(exe,env,out,code)
  for mode,tag in (((),'ordinary'),(('--edition','graph-v1'),'graph')):
   exe=root/(name+'-inc-'+tag);cache=root/(name+'-cache-'+tag)
   build(f,exe,mode,['--incremental-dir',cache])
   for env,out,code in fixtures[name]:proc(exe,env,out,code)
   r=build(f,exe,mode,['--incremental-dir',cache]);assert not json.loads(r.stdout.splitlines()[0])['compiled']
 print('Config ingestion and service workflows passed full/typed/graph and ordinary/graph incremental',flush=True)
 # Exact bytes, missing versus empty and owned arena lifetime.
 probe=root/'probe.portal'
 probe.write_text('''
fn lookup(name:str)->result<str>{arena{return env_get(name);}}
fn main()->i64{
 if argc()!=2{return 1;}
 let r:result<str>=lookup(arg(1));
 if !is_ok(r){print(error(r));return 2;}
 print(value(r));return 0;
}
''')
 build(probe,root/'probe')
 for env,key,out,code in [
  ({},'MISSING',b'environment variable missing',2),
  ({'EXACT':''},'EXACT',b'',0),({'EXACT':'x=foo\nbar'},'EXACT',b'x=foo\nbar',0),
  ({'EXACT':'温度'},'EXACT','温度'.encode(),0),
  ({'EXACT':'upper','exact':'lower'},'exact',b'lower',0),
  ({'A-B':'dash'},'A-B',b'dash',0),({b'RAW':b'\xff\xfe'},'RAW',b'\xff\xfe',0),
  ({'BIG':'z'*100000},'BIG',b'z'*100000,0),
  ({},'',b'invalid environment name',2),({},'NAME=PART',b'invalid environment name',2)
 ]:proc(root/'probe',env,out,code,(key,))
 invalid=root/'invalid.portal'
 invalid.write_text('fn main()->i64{let r:result<str>=env_get("NAME\\u0000TAIL");if is_ok(r){return 1;}print(error(r));return 0;}')
 build(invalid,root/'invalid');proc(root/'invalid',{'NAME':'should not match'},b'invalid environment name')
 lookup=json.loads(run(['api','--builtin','env_get','--format','compact']).stdout)['matches'][0]
 assert lookup['parameters']==['str'] and lookup['returns']=='result<str>' and lookup['effect_categories']==['environment']
 report=json.loads(run(['compiler','effects',probe]).stdout)
 assert set(report['effects'])=={'arguments','environment','stdio'}
 run(['compiler','build',probe,'-o',root/'denied','--allow-effects','arguments,stdio'],1)
 run(['compiler','build',probe,'-o',root/'allowed','--allow-effects','arguments,stdio,environment'])
 proc(root/'allowed',{'TEST':'ok'},b'ok',args=('TEST',))
 worker=root/'worker.portal'
 worker.write_text('fn secret(x:i64)->i64{let r:result<str>=env_get("TEST");if is_ok(r){return len(value(r));}return x;} fn main()->i64{let v:vec<i64>=vec_new<i64>();push(v,1);let w:vec<i64>=parallel_map(v,secret,1);return get(w,0);}')
 for mode in ((),('--callables',),('--edition','graph-v1')):
  r=run(['compiler',*mode,'check',worker],1);assert b'forbidden effect' in r.stderr,r.stderr
 policy=root/'policy.portal'
 policy.write_text('fn policy(a:i64,b:i64,c:i64)->i64{let r:result<str>=env_get("TEST");if is_ok(r){return len(value(r));}return a;}')
 r=run(['compiler','build-policy',policy,'-o',root/'policy.so'],1)
 assert b'forbidden effect' in r.stderr or b'environment lookup unavailable' in r.stderr
 child=root/'child.portal'
 child.write_text('fn main()->i64{let p:result<str>=env_get("PORTAL_PRIVATE_TEST");if !is_ok(p){return 1;}let args:vec_str=vec_str();let r:result<ProcessResult>=process_run("/usr/bin/env",args,1000,65536);if !is_ok(r){return 2;}print(value(r).stdout);return value(r).exit_code;}')
 build(child,root/'child');proc(root/'child',{'PORTAL_PRIVATE_TEST':'synthetic-only'},b'PATH=/usr/bin:/bin\nLANG=C.UTF-8\n')
 shadow=root/'shadow.portal';shadow.write_text('fn env_get(s:str)->str{return concat("local:",s);}fn main()->i64{print(env_get("TEST"));return 0;}')
 build(shadow,root/'shadow');proc(root/'shadow',{'TEST':'no'},b'local:TEST')
 assert json.loads(run(['compiler','effects',shadow]).stdout)['effects']==['stdio']
 if BASE:
  for mode in ((),('--callables',),('--edition','graph-v1')):
   args=['compiler',*mode,'emit-c',shadow]
   assert run(args,p=BASE).stdout==run(args).stdout
  cache=root/'old-cache';args=['compiler','build',shadow,'--incremental-dir',cache,'-o',root/'old-shadow']
  run(args,p=BASE);args[-1]=root/'new-shadow'
  r=run(args);assert not json.loads(r.stdout.splitlines()[0])['compiled']
  assert (root/'old-shadow').read_bytes()==(root/'new-shadow').read_bytes()
 producer=root/'producer';run(['--edition','graph-v1','new',producer])
 (producer/'src/config.portal').write_text('pub fn config(name:str)->result<str>{return env_get(name);}')
 package=root/'conf-pkg'
 run(['package','--project',producer,'--entry','src/config.portal','--version','1.0.0','--out',package])
 consumer=root/'consumer';run(['--edition','graph-v1','new',consumer])
 run(['add',package,'--alias','settings'],cwd=consumer);run(['package-check'],cwd=consumer)
 (consumer/'src/main.portal').write_text('use "pkg:settings" as settings;fn main()->i64{let r:result<str>=settings::config("PORTAL_CONFIG");if !is_ok(r){return 2;}print(value(r));return 0;}')
 run(['build','--incremental'],cwd=consumer);proc(consumer/'.portal/bin/consumer',{'PORTAL_CONFIG':'pinned'},b'pinned')
 run(['build','--incremental','--allow-effects','stdio'],1,cwd=consumer)
 r=json.loads(run(['api','--project',consumer,'--from','src/main.portal','settings::config','--format','compact']).stdout)
 assert r['status']=='ok' and r['matches'][0]['provenance']['kind']=='project-lock'
 print('Exact bytes, owned lifetime, invalid names, worker/policy denials, child environment, old emitted code/objects, pinned package passed',flush=True)
 print(count,'CLI/native controls passed',flush=True)
