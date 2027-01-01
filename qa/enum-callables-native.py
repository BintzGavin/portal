"""Frozen independent app oracle and held local nominal enum callable controls."""
from pathlib import Path
import argparse,hashlib,subprocess,tempfile
p=argparse.ArgumentParser();p.add_argument('candidate',type=Path);p.add_argument('--baseline',type=Path,required=True);p.add_argument('--cc',required=True);a=p.parse_args()
P=a.candidate.resolve();B=a.baseline.resolve();CC=a.cc;lib=P.parent.parent/'lib';R=Path(__file__).resolve().parents[1]
modes=(('--callables',),('--edition','graph-v1'))
def run(cmd,code=0):
 r=subprocess.run(list(map(str,cmd)),capture_output=True,timeout=120)
 assert r.returncode==code,(cmd,r.returncode,r.stdout[-1200:],r.stderr[-1200:]);return r
def cli(p,mode,op,source,*args,code=0):return run([p,'compiler',*mode,op,source,'--cc',CC,*args],code)
with tempfile.TemporaryDirectory(prefix='portal-enum-callback-')as td:
 w=Path(td)
 def build(mode,s,exe,want):
  cli(P,mode,'build',s,'-o',exe);r=run([exe]);assert r.stdout==want,r
 def tracked(mode,s,exe,want):
  c=exe.with_suffix('.c');c.write_bytes(cli(P,mode,'emit-c',s).stdout)
  run([CC,'-std=c11','-D_GNU_SOURCE','-DLT_TRACK','-O2','-I',lib,c,'-o',exe,'-lm','-pthread'])
  r=run([exe]);assert r.stdout==want and b'tracked blocks=0 readers=0' in r.stderr,r
  print(mode,s.name,r.stderr.decode().strip())
 fixture=R/'qa/enum-callables-frozen'
 for name,want,digest in [
  ('jobs',b'done','545fa58e27d9e5788bb9ab9488da82884be78a01d8942376760877abb8e30ce0'),
  ('approval',b'manual','7a6b3f855b05058d19406c4ec7ae63d97a3e8b64bd9c6e8916d7446912c352a8')]:
  d=fixture/name;assert hashlib.sha256(b''.join(x.name.encode()+b'\0'+x.read_bytes()+b'\0'for x in sorted(d.iterdir()))).hexdigest()==digest
  for i,mode in enumerate(modes):
   old=cli(B,mode,'check',d/'held.portal',code=1);assert b'capture' in old.stderr or b'callable signature' in old.stderr
   build(mode,d/'held.portal',w/f'{name}-{i}',want)
 print('Frozen jobs/approval native execution and baseline refusal PASS')
 held=w/'held.portal'
 held.write_text('''enum State{Queued;Retry;Done;}
record Rule{fallback:State;reason:str;}
fn advance(s:State)->State{match s{State::Queued{return State::Retry;}State::Retry{return State::Done;}State::Done{return State::Done;}}}
fn make(n:i64)->fn(State)->result<Rule>{
 arena{
  let r:Rule=Rule(State::Done,concat("manual-",i64_text(n)));
  return lambda(r)(s:State)->result<Rule>{
   if s==State::Done{return err<Rule>("terminal");}
   return ok<Rule>(r);
  };
 }
}
fn main()->i64{
 let named:fn(State)->State=advance;
 if named(State::Queued)!=State::Retry{return 1;}
 var i:i64=0;
 while i<200{
  arena{
   let cb:fn(State)->result<Rule>=make(i);
   let denied:result<Rule>=cb(State::Done);
   if is_ok(denied)||!eq(error(denied),"terminal"){return 2;}
   let approved:Rule=value(cb(State::Retry));
   if approved.fallback!=State::Done||!eq(approved.reason,concat("manual-",i64_text(i))){return 3;}
  }
  i=i+1;
 }
 print("held");return 0;
}''')
 for i,mode in enumerate(modes):tracked(mode,held,w/f'held-{i}',b'held')
 # Confirm mirrored nominal types, capture rules and callable result identity.
 bad_cases=[
 ('nominal','enum A{X;Y;}enum B{X;Y;}fn main()->i64{let f:fn(A)->A=lambda()(s:A)->A{return s;};let x:A=f(B::X);return 0;}'),
 ('capture-mutable','enum A{X;Y;}fn main()->i64{var x:A=A::X;let f:fn()->A=lambda(x)()->A{return x;};return 0;}'),
 ('capture-uncaptured','enum A{X;Y;}fn main()->i64{let x:A=A::X;let f:fn()->A=lambda()()->A{return x;};return 0;}'),
 ('capture-wrong-return','enum A{X;Y;}enum B{X;Y;}fn main()->i64{let f:fn(A)->B=lambda()(s:A)->B{return s;};return 0;}'),
 ('invalid-match','enum A{X;Y;}fn main()->i64{let f:fn(A)->i64=lambda()(s:A)->i64{match s{A::X{return 0;}}return 0;};return 0;}')]
 for name,src in bad_cases:
  f=w/(name+'.portal');f.write_text(src)
  for mode in modes:cli(P,mode,'check',f,code=1)
 # Existing scalar callbacks must emit byte-identical C.
 old=w/'legacy.portal';old.write_text('fn plus(x:i64)->i64{return x+1;}fn main()->i64{let f:fn(i64)->i64=plus;print_i64(f(41));return 0;}')
 for i,mode in enumerate(modes):
  assert cli(B,mode,'emit-c',old).stdout==cli(P,mode,'emit-c',old).stdout
  build(mode,old,w/f'legacy-{i}',b'42')
 # Actual prepared graph native binding (local typed direct binding is
 # already unsupported on RC40); unrelated scalar callbacks remain usable.
 import json,shutil
 d=w/'prepared-fixture';d.mkdir()
 for n in ('span.h','span.c'):shutil.copy(R/'qa/file-slab-fixtures'/n,d/n)
 spec={'format':1,'bindings':[{'scope':'project','package_sha256':None,'source':'span.c','header':'span.h','pkg_config':[],'objects':[],'defines':[],'symbols':{'span_sum':{'parameters':['str'],'result':'result<i64>'}}}]}
 (d/'spec.json').write_text(json.dumps(spec))
 run([P,'native','prepare','--project',d,'--spec','spec.json','--out','prepared'])
 run([P,'native','verify','--project',d,'--receipt','prepared/receipt.json'])
 ffi=d/'main.portal';receipt='prepared/receipt.json';mode=('--edition','graph-v1')
 ffi.write_text('extern "local" fn span_sum(data:str)->result<i64>;fn plus(x:i64)->i64{return x+1;}fn main()->i64{let f:fn(i64)->i64=plus;print_i64(f(value(span_sum("A"))));return 0;}')
 cli(P,mode,'build',ffi,'--source-root',d,'--native-receipt',receipt,'-o',d/'ffi');assert run([d/'ffi']).stdout==b'66'
 for name,src in [
  ('enum','enum A{X;Y;}fn id(x:A)->A{return x;}fn main()->i64{let f:fn(A)->A=id;return 0;}'),
  ('nested','enum A{X;Y;}record R{x:A;}fn id(x:R)->result<R>{return ok<R>(x);}fn main()->i64{let f:fn(R)->result<R>=id;return 0;}'),
  ('capture-only','enum A{X;Y;}fn main()->i64{let e:A=A::Y;let f:fn(i64)->i64=lambda(e)(n:i64)->i64{if e==A::Y{return n;}return 0;};return f(1);}')]:
  ffi.write_text('extern "local" fn span_sum(data:str)->result<i64>;'+src)
  r=cli(P,mode,'build',ffi,'--source-root',d,'--native-receipt',receipt,'-o',d/'ffi-bad',code=1)
  assert b'enum callable ABI is local Portal only' in r.stderr,r.stderr
 ffi.write_text('extern "local" fn span_sum(data:str)->result<i64>;enum A{X;Y;}fn plus(x:i64)->i64{return x+1;}fn main()->i64{let state:A=A::Y;let f:fn(i64)->i64=plus;if state==A::Y{print_i64(f(value(span_sum("A"))));return 0;}return 2;}')
 cli(P,mode,'build',ffi,'--source-root',d,'--native-receipt',receipt,'-o',d/'ffi-enum-ordinary');assert run([d/'ffi-enum-ordinary']).stdout==b'66'
 print('Held result/error/arena promotion, nominal/capture/exhaustive failures, legacy C exact and prepared native boundary PASS')
