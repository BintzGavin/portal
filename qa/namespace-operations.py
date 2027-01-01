#!/usr/bin/env python3
"""Native local spool ingestion and explicit descriptor-relative entry operations."""
import json,os,pathlib,subprocess,sys,tempfile
import argparse
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('portal',type=pathlib.Path)
parser.add_argument('baseline',nargs='?',type=pathlib.Path)
parser.add_argument('--cc',default='gcc')
args=parser.parse_args();P=args.portal.resolve();BASE=args.baseline.resolve() if args.baseline else None;CC=args.cc
SOURCE=r'''
fn result_code(r:result<i64>)->i64{if !is_ok(r){print(error(r));return 2;}return value(r);}
fn main()->i64{
 let op:str=arg(1);
 if eq(op,"mkdir"){return result_code(directory_create(arg(2),arg(3)));}
 if eq(op,"move"){return result_code(entry_move(arg(2),arg(3),arg(4),arg(5)));}
 if eq(op,"unlink"){return result_code(entry_unlink(arg(2),arg(3)));}
 if eq(op,"rmdir"){return result_code(directory_remove(arg(2),arg(3)));}
 if eq(op,"ingest"){
  let d:result<i64>=directory_create(arg(2),"archive");if !is_ok(d){return result_code(d);}
  let m:result<i64>=entry_move(arg(2),"ready.bin",concat(arg(2),"/archive"),"job.bin");if !is_ok(m){return result_code(m);}
  let u:result<i64>=entry_unlink(arg(2),"done.flag");if !is_ok(u){return result_code(u);}
  return 0;
 }
 return 1;
}
'''
count=0
def run(args,code=0,cwd=None):
 global count
 args=list(map(os.fsdecode,args))
 if len(args)>1 and args[1]=='compiler':args+=['--cc',CC]
 c=subprocess.run(args,cwd=cwd,capture_output=True,timeout=90)
 assert c.returncode==code,(args,c.returncode,c.stdout[:1000],c.stderr[:1000])
 count+=1;return c
with tempfile.TemporaryDirectory(prefix='portal-spool-') as tmp:
 root=pathlib.Path(tmp).resolve();src=root/'spool.portal';src.write_text(SOURCE)
 if BASE:
  r=run([BASE,'compiler','check',src],1);assert b'unknown function directory_create' in r.stderr,r.stderr
 for mode,tag,incremental in [((),'ordinary',False),(('--callables',),'typed',False),(('--edition','graph-v1'),'graph',False),((),'ordinary-inc',True),(('--edition','graph-v1'),'graph-inc',True)]:
  exe=root/tag;opts=['--incremental-dir',root/(tag+'-cache')] if incremental else []
  build=[P,'compiler',*mode,'build',src,'-o',exe,*opts];run(build)
  if incremental:
   r=run(build);assert not json.loads(r.stdout.splitlines()[0])['compiled'],r.stdout
  d=root/(tag+'-data');d.mkdir();sibling=root/(tag+'-outside');sibling.mkdir()
  payload=b'\0\xff\nraw\r\0';(d/'ready.bin').write_bytes(payload);(d/'done.flag').touch();(d/'keep').write_bytes(b'keep');(sibling/'sentinel').write_bytes(b'outside')
  def op(*args,code=0):return run([exe,*args],code)
  op('ingest',d);ar=d/'archive';assert (ar/'job.bin').read_bytes()==payload and not (d/'ready.bin').exists() and not (d/'done.flag').exists() and (d/'keep').read_bytes()==b'keep'
  (d/'ready.bin').write_bytes(b'new')
  r=op('move',d,'ready.bin',ar,'job.bin',code=2);assert r.stdout==b'entry exists' and (d/'ready.bin').read_bytes()==b'new' and (ar/'job.bin').read_bytes()==payload
  op('move',d,'missing',ar,'other',code=2);op('move',d,'ready.bin',d/'missing','other',code=2);assert (d/'ready.bin').exists()
  op('rmdir',d,'archive',code=2);op('unlink',d,'archive',code=2);assert (ar/'job.bin').exists()
  for name in ('archive','.','..','x/y','', 'z'*256):op('mkdir',d,name,code=2)
  (d/'escape').symlink_to(sibling,target_is_directory=True);op('mkdir',d/'escape','bad',code=2);op('move',d,'keep',d/'escape','bad',code=2);assert not (sibling/'bad').exists()
  op('move',d,'escape',d,'renamed-link');assert (d/'renamed-link').is_symlink() and (sibling/'sentinel').read_bytes()==b'outside'
  op('unlink',d,'renamed-link');assert not (d/'renamed-link').exists() and (sibling/'sentinel').read_bytes()==b'outside'
  op('mkdir',d/'not-there','child',code=2);assert not (d/'not-there').exists()
  op('mkdir',d,'café');op('rmdir',d,'café')
  op('mkdir',d,b'raw-\xff');op('rmdir',d,b'raw-\xff')
  op('mkdir',str(d)+'/../'+d.name,'bad',code=2);assert not (d/'bad').exists()
  op('move',d,'keep',d,'keep',code=2);assert (d/'keep').read_bytes()==b'keep'
  op('mkdir',d,'empty');op('rmdir',d,'empty');assert not (d/'empty').exists()
  print('native',tag,'spool and namespace controls PASS',flush=True)
 for name in ('directory_create','entry_move','entry_unlink','directory_remove'):
  r=json.loads(run([P,'api','--builtin','--format','json',name]).stdout)
  assert r['matches'][0]['name']==name and r['matches'][0]['effect_categories']==['file_write']
 invalid=root/'invalid.portal'
 invalid.write_text('fn main()->i64{let r:result<i64>=directory_create(arg(1),"name\\u0000tail");if is_ok(r){return 1;}print(error(r));return 0;}')
 invalid_exe=root/'invalid-name';run([P,'compiler','build',invalid,'-o',invalid_exe])
 r=run([invalid_exe,root]);assert r.stdout==b'invalid entry name' and not (root/'name').exists()
 report=json.loads(run([P,'compiler','effects',src]).stdout)
 assert set(report['effects'])=={'arguments','file_write','stdio'}
 run([P,'compiler','build',src,'-o',root/'denied','--allow-effects','arguments,stdio'],1)
 run([P,'compiler','build',src,'-o',root/'allowed','--allow-effects','arguments,stdio,file_write'])
 worker=root/'worker.portal'
 worker.write_text('fn job(x:i64)->i64{let r:result<i64>=directory_create(".","unused");if is_ok(r){return value(r);}return x;} fn main()->i64{let v:vec<i64>=vec_new<i64>();push(v,1);let w:vec<i64>=parallel_map(v,job,1);return get(w,0);}')
 for mode in ((),('--callables',),('--edition','graph-v1')):
  r=run([P,'compiler',*mode,'check',worker],1);assert b'forbidden effect' in r.stderr,r.stderr
 policy=root/'policy.portal'
 policy.write_text('fn policy(a:i64,b:i64,c:i64)->i64{let r:result<i64>=directory_create(".","unused");if is_ok(r){return value(r);}return a;}')
 r=run([P,'compiler','build-policy',policy,'-o',root/'policy.so'],1)
 assert b'forbidden effect' in r.stderr or b'namespace operations unavailable' in r.stderr
 # Local shadowing and unrelated C bytes unchanged.
 if BASE:
  shadow=root/'shadow.portal';shadow.write_text('fn entry_move(a:i64)->i64{return a+1;}\nfn main()->i64{print_i64(entry_move(41));return 0;}\n')
  for mode in ((),('--callables',),('--edition','graph-v1')):
   a=run([BASE,'compiler',*mode,'emit-c',shadow]);b=run([P,'compiler',*mode,'emit-c',shadow]);assert a.stdout==b.stdout
 print(json.dumps(dict(nativeModes=5,checks=count)),flush=True)
