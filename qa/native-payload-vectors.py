#!/usr/bin/env python3
import argparse,pathlib,tempfile,subprocess
R=pathlib.Path(__file__).resolve().parent
p=argparse.ArgumentParser();p.add_argument('--portal',type=pathlib.Path,default=R.parent/'kit/compiler/bundle/bin/portal');p.add_argument('--baseline',type=pathlib.Path,required=True);p.add_argument('--cc',action='append',required=True);a=p.parse_args()
P=a.portal.resolve();B=a.baseline.resolve()
M=[[],['--callables'],['--edition','graph-v1']]
def run(p,args,ok=True):
 q=subprocess.run([str(p),'compiler',*args],capture_output=True,text=True)
 assert (q.returncode==0)==ok,(args,q.stderr,q.stdout)
 if not ok:assert 'Traceback' not in q.stderr,(args,q.stderr)
 return q.stdout
cases={
 'reuse':'let x:vec<E>=vec_reuse<E>();',
 'fill':'let x:result<vec<E>>=vec_filled<E>(1,E::A);',
 'nested-map':'let x:map<vec<E>>=map_new<vec<E>>();',
 'nested-integer-map':'let x:map<i64,result<E>>=map_new<i64,result<E>>();',
 'optional':'let x:E?=present<E>(E::A);',
 'array':'let x:vec<E>=vec_new<E>();let y:E[]=freeze<E>(x);',
 'nested':'let x:vec<vec<E>>=vec_new<vec<E>>();',
 'nested-result':'let x:result<result<E>>=ok<result<E>>(ok<E>(E::A));',
 'json':'let x:result<str>=json_encode<E>(E::A);',
 'wrong-push':'let x:vec<E>=vec_new<E>();push(x,1);',
 'wrong-set':'let x:vec<E>=vec_new<E>();set(x,0,"x");',
 'wrong-wrapper':'let x:result<E>=ok<E>(1);',
 'equality':'if E::A==E::A{return 1;}',
}
with tempfile.TemporaryDirectory() as td:
 d=pathlib.Path(td);src=d/'app.portal';out=d/'exe'
 for m in M:
  for name,body in cases.items():
   src.write_text('enum E{A;B(str);}fn main()->i64{'+body+'return 0;}');run(P,[*m,'check',str(src)],False);print('negative',m,name)
  for name,case in {
    'raw-return':'enum E{A;B(str);}fn load()->vec<E>{arena{return vec_new<E>();}}fn main()->i64{return 0;}',
    'worker':'enum E{A;B(str);}fn f(x:i64)->i64{return length(vec_new<E>());}fn main()->i64{let v:vec<i64>=vec_new<i64>();push(v,1);let w:vec<i64>=parallel_map(v,f,1);return 0;}',
    'generic':'enum E{A;B(str);}fn f<T>(x:T)->T{return x;}fn main()->i64{let v:vec<E>=f::<vec<E>>(vec_new<E>());return 0;}',
    'record-container':'enum E{A;B(str);}record R{v:E;}fn main()->i64{let v:vec<R>=vec_new<R>();return 0;}',
  }.items():
   src.write_text(case);run(P,[*m,'check',str(src)],False);print('negative',m,name)
  src.write_text('enum E{A;B(str);}fn main()->i64{let e:E=E::B("x");match e{E::A{return 1;}E::B(s){print(s);return 0;}}}')
  assert run(P,[*m,'emit-c',str(src)])==run(B,[*m,'emit-c',str(src)])
  src.write_text('fn main()->i64{let v:vec<str>=vec_new<str>();push(v,"x");print(value(try_pop(v)));return 0;}')
  assert run(P,[*m,'emit-c',str(src)])==run(B,[*m,'emit-c',str(src)])
  print('legacy C exact',m)
  for cc in a.cc:
   for f,want in [('audit.portal','skureplacedbad-rowreplaced-'),('jobs.portal','job38donefailed:xfailed:xbad delay:Q\ty\toops'),('modules/main.portal','job38donefailed:xfailed:xbad delay:Q\ty\toops'),('churn.portal','item:0')]:
    run(P,[*m,'build',str(R/'payload-vector-fixtures'/f),'--cc',cc,'-o',str(out)])
    assert subprocess.check_output([out]).decode()==want,(m,cc,f)
    print('native',m,cc,f)
 for m in [M[0],M[2]]:
  module=d/'m.portal';src.write_text('use "m.portal" as m;fn main()->i64{let v:vec<m::E>=value(m::make());match value(try_pop(v)){m::E::A{return 1;}m::E::B(r){print(r.s);return 0;}}}')
  module.write_text('pub record R{s:str;}pub enum E{A;B(R);}pub fn make()->result<vec<E>>{arena{let v:vec<E>=vec_new<E>();push(v,E::B(R("old")));return ok<vec<E>>(v);}}')
  cmd=[*m,'build',str(src),'--incremental-dir',str(d/('inc'+str(len(m)))),'-o',str(out)]
  run(P,cmd);assert subprocess.check_output([out])==b'old'
  run(P,cmd);assert subprocess.check_output([out])==b'old'
  module.write_text('pub record R{n:u64;s:str;}pub enum E{A;B(R);}pub fn make()->result<vec<E>>{arena{let v:vec<E>=vec_new<E>();push(v,E::B(R(9u64,"new")));return ok<vec<E>>(v);}}')
  run(P,cmd);assert subprocess.check_output([out])==b'new';print('incremental',m)
print('PASS payload vector controls')
