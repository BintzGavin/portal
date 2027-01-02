"""Native alias/lifetime/shadow/type/effect/overflow and unchanged vec/array contracts."""
import argparse,pathlib,subprocess,tempfile,json,hashlib
p=argparse.ArgumentParser();p.add_argument('--stock',type=pathlib.Path,required=True);p.add_argument('--portal',type=pathlib.Path,required=True);p.add_argument('--cc',default='gcc');p.add_argument('--out',type=pathlib.Path);a=p.parse_args()
stock=a.stock.resolve();portal=a.portal.resolve();src=pathlib.Path(__file__).resolve().parent;rows=[]
def sha(b):return hashlib.sha256(b).hexdigest()
def run(cmd,want=0):
 z=subprocess.run([str(x)for x in cmd],capture_output=True,timeout=90);assert z.returncode==want,(cmd,z.returncode,z.stdout[:140],z.stderr[:1000]);return z
def build(p,mode,s,e):
 run([p,'compiler',*mode,'build',s,'--source-root',s.parent,'--cc',a.cc,'-o',e])
with tempfile.TemporaryDirectory(prefix='portal-extend-qa-')as d:
 root=pathlib.Path(d);main=root/'main.portal';mod=root/'lib.portal';user=root/'user.portal';exe=root/'program'
 mod.write_text('pub fn append(d:vec<i64>,s:vec<i64>)->result<i64>{return try_extend(d,s);}')
 user.write_text('pub fn try_extend(a:vec<i64>,b:vec<i64>)->result<i64>{return ok<i64>(77);}')
 # All three dispatch names are different: local user, imported user, and imported builtin.
 shadow='''use "lib.portal" as lib;use "user.portal" as user;
 fn try_extend(d:vec<i64>,s:vec<i64>)->result<i64>{return ok<i64>(99);}
 fn main()->i64{let a:vec<i64>=vec_new<i64>();let b:vec<i64>=vec_new<i64>();push(b,42);
 if value(try_extend(a,b))!=99||value(user::try_extend(a,b))!=77||length(a)!=0{return 1;}
 if value(lib::append(a,b))!=1||length(a)!=1||get(a,0)!=42{return 2;}print("OK");return 0;}'''
 negatives={
 'arity':('fn main()->i64{let a:vec<i64>=vec_new<i64>();let r:result<i64>=try_extend(a);return 0;}','wrong argument count'),
 'nonvector':('fn main()->i64{let r:result<i64>=try_extend(1,2);return 0;}','expected vector'),
 'different-width':('fn main()->i64{let a:vec<u16>=vec_new<u16>();let b:vec<u32>=vec_new<u32>();let r:result<i64>=try_extend(a,b);return 0;}','expected vec<u16>'),
 'legacy-mix':('fn main()->i64{let a:vec_i64=vec_i64();let b:vec<i64>=vec_new<i64>();let r:result<i64>=try_extend(a,b);return 0;}','expected vec_i64'),
 'optional-record':('record Item{x:u16?;}fn main()->i64{let a:vec<Item>=vec_new<Item>();let b:vec<Item>=vec_new<Item>();let r:result<i64>=try_extend(a,b);return 0;}','try_extend: expected plain'),
 'worker':('fn work(n:i64)->i64{let a:vec<i64>=vec_new<i64>();let b:vec<i64>=vec_new<i64>();let r:result<i64>=try_extend(a,b);return n;}fn main()->i64{let v:vec<i64>=vec_new<i64>();let x:vec<i64>=parallel_map(v,work,1);return 0;}','forbidden effect'),
 }
 parity={
 'legacy': 'fn main()->i64{let x:vec_i64=vec_i64();push_i64(x,4);push_i64(x,9);if !is_ok(try_insert(x,1,7)){return 1;}vec_swap(x,0,2);if value(try_remove(x,1))!=7{return 2;}print_i64(get_i64(x,0));return 0;}',
 'reuse': 'fn main()->i64{let x:vec<str>=vec_reuse<str>();push(x,"a");push(x,"b");let t:str=get(x,0);set(x,0,"c");if !eq(t,"a"){return 2;}print(value(try_pop(x)));return 0;}',
 'frozen': 'fn main()->i64{let a:vec<u16>=value(vec_filled<u16>(3,2u16));let packed:u16[]=value(freeze<u16>(a));let b:vec<u16>=vec_new<u16>();let n:i64=append_all<u16>(b,packed);if n!=3||get(b,1)!=2u16{return 2;}print("OK");return 0;}',
 'payload': 'enum E{Idle;Text(str);}fn main()->i64{let v:vec<E>=vec_new<E>();push(v,E::Text("old"));if !is_ok(try_insert(v,1,E::Idle)){return 1;}let e:E=value(try_remove(v,0));match e{E::Idle{return 2;}E::Text(t){print(t);return 0;}}}'
 }
 for label,mode in [('ordinary',[]),('typed',['--callables']),('graph',['--edition','graph-v1'])]:
  build(portal,mode,src/'controls.portal',exe);assert run([exe]).stdout==b'OK'
  main.write_text(shadow);build(portal,mode,main,exe);assert run([exe]).stdout==b'OK'
  for name,(text,why) in negatives.items():
   main.write_text(text);z=run([portal,'compiler',*mode,'check',main,'--cc',a.cc],1)
   assert why.encode()in z.stderr,(label,name,z.stderr)
  for name,text in parity.items():
   main.write_text(text);args=['compiler',*mode,'emit-c',main,'--source-root',root,'--cc',a.cc]
   old=run([stock,*args]).stdout;new=run([portal,*args]).stdout
   assert old==new,(label,name)
   rows.append({'mode':label,'case':name,'old_generated_c_sha256':sha(old)})
  main.write_text('fn merge(a:vec<i64>,b:vec<i64>)->result<i64>{return try_extend(a,b);}fn main()->i64{let a:vec<i64>=vec_new<i64>();let b:vec<i64>=vec_new<i64>();let r:result<i64>=merge(a,b);return 0;}')
  report=root/'effect.json'
  if report.exists():report.unlink()
  run([portal,'compiler',*mode,'emit-c',main,'--source-root',root,'--effects-report-out',report,'--cc',a.cc])
  j=json.loads(report.read_text());assert 'try_extend' in json.dumps(j) and 'mutable_collection'in json.dumps(j)
  rows.append({'mode':label,'controls':'PASS','negatives':len(negatives),'imported_and_local_shadow':'PASS','effect':'mutable_collection'})
  print(label,'alias, lifetime, reusable cells, payload enums, generic, shadow, negatives and 4 old C parity controls',flush=True)
 # A native C harness for representational overflow before mutation, stack-backed and alias growth.
 c=root/'gen.c';c.write_bytes(run([portal,'compiler','emit-c',src/'kernel-candidate.portal','--cc',a.cc]).stdout)
 run([a.cc,'-O2','-std=gnu11','-DLT_TRACK','-I',portal.parent.parent/'lib','-DPROGRAM="'+str(c)+'"',src/'overflow.c','-o',exe])
 z=run([exe]);assert b'tracked blocks=0 readers=0' in z.stderr
 # Independently tracked real vector ownership controls in generated C.
 c.write_bytes(run([portal,'compiler','--edition','graph-v1','emit-c',src/'controls.portal','--cc',a.cc]).stdout)
 run([a.cc,'-O2','-std=gnu11','-DLT_TRACK','-I',portal.parent.parent/'lib',c,'-o',exe,'-lm','-pthread'])
 z=run([exe]);assert z.stdout==b'OK' and b'tracked blocks=0 readers=0'in z.stderr
 rows.append({'native_overflow_stack_alias':'PASS','tracked_owner_controls':True,'tracked_stdout':z.stdout.decode(),'tracked_stderr':z.stderr.decode()})
 # Ordinary and graph incremental builds: actual preceding omission/refusal then native compiled/reused source.
 main.write_text('use "lib.portal" as lib;fn main()->i64{let a:vec<i64>=vec_new<i64>();let b:vec<i64>=vec_new<i64>();push(b,42);if !is_ok(lib::append(a,b)){return 1;}print_i64(get(a,0));return 0;}')
 for m in ([],['--edition','graph-v1']):
  cache=root/('ordinary'if not m else'graph');reports=[]
  for _ in range(2):
   z=run([portal,'compiler',*m,'build',main,'--source-root',root,'--incremental-dir',cache,'--cc',a.cc,'-o',exe])
   j=json.loads(z.stdout.splitlines()[0]);reports.append(len(j['compiled']))
   assert run([exe]).stdout==b'42'
  assert reports[0]>0 and reports[1]==0
  rows.append({'mode':m or['ordinary'],'incremental_compiled':reports,'native_exact':'42'})
 print('native C overflow/scratch/alias, tracked owners, incremental builds PASS',flush=True)
if a.out:a.out.write_text(json.dumps({'compiler':subprocess.check_output([a.cc,'--version'],text=True).splitlines()[0],'cases':rows},indent=2)+'\n')
