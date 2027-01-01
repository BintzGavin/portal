"""Local width value composition: frozen telemetry oracles, arena calibration and unchanged external boundaries."""
import argparse,pathlib,subprocess,tempfile,hashlib,json,os
p=argparse.ArgumentParser();p.add_argument('candidate',type=pathlib.Path);p.add_argument('--baseline',type=pathlib.Path,required=True);p.add_argument('--cc',required=True);p.add_argument('--sanitize',action='store_true');a=p.parse_args()
P=a.candidate.resolve();B=a.baseline.resolve();R=pathlib.Path(__file__).resolve().parents[1];L=P.parent.parent/'lib';cc=a.cc;F=R/'qa/width-values-frozen';m=json.loads((F/'manifest.json').read_text())
assert {x.name for x in F.iterdir()}=={x['path']for x in m}|{'manifest.json'}
for row in m:assert hashlib.sha256((F/row['path']).read_bytes()).hexdigest()==row['sha256'],row
cases=json.loads((F/'oracles.json').read_text());modes=((),('--callables',),('--edition','graph-v1'))
def run(args,code=0,env=None):
 r=subprocess.run(list(map(str,args)),capture_output=True,timeout=120,env=env);assert r.returncode==code,(args,r.returncode,r.stdout[-2000:],r.stderr[-2000:]);return r
def cli(p,m,op,s,*args,code=0):return run([p,'compiler',*m,op,s,'--cc',cc,*args],code)
with tempfile.TemporaryDirectory(prefix='width-values-native-')as td:
 w=pathlib.Path(td);exe=w/'out'
 for mode in modes:
  s=F/'telemetry.portal';bad=cli(B,mode,'check',s,code=1);assert b'array element must be a scalar' in bad.stderr;cli(P,mode,'build',s,'-o',exe)
  for case in cases:
   r=run([exe,F/case['file']],0 if case['valid']else 2)
   if case['valid']:assert json.loads(r.stdout)==case['expected'],(case['file'],r.stdout[:200])
   else:assert b'JSON byte 'in r.stdout and b' at $'in r.stdout,(case,r.stdout)
  s=F/'calibration.portal';bad=cli(B,mode,'check',s,code=1);assert b'optional payload must be a scalar' in bad.stderr;cli(P,mode,'build',s,'-o',exe);assert run([exe]).stdout==b'calibrated'
  print('frozen telemetry',mode,len(cases),'exact JSON/negative oracles; local float calibration 100 iterations PASS',flush=True)
  # Each width can use local optional/frozen payloads; all integer widths use JSON exact tokens.
  for t,val,token in [('u8','255u8','255'),('u16','65535u16','65535'),('u32','4294967295u32','4294967295'),('u64','18446744073709551615u64','18446744073709551615'),('i8','-128i8','-128'),('i16','-32768i16','-32768'),('i32','-2147483648i32','-2147483648')]:
   f=w/'scalar.portal';f.write_text(f'fn main()->i64{{let a:{t}?=present<{t}>({val});if value(field_value<{t}>(a))!={val}||!is_null<{t}>(null_field<{t}>())||!is_missing<{t}>(missing<{t}>()){{return 1;}}let v:vec<{t}>=vec_new<{t}>();push(v,{val});let f:{t}[]=value(freeze<{t}>(v));if value(item_at<{t}>(f,0))!={val}{{return 2;}}let g:{t}[]=value(json_decode<{t}[]>("[{token}]"));if value(item_at<{t}>(g,0))!={val}{{return 3;}}if value(field_value<{t}>(value(json_decode<{t}?>("{token}"))))!={val}{{return 4;}}if !is_null<{t}>(value(json_decode<{t}?>("null"))){{return 5;}}print(value(json_encode<{t}[]>(g)));return 0;}}')
   cli(P,mode,'build',f,'-o',exe);assert run([exe]).stdout==f'[{token}]'.encode()
  print('seven integer width optional/frozen/JSON controls',mode,flush=True)
  # The ordinary legacy representation and source output are unchanged.
  f=w/'legacy.portal';f.write_text('record R{v:i64[];q:i64?;}fn main()->i64{let r:R=value(json_decode<R>("{\\"v\\":[1,2],\\"q\\":null}"));print(value(json_encode<R>(r)));return 0;}')
  assert cli(P,mode,'emit-c',f).stdout==cli(B,mode,'emit-c',f).stdout;cli(P,mode,'build',f,'-o',exe);assert run([exe]).stdout==b'{"v":[1,2],"q":null}'
  print('legacy optional/frozen typed JSON C/native exact',mode,flush=True)
  # The width must remain visible underneath a materialized backing str or nested nominal record.
  negatives=[
   ('f32-array-worker','fn work(x:f32[])->i64{return count_of<f32>(x);}fn main()->i64{let v:vec<f32[]>=vec_new<f32[]>();let r:vec<i64>=parallel_map(v,work,2);return 0;}','prototype excludes fixed-width named-worker'),
   ('f32-optional-worker','fn work(x:f32?)->i64{return 0;}fn main()->i64{let v:vec<f32?>=vec_new<f32?>();let r:vec<i64>=parallel_map(v,work,2);return 0;}','prototype excludes fixed-width named-worker'),
   ('f32-record-array-worker','record X{v:f32[];}fn work(x:X)->i64{return count_of<f32>(x.v);}fn main()->i64{let v:vec<X>=vec_new<X>();let r:vec<i64>=parallel_map(v,work,2);return 0;}','prototype excludes fixed-width named-worker'),
   ('worker-array','fn work(x:u16[])->i64{return count_of<u16>(x);}fn main()->i64{let v:vec<u16[]>=vec_new<u16[]>();let r:vec<i64>=parallel_map(v,work,2);return 0;}','prototype excludes fixed-width named-worker'),
   ('worker-record','record X{v:u64[];}fn work(x:X)->i64{return count_of<u64>(x.v);}fn main()->i64{let v:vec<X>=vec_new<X>();let r:vec<i64>=parallel_map(v,work,2);return 0;}','prototype excludes fixed-width named-worker'),
   ('worker-result','fn work(x:i64)->u16?{return present<u16>(5u16);}fn main()->i64{let v:vec<i64>=vec_new<i64>();let r:vec<u16?>=parallel_map(v,work,2);return 0;}','prototype excludes fixed-width named-worker'),
   ('worker-context','record X{v:u64[];}fn work(i:i64,x:X)->result<i64>{return ok<i64>(i);}fn main()->i64{let v:vec<u64>=vec_new<u64>();let out:vec<i64>=vec_new<i64>();let r:result<i64>=parallel_try_map(1,work,2,0,out,X(value(freeze<u64>(v))));return 0;}','prototype excludes fixed-width named-worker'),
   ('result-vec-record','record X{v:u64[];}fn make()->result<vec<X>>{let v:vec<X>=vec_new<X>();return ok<vec<X>>(v);}fn main()->i64{return 0;}','prototype excludes fixed-width vector ownership results'),
   ('ffi-optional','extern "local" fn probe(x:u16?)->result<u16>;fn main()->i64{return 0;}','optional values have no native ABI'),
   ('ffi-array','extern "local" fn probe(x:u16[])->result<u16>;fn main()->i64{return 0;}','arrays have no native ABI')]
  for name,src,why in negatives:
   f=w/(name+'.portal');f.write_text(src);r=cli(P,mode,'check',f,code=1);assert why.encode()in r.stderr,(name,mode,r.stderr)
  print('width wrapper FFI/worker/ownership rejection',mode,len(negatives),flush=True)
 for mode in modes[1:]:
  for name,src in [('capture','fn main()->i64{let v:vec<u16>=vec_new<u16>();let a:u16[]=value(freeze<u16>(v));let f:fn()->i64=lambda(a)()->i64{return count_of<u16>(a);};return f();}'),('signature','fn main()->i64{let f:fn(u16?)->i64=lambda()(x:u16?)->i64{return 0;};return 0;}'),('record-signature','record R{values:u64[];}fn main()->i64{let f:fn(R)->i64=lambda()(x:R)->i64{return 0;};return 0;}')]:
   f=w/(name+'.portal');f.write_text(src);r=cli(P,mode,'check',f,code=1);assert b'prototype excludes fixed-width callable' in r.stderr,(name,mode,r.stderr)
 print('typed and graph wrapper callable boundaries pass',flush=True)
 # Actual tracked native graph controls, including >16 KiB nested publishing and late failure.
 mode=('--edition','graph-v1')
 for name,inputs in [('telemetry',[(F/'large-frame.json',0),(F/'large-late-invalid.json',2)]),('calibration',[(None,0)])]:
  c=w/(name+'.c');c.write_bytes(cli(P,mode,'emit-c',F/(name+'.portal')).stdout)
  opts=['-fsanitize=address,undefined','-fno-sanitize-recover=undefined']if a.sanitize else[]
  run([cc,'-std=c11','-D_GNU_SOURCE','-DLT_TRACK','-O1','-g',*opts,'-I',L,c,'-o',exe,'-lm','-pthread'])
  for f,code in inputs:
   r=run([exe,*([f]if f else[])],code,env={**os.environ,'ASAN_OPTIONS':'detect_leaks=0'});assert b'tracked blocks=0 readers=0' in r.stderr,(name,r.stderr)
   print('tracked',name,f.name if f else'calibration',r.stderr.decode().strip(),'sanitizer',a.sanitize,flush=True)
