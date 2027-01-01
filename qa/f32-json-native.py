"""Exact independent finite binary32 JSON oracle, native scalar/profile/batch and compatibility."""
import argparse,pathlib,subprocess,tempfile,hashlib,json,os,sys
p=argparse.ArgumentParser();p.add_argument('candidate',type=pathlib.Path);p.add_argument('--baseline',type=pathlib.Path,required=True);p.add_argument('--cc',required=True);p.add_argument('--sanitize',action='store_true');a=p.parse_args()
P=a.candidate.resolve();B=a.baseline.resolve();R=pathlib.Path(__file__).resolve().parents[1];L=P.parent.parent/'lib';F=R/'qa/f32-json-frozen';cc=a.cc
m=json.loads((F/'manifest.json').read_text());assert {x.name for x in F.iterdir()}=={x['path']for x in m}|{'manifest.json'}
for row in m:assert hashlib.sha256((F/row['path']).read_bytes()).hexdigest()==row['sha256'],row
sys.path.insert(0,str(F));from oracle import encoded
cases=json.loads((F/'oracles.json').read_text());modes=((),('--callables',),('--edition','graph-v1'))
def run(args,code=0,env=None):
 r=subprocess.run(list(map(str,args)),capture_output=True,timeout=120,env=env);assert r.returncode==code,(args,r.returncode,r.stdout[-1500:],r.stderr[-1500:]);return r
def cli(p,m,op,s,*args,code=0):return run([p,'compiler',*m,op,s,'--cc',cc,*args],code)
with tempfile.TemporaryDirectory(prefix='f32-json-native-')as td:
 w=pathlib.Path(td);exe=w/'out'
 for mode in modes:
  for app in ('scalar','profile','batch'):
   s=F/(app+'.portal');r=cli(B,mode,'check',s,code=1);assert b'prototype excludes f32 JSON' in r.stderr;cli(P,mode,'build',s,'-o',exe)
   for case in (x for x in cases if x['app']==app):
    r=run([exe,F/case['file']],0 if case['valid']else 2)
    if case['valid']:assert encoded(app,r.stdout)==case['expected'],(case['file'],r.stdout[:200],case['expected'])
    else:assert b'JSON byte 'in r.stdout and b' at $'in r.stdout,(case,r.stdout)
  print('frozen binary32 scalar/profile/batch',mode,len(cases),'independent exact-bit/negative oracles PASS',flush=True)
  # Existing f64 and u64 JSON behavior, including scalar and optional/frozen representations.
  s=w/'legacy.portal';s.write_text('record M{a:f64[];x:u64?;}fn main()->i64{let r:M=value(json_decode<M>("{\\"a\\":[1.25,-0],\\"x\\":18446744073709551615}"));print(value(json_encode<M>(r)));return 0;}')
  assert cli(P,mode,'emit-c',s).stdout==cli(B,mode,'emit-c',s).stdout;cli(P,mode,'build',s,'-o',exe);r=run([exe]);assert json.loads(r.stdout)=={'a':[1.25,0],'x':18446744073709551615}
  print('legacy f64/u64 JSON generated C/native output exact',mode,flush=True)
  for name,src,why in [
   ('worker','record P{x:f32[];}fn work(x:P)->i64{return count_of<f32>(x.x);}fn main()->i64{let v:vec<P>=vec_new<P>();let r:vec<i64>=parallel_map(v,work,2);return 0;}','prototype excludes fixed-width named-worker'),
   ('worker-result','fn work(x:i64)->f32?{return present<f32>(1.0f32);}fn main()->i64{let v:vec<i64>=vec_new<i64>();let r:vec<f32?>=parallel_map(v,work,2);return 0;}','prototype excludes fixed-width named-worker'),
   ('ffi-optional','extern "local" fn probe(x:f32?)->result<f32>;fn main()->i64{return 0;}','optional values have no native ABI'),
   ('ffi-array','extern "local" fn probe(x:f32[])->result<f32>;fn main()->i64{return 0;}','arrays have no native ABI'),
   ('record-vector','record P{x:f32[];}fn get()->result<vec<P>>{let v:vec<P>=vec_new<P>();return ok<vec<P>>(v);}fn main()->i64{return 0;}','prototype excludes fixed-width vector ownership results')]:
   f=w/(name+'.portal');f.write_text(src);r=cli(P,mode,'check',f,code=1);assert why.encode()in r.stderr,(name,r.stderr)
  print('unchanged f32 worker/FFI/record-vector boundaries',mode,flush=True)
 for mode in modes[1:]:
  s=w/'closure.portal';s.write_text('record P{v:f32[];}fn main()->i64{let f:fn(P)->i64=lambda()(x:P)->i64{return 0;};return 0;}');r=cli(P,mode,'check',s,code=1);assert b'prototype excludes fixed-width callable' in r.stderr
 print('typed/graph callable width boundaries PASS',flush=True)
 # Native ownership tracking and GCC sanitizers on large nested packed publication, malformed late input and vector append.
 for app,names in [('profile',['profile-large.json','profile-bad-late.json']),('batch',['batch-good.json','batch-bad-late.json'])]:
  c=w/(app+'.c');c.write_bytes(cli(P,('--edition','graph-v1'),'emit-c',F/(app+'.portal')).stdout)
  opts=['-fsanitize=address,undefined','-fno-sanitize-recover=undefined']if a.sanitize else[]
  run([cc,'-std=c11','-D_GNU_SOURCE','-DLT_TRACK','-O1','-g',*opts,'-I',L,c,'-o',exe,'-lm','-pthread'])
  for name in names:
   case=next(x for x in cases if x['file']==name);r=run([exe,F/name],0 if case['valid']else 2,env={**os.environ,'ASAN_OPTIONS':'detect_leaks=0'})
   assert b'tracked blocks=0 readers=0' in r.stderr,(name,r.stderr)
   if case['valid']:assert encoded(app,r.stdout)==case['expected']
   print('tracked',name,r.stderr.decode().strip(),'sanitizer',a.sanitize,flush=True)
