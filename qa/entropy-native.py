"""Native Linux entropy: executable spool claims, exact bytes, fail-closed syscall controls."""
import argparse,pathlib,subprocess,tempfile,json,re
p=argparse.ArgumentParser();p.add_argument('portal',nargs='?',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]/'kit/compiler/bundle/bin/portal');p.add_argument('--cc',default='gcc');p.add_argument('--baseline',type=pathlib.Path);a=p.parse_args()
P=a.portal.resolve();base=a.baseline.resolve() if a.baseline else None
SPOOL='// Register a fresh opaque job identifier without replacing an existing entry.\nfn claim(parent:str)->result<str>{\n arena {\n  let raw:str=random_bytes(16)?;\n  let id:str=hex_encode(raw);\n  let created:i64=directory_create(parent,id)?;\n  return ok<str>(id);\n }\n}\nfn main()->i64{\n if argc()!=2{return 1;}\n let fresh:result<str>=claim(arg(1));\n if !is_ok(fresh){eprint(error(fresh));return 2;}\n print(value(fresh));return 0;\n}\n'
BYTES='fn generate(n:i64)->result<str>{arena{return random_bytes(n);}}\nfn main()->i64{\n let n:result<i64>=parse_i64(arg(1));\n if !is_ok(n){return 1;}\n let data:result<str>=generate(value(n));\n if !is_ok(data){eprint(error(data));return 2;}\n print(value(data));return 0;\n}\n'
FAULT='#include "runtime.h"\n#include "entropy_runtime.h"\n#include <assert.h>\nstatic int mode, calls;\nssize_t __wrap_getrandom(void *p,size_t n,unsigned flags){\n assert(flags==GRND_NONBLOCK);calls++;\n if(mode==1&&calls==1){errno=EINTR;return -1;}\n if(mode==2&&calls==2){errno=EAGAIN;return -1;}\n if(mode==3){errno=ENOSYS;return -1;}\n if(mode==4)return 0;\n if(mode==5){errno=EPERM;return -1;}\n size_t count=n>3?3:n;memset(p,0xa5,count);return count;\n}\nint main(){\n lt_thread_init(); S out=lt_s("unchanged",9),error={0};\n assert(!lt_random_bytes(-1,&out,&error)&&calls==0&&out.n==9);\n assert(!lt_random_bytes(1048577,&out,&error)&&calls==0&&out.n==9);\n assert(lt_random_bytes(0,&out,&error)&&calls==0&&out.n==0);\n Region child;lt_arena_begin(&child);\n mode=1;assert(lt_random_bytes(8,&out,&error)&&calls==4&&out.n==8);\n for(size_t i=0;i<out.n;i++)assert(out.p[i]==0xa5);\n S saved=lt_copy_in(&lt_root,out);\n lt_arena_end(&child);assert(saved.n==8&&saved.p[7]==0xa5);\n for(mode=2;mode<=5;mode++){\n  calls=0;out=lt_s("unchanged",9);size_t before=lt_blocks;\n  assert(!lt_random_bytes(8,&out,&error)&&out.n==9&&lt_blocks==before);\n  assert(error.n==19&&!memcmp(error.p,"entropy unavailable",19));\n }\n lt_arena_end(&lt_root);lt_memory_audit();return 0;\n}\n'
count=0
def run(args,code=0):
 global count
 r=subprocess.run([str(x) for x in args],capture_output=True,timeout=120)
 assert r.returncode==code,(args,r.returncode,r.stderr[:500])
 count+=1;return r
with tempfile.TemporaryDirectory(prefix='portal-entropy-') as t:
 w=pathlib.Path(t);work=w/'spool';work.mkdir();src=w
 (src/'spool.portal').write_text(SPOOL);(src/'bytes.portal').write_text(BYTES)
 control=w/'fault.c';control.write_text(FAULT)
 lib=P.parent.parent/'lib';exe=w/'fault'
 run([a.cc,'-std=c11','-O2','-DLT_TRACK','-I'+str(lib),control,'-Wl,--wrap=getrandom','-o',exe,'-lm'])
 assert b'tracked blocks=0 readers=0' in run([exe]).stderr
 for tag,flags in [('ordinary',[]),('typed',['--callables']),('graph',['--edition','graph-v1']),('ordinary-incremental',[]),('graph-incremental',['--edition','graph-v1'])]:
  opt=['--incremental-dir',w/(tag+'-cache')] if 'incremental' in tag else []
  spool=w/(tag+'-spool');data=w/(tag+'-data')
  for f,exe in [(src/'spool.portal',spool),(src/'bytes.portal',data)]:
   cache=['--incremental-dir',w/(tag+'-'+f.stem+'-cache')] if opt else []
   args=[P,'compiler',*flags,'build',f,'--cc',a.cc,'-o',exe,*cache]
   run(args)
   if cache:assert not json.loads(run(args).stdout.splitlines()[0])['compiled']
  ids=set()
  for i in range(12):
   result=run([spool,work]).stdout;assert re.fullmatch(b'[a-f0-9]{32}',result)
   assert result not in ids;ids.add(result);assert (work/result.decode()).is_dir()
  for n in (0,1,3,255,256,257,65536,1048576):
   b=run([data,n]).stdout;assert len(b)==n
  for n in (-1,1048577,9223372036854775807):
   r=run([data,n],2);assert not r.stdout and r.stderr==b'invalid entropy count'
  print(tag,'spool existence, exact sizes, limit refusals and warm reuse if incremental PASS',flush=True)
 assert len(list(work.iterdir()))==60
 # Reject entropy from allowed-effect list, even through imported call.
 b=src/'bytes.portal'
 effect=json.loads(run([P,'compiler','effects',b]).stdout)
 assert set(effect['effects'])=={'arguments','entropy','stdio'}
 run([P,'compiler','check',b,'--allow-effects','arguments,stdio'],1)
 run([P,'compiler','check',b,'--allow-effects','arguments,stdio,entropy'])
 catalog=json.loads(run([P,'api','--builtin','random_bytes','--format','compact']).stdout)['matches'][0]
 assert catalog['parameters']==['i64'] and catalog['returns']=='result<str>' and catalog['effect_categories']==['entropy']
 worker=w/'worker.portal';worker.write_text('fn next(n:i64)->i64{let r:result<str>=random_bytes(n);if is_ok(r){return len(value(r));}return 0;}fn main()->i64{let v:vec<i64>=vec_new<i64>();push(v,1);let out:vec<i64>=parallel_map(v,next,1);return get(out,0);}')
 policy=w/'policy.portal';policy.write_text('fn policy(a:i64,b:i64,c:i64)->i64{let r:result<str>=random_bytes(a);if is_ok(r){return len(value(r));}return 0;}')
 shadow=w/'shadow.portal';shadow.write_text('fn random_bytes(n:i64)->str{return concat("local:",i64_text(n));}fn main()->i64{print(random_bytes(2));return 0;}')
 module=w/'mod.portal';module.write_text('pub fn fresh(n:i64)->result<str>{return random_bytes(n);}')
 imported=w/'imported.portal';imported.write_text('use "mod.portal" as m;fn random_bytes(n:i64)->str{return "local";}fn main()->i64{let r:result<str>=m::fresh(7);if !is_ok(r){return 2;}print(value(r));return 0;}')
 for flags in ([],['--callables'],['--edition','graph-v1']):
  assert b'forbidden effect' in run([P,'compiler',*flags,'check',worker],1).stderr
  exe=w/'shadow';run([P,'compiler',*flags,'build',shadow,'--cc',a.cc,'-o',exe]);assert run([exe]).stdout==b'local:2'
  assert json.loads(run([P,'compiler',*flags,'effects',shadow]).stdout)['effects']==['stdio']
  if base:
   args=['compiler',*flags,'emit-c',shadow]
   assert run([P,*args]).stdout==run([base,*args]).stdout
  exe=w/'imported';run([P,'compiler',*flags,'build',imported,'--source-root',w,'--cc',a.cc,'-o',exe]);assert len(run([exe]).stdout)==7
 assert b'forbidden effect random_bytes' in run([P,'compiler','build-policy',policy,'--cc',a.cc,'-o',w/'policy.so'],1).stderr
 if base:
  # Earlier native object and no link dependency; identical standalone executable.
  args=['compiler','build',shadow,'--cc',a.cc,'--incremental-dir',w/'legacy-cache','-o']
  old=w/'old';new=w/'new';run([base,*args,old]);r=run([P,*args,new]);print('legacy object cache',json.loads(r.stdout.splitlines()[0]),flush=True)
  assert old.read_bytes()==new.read_bytes()
  assert b'getrandom' not in run(['nm','-D',new]).stdout
print(count,'native/CLI controls PASS',flush=True)
