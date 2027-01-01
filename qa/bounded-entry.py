#!/usr/bin/env python3
"""Real bounded-entry application, native ownership, and deterministic late failures."""
import json,os,pathlib,random,struct,subprocess,sys,tempfile
import argparse
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('portal',type=pathlib.Path);parser.add_argument('baseline',nargs='?',type=pathlib.Path)
parser.add_argument('--cc',default='gcc')
args=parser.parse_args();P=args.portal.resolve();BASE=args.baseline.resolve() if args.baseline else None;CC=args.cc
RAW=r'''
fn received(p:str,n:str,m:i64)->result<str>{arena{return read_entry_bounded(p,n,m);}}
fn main()->i64{if argc()!=4{return 1;}let cap:result<i64>=parse_i64(arg(3));if !is_ok(cap){return 1;}let data:result<str>=received(arg(1),arg(2),value(cap));if !is_ok(data){eprint(error(data));return 2;}print(value(data));return 0;}
'''
ENVELOPE=r'''
fn receive(parent:str,name:str,cap:i64)->result<str>{arena{return read_entry_bounded(parent,name,cap);}}
fn payload(data:str)->result<str>{if len(data)<4{return err<str>("short envelope");}let n:i64=read_u32_le(data,0)?;if n!=len(data)-4{return err<str>("size mismatch");}return ok<str>(slice(data,4,len(data)));}
fn main()->i64{if argc()!=4{return 1;}let cap:result<i64>=parse_i64(arg(3));if !is_ok(cap){return 1;}let read:result<str>=receive(arg(1),arg(2),value(cap));if !is_ok(read){eprint(error(read));return 2;}let body:result<str>=payload(value(read));if !is_ok(body){eprint(error(body));return 3;}print(value(body));return 0;}
'''
WRAP=r'''
#define _GNU_SOURCE
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/stat.h>
extern ssize_t __real_read(int,void*,size_t);
extern int __real_close(int);
static unsigned hits;
static bool match(int fd){const char*p=getenv("PORTAL_FIXTURE_TARGET");struct stat a,b;return p&&fstat(fd,&a)==0&&stat(p,&b)==0&&a.st_dev==b.st_dev&&a.st_ino==b.st_ino;}
ssize_t __wrap_read(int fd,void*buf,size_t count){const char*mode=getenv("PORTAL_FIXTURE_MODE");if(mode&&match(fd)){
 ++hits;if(hits==1&&(!strcmp(mode,"grow")||!strcmp(mode,"shrink"))){int w=open(getenv("PORTAL_FIXTURE_TARGET"),O_WRONLY|O_APPEND);if(w<0)_exit(90);if(!strcmp(mode,"grow")){if(write(w,"Z",1)!=1)_exit(91);}else if(ftruncate(w,1)!=0)_exit(92);if(__real_close(w)!=0)_exit(93);}
 if(hits==2&&!strcmp(mode,"readerr")){errno=EIO;return -1;}
 }return __real_read(fd,buf,count);}
int __wrap_close(int fd){const char*mode=getenv("PORTAL_FIXTURE_MODE");bool inject=mode&&!strcmp(mode,"closeerr")&&match(fd);int rc=__real_close(fd);if(inject){errno=EIO;return -1;}return rc;}
'''
count=0
with tempfile.TemporaryDirectory(prefix='portal-bounded-entry-') as tmp:
 root=pathlib.Path(tmp).resolve();raw=root/'raw.portal';raw.write_text(RAW);app=root/'envelope.portal';app.write_text(ENVELOPE)
 def run(args,code=0,env=None,timeout=60):
  global count
  args=list(map(os.fsdecode,args))
  if len(args)>1 and args[1]=='compiler':args+=['--cc',CC]
  p=subprocess.run(args,capture_output=True,timeout=timeout,env=env)
  assert p.returncode==code,(args,p.returncode,p.stdout[:500],p.stderr[:2000],code)
  count+=1;return p
 def check(exe,d,name,cap,result,code=0,env=None):
  p=run([exe,d,name,str(cap)],code,env,timeout=5)
  assert p.stdout==result,(name,cap,p.stdout[:100],result[:100]);return p
 if BASE:
  assert b'unknown function read_entry_bounded' in run([BASE,'compiler','check',raw],1).stderr
 rng=random.Random(0x621)
 for mode,tag,inc in [((),'ordinary',False),(('--callables',),'typed',False),(('--edition','graph-v1'),'graph',False),((),'ordinary-inc',True),(('--edition','graph-v1'),'graph-inc',True)]:
  d=root/(tag+'-data');d.mkdir()
  opts=['--incremental-dir',root/(tag+'-cache')] if inc else []
  exe=root/(tag+'-env');build=[P,'compiler',*mode,'build',app,'-o',exe,*opts];run(build)
  if inc:assert not json.loads(run(build).stdout.splitlines()[0])['compiled']
  for size in (0,4,256,4096,65536,1048572):
   body=bytes(rng.randrange(256)for _ in range(size));path=d/'packet';data=struct.pack('<I',len(body))+body;path.write_bytes(data)
   check(exe,d,'packet',len(data),body);check(exe,d,'packet',len(data)-1,b'',2)
  (d/'packet').write_bytes(b'x');check(exe,d,'packet',1,b'',3)
  (d/'packet').write_bytes(struct.pack('<I',20)+b'x');check(exe,d,'packet',5,b'',3)
  exe=root/(tag+'-raw')
  opts=['--incremental-dir',root/(tag+'-raw-cache')] if inc else []
  run([P,'compiler',*mode,'build',raw,'-o',exe,*opts])
  (d/'empty').touch();check(exe,d,'empty',0,b'')
  (d/'one').write_bytes(b'x');check(exe,d,'one',0,b'',2)
  check(exe,d,'one',-1,b'',2);check(exe,d,'one',67108865,b'',2)
  (d/'link').symlink_to(d/'one');check(exe,d,'link',50,b'',2)
  (d/'folder').mkdir();check(exe,d,'folder',50,b'',2)
  os.mkfifo(d/'pipe');check(exe,d,'pipe',50,b'',2)
  (root/(tag+'-dirlink')).symlink_to(d);check(exe,root/(tag+'-dirlink'),'one',50,b'',2)
  check(exe,str(d)+'/../'+d.name,'one',50,b'',2);check(exe,d,'missing',50,b'',2)
  rawname=b'raw-\xff';fd=os.open(os.fsencode(d)+b'/'+rawname,os.O_CREAT|os.O_WRONLY,0o600);os.write(fd,b'\x00\xff');os.close(fd);check(exe,d,rawname,2,b'\x00\xff')
  print(tag,'actual envelope and raw checks PASS',flush=True)
 # Native link wrappers deterministically cause growth/shrink/errors after fstat.
 generated=root/'generated.c';generated.write_bytes(run([P,'compiler','emit-c',raw]).stdout)
 inject=root/'inject.c';inject.write_text(WRAP)
 lib=P.parent.parent/'lib'
 for flags,label in [([], 'ordinary'),(['-DPORTAL_COPY_VALUES'], 'copy'),(['-DLT_TRACK'],'tracked')]:
  exe=root/('wrapped-'+label);run([CC,'-std=c11','-O2',*flags,'-I',lib,generated,inject,'-Wl,--wrap=read,--wrap=close','-o',exe])
  for case,cap,code,want in [('grow',4,2,b''),('grow',5,0,b'abcdZ'),('shrink',4,0,b'a'),('readerr',4,2,b''),('closeerr',4,2,b'')]:
   p=root/'fixture';p.write_bytes(b'abcd');env=dict(os.environ,PORTAL_FIXTURE_TARGET=str(p),PORTAL_FIXTURE_MODE=case);result=check(exe,root,p.name,cap,want,code,env)
   if code==2:assert b'input' in result.stderr
 print('actual growth/shrink/read/close controls passed normal/copy/tracked',flush=True)
 r=json.loads(run([P,'compiler','effects',raw]).stdout);assert set(r['effects'])=={'arguments','stdio','file_read'}
 api=json.loads(run([P,'api','--builtin','--format','json','read_entry_bounded']).stdout);assert api['matches'][0]['effect_categories']==['file_read']
 worker=root/'worker.portal';worker.write_text('fn job(x:i64)->i64{let r:result<str>=read_entry_bounded(".","unused",3);if is_ok(r){return len(value(r));}return x;} fn main()->i64{let v:vec<i64>=vec_new<i64>();push(v,1);let w:vec<i64>=parallel_map(v,job,1);return get(w,0);}')
 for mode in ((),('--callables',),('--edition','graph-v1')):
  assert b'forbidden effect' in run([P,'compiler',*mode,'check',worker],1).stderr
 denied=root/'denied';assert b'file_read' in run([P,'compiler','build',raw,'-o',denied,'--allow-effects','arguments,stdio'],1).stderr and not denied.exists()
 run([P,'compiler','build',raw,'-o',root/'allowed','--allow-effects','arguments,stdio,file_read'])
 read_worker=root/'read-worker.portal';read_worker.write_text('fn job(x:str)->i64{let r:result<str>=read_entry_bounded(".",x,3);if is_ok(r){return len(value(r));}return 0;} fn main()->i64{let v:vec<str>=vec_new<str>();push(v,"unused");let w:vec<i64>=parallel_read_map(v,job,1);return get(w,0);}')
 for mode in ((),('--callables',),('--edition','graph-v1')):
  assert b'forbidden effect' in run([P,'compiler',*mode,'check',read_worker],1).stderr
 policy=root/'policy.portal';policy.write_text('fn policy(a:i64,b:i64,c:i64)->i64{let r:result<str>=read_entry_bounded(".","unused",3);if is_ok(r){return len(value(r));}return a;}')
 refusal=run([P,'compiler','build-policy',policy,'-o',root/'policy.so'],1)
 assert b'forbidden effect' in refusal.stderr or b'namespace operations unavailable' in refusal.stderr
 if BASE:
  old=root/'old.portal';old.write_text('fn main()->i64{let p:result<i64>=directory_create(".","fixture");if is_ok(p){return 0;}return 1;}')
  for mode in ((),('--callables',),('--edition','graph-v1')):
   assert run([P,'compiler',*mode,'emit-c',old]).stdout==run([BASE,'compiler',*mode,'emit-c',old]).stdout
 print(json.dumps(dict(nativeModes=5,checks=count)),flush=True)
