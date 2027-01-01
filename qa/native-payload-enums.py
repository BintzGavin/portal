#!/usr/bin/env python3
import argparse,pathlib,tempfile,subprocess
R=pathlib.Path(__file__).resolve().parent
ROOT=R.parent
p=argparse.ArgumentParser();p.add_argument('--portal',type=pathlib.Path,default=ROOT/'kit/compiler/bundle/bin/portal');p.add_argument('--baseline',type=pathlib.Path,required=True);p.add_argument('--cc',action='append',required=True);a=p.parse_args()
P=a.portal.resolve();B=a.baseline.resolve();CC=a.cc
M=[[],['--callables'],['--edition','graph-v1']]
def run(p,args,ok=True):
 q=subprocess.run([str(p),'compiler',*args],capture_output=True,text=True)
 if ok and q.returncode:raise AssertionError((args,q.stderr,q.stdout))
 if not ok and not q.returncode:raise AssertionError(('unexpected acceptance',args))
 return q
cases={
 'missing':'enum E{A;B(str);}fn main()->i64{match E::A{E::A{return 0;}}}',
 'duplicate':'enum E{A;B(str);}fn main()->i64{match E::A{E::A{return 0;}E::A{return 1;}E::B(s){return 2;}}}',
 'wrong-type':'enum E{A;B(str);}fn main()->i64{let e:E=E::B(1);return 0;}',
 'wrong-arity':'enum E{A;B(str);}fn main()->i64{let e:E=E::B();return 0;}',
 'unit-bind':'enum E{A;B(str);}fn main()->i64{match E::A{E::A(s){return 0;}E::B(s){return 1;}}}',
 'payload-unbound':'enum E{A;B(str);}fn main()->i64{match E::A{E::A{return 0;}E::B{return 1;}}}',
 'mutate-binding':'enum E{A;B(str);}fn main()->i64{match E::A{E::A{return 0;}E::B(s){s="no";return 1;}}}',
 'leak-binding':'enum E{A;B(str);}fn main()->i64{match E::A{E::A{}E::B(s){}}print(s);return 0;}',
 'nominal':'enum E{A;B(str);}enum F{A;B(str);}fn main()->i64{let e:E=F::B("no");return 0;}',
 'wrong-match-nominal':'enum E{A;B(str);}enum F{A;B(str);}fn main()->i64{match E::A{F::A{return 0;}F::B(s){return 1;}}}',
 'recursive':'enum E{A;B(E);}fn main()->i64{return 0;}',
 'resource':'enum E{A;B(reader);}fn main()->i64{return 0;}',
 'vector-payload':'enum E{A;B(vec<i64>);}fn main()->i64{return 0;}',
 'vector':'enum E{A;B(str);}fn main()->i64{let e:vec<E>=vec_new<E>();return 0;}',
 'result':'enum E{A;B(str);}fn main()->i64{let e:result<E>=ok<E>(E::A);return 0;}',
 'array':'enum E{A;B(str);}fn main()->i64{let e:vec<E>=vec_new<E>();return 0;}',
 'record':'enum E{A;B(str);}record R{e:E;}fn main()->i64{return 0;}',
 'optional':'enum E{A;B(str);}fn main()->i64{let e:E?=present<E>(E::A);return 0;}',
 'generic':'enum E{A;B(str);}fn id<T>(x:T)->T{return x;}fn main()->i64{let e:E=id::<E>(E::A);return 0;}',
 'json':'enum E{A;B(str);}fn main()->i64{let x:result<str>=json_encode<E>(E::A);return 0;}',
 'equality':'enum E{A;B(str);}fn main()->i64{if E::A==E::A{return 1;}return 0;}',
 'arena-escape':'enum E{A;B(str);}fn main()->i64{var e:E=E::A;arena{e=E::B(concat("a","b"));}return 0;}',
 'worker':'enum E{A;B(str);}fn calc(x:i64)->i64{let e:E=E::B("bad");match e{E::A{return 0;}E::B(s){return x;}}}fn main()->i64{let v:vec<i64>=vec_new<i64>();push(v,3);let out:vec<i64>=parallel_map(v,calc,1);return 0;}',
 'wrapper-payload':'enum E{A;B(i64?);}fn main()->i64{return 0;}',
}
# Correct array test actual frozen array declaration.
cases['array']='enum E{A;B(str);}fn main()->i64{let v:vec<E>=vec_new<E>();let e:E[]=freeze<E>(v);return 0;}'
legacy='enum S{Ready;Done;} record Row{s:S;n:i64;}fn finish(v:S)->i64{match v{S::Ready{return 1;}S::Done{return 0;}}}fn main()->i64{let r:Row=Row(S::Done,9);return finish(r.s);}'
with tempfile.TemporaryDirectory(prefix='portal-payload-') as dr:
 d=pathlib.Path(dr);out=d/'exe';src=d/'app.portal'
 for m in M:
  for name,case in cases.items():
   src.write_text(case);q=run(P,[*m,'check',str(src)],False)
   if 'Traceback' in q.stderr:raise AssertionError((m,name,q.stderr))
   print('negative',m,name,q.stderr.strip().splitlines()[-1])
  if m:
   for name,case in {
    'capture':'enum E{A;B(str);}fn main()->i64{let e:E=E::B("x");let f:fn()->i64=lambda(e)()->i64{return 0;};return f();}',
    'callable':'enum E{A;B(str);}fn id(x:E)->E{return x;}fn main()->i64{let f:fn(E)->E=id;return 0;}',
   }.items():
    src.write_text(case);q=run(P,[*m,'check',str(src)],False);assert 'Traceback' not in q.stderr;print('negative',m,name,q.stderr.strip())
  else:
   src.write_text('extern "local" fn ext(x:E)->i64;enum E{A;B(str);}fn main()->i64{return ext(E::A);}')
   q=run(P,['check',str(src)],False);assert 'enum values are not supported in native FFI signatures' in q.stderr;print('negative',m,'native ABI')
  src.write_text(legacy)
  old=d/'old.c';new=d/'new.c'
  old=run(B,[*m,'emit-c',str(src)]).stdout
  new=run(P,[*m,'emit-c',str(src)]).stdout
  assert old==new and len(old)>100,m
  print('legacy byte-identical C',m)
  for cc in CC:
   for file,expected in [('inventory.portal','bolt:12bad:bad'),('jobs.portal','job-8idle'),('modules/main.portal','item-7outside')]:
    run(P,[*m,'build',str(R/'payload-enum-fixtures'/file),'--cc',cc,'-o',str(out)])
    assert subprocess.check_output([out]).decode()==expected,(m,cc,file)
    print('native',m,cc,file,expected)
 # A constructor and match scrutinee are each evaluated once.
 for m in M:
  src.write_text('enum E{A;B(str);}fn msg()->str{print("m");return "r";}fn make()->E{print("e");return E::B(msg());}fn main()->i64{match make(){E::A{return 1;}E::B(s){print(s);return 0;}}}')
  run(P,[*m,'build',str(src),'-o',str(out)]);assert subprocess.check_output([out])==b'emr';print('single evaluation',m)
 # Real partition build, edit a payload layout, no stale output.
 for m in [M[0],M[2]]:
  module=d/'module.portal';src.write_text('use "module.portal" as m;fn main()->i64{let e:m::E=m::build();match e{m::E::A{return 1;}m::E::B(r){print(r.s);return 0;}}}')
  module.write_text('pub record R{s:str;}pub enum E{A;B(R);}pub fn build()->E{return E::B(R("old"));}')
  inc=d/('inc'+str(len(m)))
  cmd=[*m,'build',str(src),'--incremental-dir',str(inc),'-o',str(out)]
  run(P,cmd);assert subprocess.check_output([out])==b'old'
  run(P,cmd);assert subprocess.check_output([out])==b'old'
  module.write_text('pub record R{n:i64;s:str;}pub enum E{A;B(R);}pub fn build()->E{return E::B(R(9,"new"));}')
  run(P,cmd);assert subprocess.check_output([out])==b'new'
  print('incremental layout edit',m)
 print('PASS all targeted payload enum controls')
