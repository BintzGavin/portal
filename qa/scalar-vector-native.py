"""Native scalar vector ownership, exact independently frozen fixtures."""
from pathlib import Path
import argparse,subprocess,tempfile,hashlib,json,os
p=argparse.ArgumentParser();p.add_argument('candidate',type=Path);p.add_argument('--baseline',type=Path,required=True);p.add_argument('--cc',required=True);p.add_argument('--skip-sanitizer',action='store_true',help='native compiler sanitizer libraries unavailable; still run LT_TRACK');a=p.parse_args()
P=a.candidate.resolve();B=a.baseline.resolve();CC=a.cc;lib=P.parent.parent/'lib';R=Path(__file__).resolve().parents[1]
modes=((),('--callables',),('--edition','graph-v1'))
def run(cmd,code=0,env=None):
 r=subprocess.run(list(map(str,cmd)),capture_output=True,timeout=120,env=env);assert r.returncode==code,(cmd,r.returncode,r.stdout[-1200:],r.stderr[-1200:]);return r
def cli(p,mode,op,s,*args,code=0):return run([p,'compiler',*mode,op,s,'--cc',CC,*args],code)
with tempfile.TemporaryDirectory(prefix='scalar-vector-native-')as td:
 w=Path(td);exe=w/'out'
 def build(mode,s,want=b''):
  cli(P,mode,'build',s,'-o',exe);r=run([exe]);assert r.stdout==want,r
 for name,want,digest in [('packet',b'65535','8731612519346028e7abfa80fe41237b20df653d379400d5effa4b9f179b660d'),('jobs',b'ready','884583218b0c17702ae156945b2a9c836120c23d6b6ece13f862cfce614297b5')]:
  d=R/'qa/scalar-vector-frozen'/name;assert hashlib.sha256(b''.join(x.name.encode()+b'\0'+x.read_bytes()+b'\0'for x in sorted(d.iterdir()))).hexdigest()==digest
  for mode in modes:
   cli(B,mode,'check',d/'held.portal',code=1);build(mode,d/'held.portal',want)
  print('frozen',name,'all three modes: baseline rejects; candidate native exact',want,flush=True)
 scalar=w/'scalar.portal'
 for ty,v in [('u8','255u8'),('u16','65535u16'),('u32','4294967295u32'),('u64','18446744073709551615u64'),('i8','-128i8'),('i16','-32768i16'),('i32','-2147483648i32'),('f32','-1.25f32')]:
  scalar.write_text(f'fn make(n:i64)->result<vec<{ty}>>{{arena{{let v:vec<{ty}>=vec_filled<{ty}>(n,{v})?;return ok<vec<{ty}>>(v);}}}}fn main()->i64{{let v:vec<{ty}>=value(make(2));if length(v)!=2||get(v,1)!={v}||is_ok(try_get(v,2))||is_ok(try_get(v,-1))||is_ok(make(-1)){{return 1;}}return 0;}}')
  for mode in modes:build(mode,scalar)
  print('scalar',ty,'3 native modes pass',flush=True)
 held=w/'held.portal'
 held.write_text('''enum State{Wait;Ready;Done;}
fn make(n:i64)->result<vec<u16>>{arena{arena{let v:vec<u16>=vec_filled<u16>(n,65535u16)?;return ok<vec<u16>>(v);}}}
fn plan(n:i64)->result<vec<State>>{arena{let v:vec<State>=vec_filled<State>(n,State::Ready)?;return ok<vec<State>>(v);}}
fn fp(n:i64)->result<vec<f32>>{arena{let v:vec<f32>=vec_filled<f32>(n,-1.25f32)?;return ok<vec<f32>>(v);}}
fn main()->i64{if is_ok(make(9223372036854775807))||is_ok(fp(9223372036854775807)){return 1;}var i:i64=0;while i<100{arena{let r:result<vec<u16>>=make(3);let v:vec<u16>=value(r);let alias:vec<u16>=value(r);if !same_vec(v,alias){return 2;}set(alias,2,7u16);if get(v,2)!=7u16{return 3;}let n:vec<State>=value(plan(3));if get(n,0)!=State::Ready{return 4;}let z:vec<State>=value(plan(0));if length(z)!=0||is_ok(plan(-1)){return 5;}let f:vec<f32>=value(fp(3));if get(f,2)!=-1.25f32{return 6;}}i=i+1;}print("held");return 0;}''')
 for mode in modes:
  build(mode,held,b'held')
  c=w/'held.c';c.write_bytes(cli(P,mode,'emit-c',held).stdout)
  run([CC,'-std=c11','-D_GNU_SOURCE','-DLT_TRACK','-O2','-I',lib,c,'-o',exe,'-lm','-pthread'])
  r=run([exe]);assert r.stdout==b'held'and b'tracked blocks=0 readers=0'in r.stderr,r
  print('arena identity/overflow/error',mode,r.stderr.decode().strip(),flush=True)
  # Runtime sanitization in one native mode per compiler, with tracked ownership.
  if mode==('--edition','graph-v1') and not a.skip_sanitizer:
   run([CC,'-std=c11','-D_GNU_SOURCE','-DLT_TRACK','-O1','-g','-fsanitize=address,undefined','-fno-sanitize-recover=undefined','-I',lib,c,'-o',exe,'-lm','-pthread'])
   r=run([exe],env={**os.environ,'ASAN_OPTIONS':'detect_leaks=0'});assert r.stdout==b'held'and b'tracked blocks=0 readers=0'in r.stderr,r
   print('ASan/UBSan graph PASS (LSan disabled: environment ptrace; LT_TRACK zero)',flush=True)
 legacy=w/'legacy.portal';legacy.write_text('fn f()->result<vec<i64>>{arena{let v:vec<i64>=vec_filled<i64>(2,42)?;return ok<vec<i64>>(v);}}fn main()->i64{let x:vec<i64>=value(f());print_i64(get(x,1));return 0;}')
 for mode in modes:
  assert cli(P,mode,'emit-c',legacy).stdout==cli(B,mode,'emit-c',legacy).stdout;build(mode,legacy,b'42')
 print('legacy result<vec<i64>> C bytes/native exact all three modes',flush=True)
 for name,src in [
 ('nested','record Inner{stamp:u64;}record Outer{inner:Inner;}fn f()->result<vec<Outer>>{let v:vec<Outer>=vec_new<Outer>();return ok<vec<Outer>>(v);}fn main()->i64{return 0;}'),
 ('resource','fn f()->result<vec<buffer>>{let v:vec<buffer>=vec_new<buffer>();return ok<vec<buffer>>(v);}fn main()->i64{return 0;}'),
 ('nominal','enum A{X;Y;}enum B{X;Y;}fn main()->i64{let v:vec<A>=value(vec_filled<A>(2,B::X));return 0;}')]:
  f=w/(name+'.portal');f.write_text(src)
  for mode in modes:cli(P,mode,'check',f,code=1)
 bad=w/'callback.portal';bad.write_text('fn main()->i64{let f:fn(u16)->u16=lambda()(v:u16)->u16{return v;};return 0;}');cli(P,('--callables',),'check',bad,code=1)
 print('unsupported nested/resource/nominal/width callable boundaries PASS',flush=True)
