"""Frozen independent integer JSON inputs, native exact outputs, and atomic late failure."""
import argparse,pathlib,subprocess,tempfile,hashlib,json,os
p=argparse.ArgumentParser();p.add_argument('candidate',type=pathlib.Path);p.add_argument('--baseline',type=pathlib.Path,required=True);p.add_argument('--cc',required=True);p.add_argument('--sanitize',action='store_true');a=p.parse_args()
P=a.candidate.resolve();B=a.baseline.resolve();R=pathlib.Path(__file__).resolve().parents[1];L=P.parent.parent/'lib';cc=a.cc;F=R/'qa/width-json-frozen'
m=json.loads((F/'manifest.json').read_text());assert {x.name for x in F.iterdir()}=={x['path']for x in m}|{'manifest.json'}
for row in m:assert hashlib.sha256((F/row['path']).read_bytes()).hexdigest()==row['sha256'],row
cases=json.loads((F/'oracles.json').read_text())
modes=((),('--callables',),('--edition','graph-v1'))
def run(args,code=0,env=None):
 r=subprocess.run(list(map(str,args)),capture_output=True,timeout=120,env=env);assert r.returncode==code,(args,r.returncode,r.stdout[-1500:],r.stderr[-1500:]);return r
def cli(p,m,op,s,*args,code=0):return run([p,'compiler',*m,op,s,'--cc',cc,*args],code)
with tempfile.TemporaryDirectory(prefix='width-json-native-')as td:
 w=pathlib.Path(td);ex=w/'out'
 for mode in modes:
  for app in ('envelope','batch'):
   src=F/(app+'.portal')
   z=cli(B,mode,'check',src,code=1);assert b'prototype excludes fixed-width JSON schemas' in z.stderr
   cli(P,mode,'build',src,'-o',ex)
   for case in (x for x in cases if x['application']==app):
    r=run([ex,F/case['file']],code=0 if case['valid']else 2)
    if case['valid']:
     assert json.loads(r.stdout)==case['expected'],(case,r.stdout)
    else:assert b'JSON byte ' in r.stdout and b' at $' in r.stdout,(case,r.stdout)
  print('frozen apps',mode,len(cases),'exact oracles/negative atomic append passed',flush=True)
  # Each direct scalar uses its unchanged ordinary native type and result path.
  for t,val,high,low in [('u8','255','256','-1'),('u16','65535','65536','-1'),('u32','4294967295','4294967296','-1'),('u64','18446744073709551615','18446744073709551616','-1'),('i8','-128','128','-129'),('i16','-32768','32768','-32769'),('i32','-2147483648','2147483648','-2147483649')]:
   # Two scalar reads plus a direct vector append/encoding with all-or-none.
   src=w/'scalar.portal';src.write_text(f'fn main()->i64{{let v:result<{t}>=json_decode<{t}>("{val}");if !is_ok(v){{return 1;}}'+f'let x:{t}=value(v);if x!={val}{t}{{return 2;}}if is_ok(json_decode<{t}>("{high}"))||is_ok(json_decode<{t}>("{low}"))||is_ok(json_decode<{t}>("1.0"))||is_ok(json_decode<{t}>("1e0")){{return 3;}}let a:vec<{t}>=vec_new<{t}>();push(a,x);if is_ok(json_append<{t}>("[0,{high}]",a))||length(a)!=1{{return 4;}}if !is_ok(json_append<{t}>("[0,{val}]",a))||length(a)!=3{{return 5;}}print(value(json_encode<{t}>(x)));print(":");print(value(json_encode_array<{t}>(a)));return 0;}}')
   cli(P,mode,'build',src,'-o',ex);r=run([ex]);assert r.stdout==f'{val}:[{val},0,{val}]'.encode(),(t,mode,r)
  print('direct scalar codecs',mode,'7 width types with exact scalar/vector output',flush=True)
  # Exact preexisting JSON C and output, no width request => no added helper.
  src=w/'legacy.portal';src.write_text('record Item{label:str;value:i64;active:bool;}fn main()->i64{let v:vec<Item>=vec_new<Item>();let n:i64=value(json_append<Item>("[{\\"label\\":\\"old\\",\\"value\\":42,\\"active\\":true}]",v));if n!=1{return 1;}print(value(json_encode_array<Item>(v)));return 0;}')
  assert cli(P,mode,'emit-c',src).stdout==cli(B,mode,'emit-c',src).stdout;cli(P,mode,'build',src,'-o',ex);assert run([ex]).stdout==b'[{"label":"old","value":42,"active":true}]'
  print('legacy JSON emitted C exact',mode,flush=True)
  for name,text in [('resource','fn main()->i64{let r:result<buffer>=json_decode<buffer>("null");return 0;}'),('mutable-map','fn main()->i64{let r:result<map<i64>>=json_decode<map<i64>>("{}");return 0;}'),('mutable-vector','fn main()->i64{let r:result<vec<i64>>=json_decode<vec<i64>>("[]");return 0;}')]:
   src=w/(name+'.portal');src.write_text(text);cli(P,mode,'check',src,code=1)
 # Native tracked and optional GCC sanitizer: actual batch rollback after a late invalid field.
 mode=('--edition','graph-v1');src=F/'batch.portal';c=w/'batch.c';c.write_bytes(cli(P,mode,'emit-c',src).stdout)
 opts=['-fsanitize=address,undefined','-fno-sanitize-recover=undefined']if a.sanitize else []
 run([cc,'-std=c11','-D_GNU_SOURCE','-DLT_TRACK','-O1','-g',*opts,'-I',L,c,'-o',ex,'-lm','-pthread'])
 for case in (x for x in cases if x['application']=='batch'):
  r=run([ex,F/case['file']],0 if case['valid']else 2,env={**os.environ,'ASAN_OPTIONS':'detect_leaks=0'})
  assert b'tracked blocks=0 readers=0' in r.stderr,(case,r.stderr)
  if case['valid']:assert json.loads(r.stdout)==case['expected']
 print('tracked batch success/late-failure cleanup',len([x for x in cases if x['application']=='batch']),'zero live blocks/readers; sanitizer',a.sanitize,flush=True)
