"""Exact ordinary native binary bounds, symbols and module compatibility."""
import argparse,pathlib,subprocess,tempfile,sys,shutil,json
p=argparse.ArgumentParser();p.add_argument('portal',type=pathlib.Path);p.add_argument('--baseline',type=pathlib.Path,required=True);p.add_argument('--cc',required=True);a=p.parse_args()
P=a.portal.resolve();B=a.baseline.resolve();F=pathlib.Path(__file__).resolve().parent/'native-lookup-fixtures'
def run(*args,code=0):
 r=subprocess.run(list(map(str,args)),capture_output=True,timeout=120);assert r.returncode==code,(args,r.returncode,r.stderr[-2000:]);return r
with tempfile.TemporaryDirectory()as td:
 w=pathlib.Path(td)
 for f in F.iterdir():shutil.copyfile(f,w/f.name)
 assert json.loads(run(sys.executable,'-B',w/'make-input.py').stdout)==json.loads((w/'manifest.json').read_text())
 exe=w/'out';modes=[[],['--callables'],['--edition','graph-v1']]
 for mode in modes:
  for name in ['telemetry','windows']:
   s=w/(name+'.portal');assert b'unknown function lower_bound' in run(B,'compiler',*mode,'check',s,code=1).stderr
   run(P,'compiler',*mode,'build',s,'--cc',a.cc,'-o',exe)
   for f in sorted(w.glob(name+'-*.in')):
    r=run(exe,f,f.with_suffix('.queries'));assert r.stdout==f.with_suffix('.want').read_bytes() and not r.stderr,(mode,name,f)
  s=w/'control.portal'
  # All native widths, ascending/descending and extrema (no key conversion).
  for t,small,big in [('u8','0u8','255u8'),('u16','0u16','65535u16'),('u32','0u32','4294967295u32'),('u64','0u64','18446744073709551615u64'),('i8','-128i8','127i8'),('i16','-32768i16','32767i16'),('i32','-2147483648i32','2147483647i32'),('i64','-9223372036854775808','9223372036854775807'),('f64','-1.25','1.25')]:
   s.write_text(f'fn main()->i64{{let v:vec<{t}>=vec_new<{t}>();push(v,{small});push(v,{big});push(v,{big});if lower_bound(v,{big})!=1||upper_bound(v,{big})!=3||lower_bound(v,{small})!=0||upper_bound(v,{small})!=1{{return 1;}}let d:vec<{t}>=vec_new<{t}>();push(d,{big});push(d,{big});push(d,{small});if lower_bound(d,{big},true)!=0||upper_bound(d,{big},true)!=2||lower_bound(d,{small},true)!=2||upper_bound(d,{small},true)!=3{{return 2;}}return 0;}}')
   run(P,'compiler',*mode,'build',s,'--cc',a.cc,'-o',exe);run(exe)
  # Byte ordering, NUL and text retained across a lookup; record paths and dynamic direction.
  s.write_text('record X{key:str;label:str;}fn main()->i64{let v:vec<X>=vec_reuse<X>();push(v,X("a","one"));push(v,X("a\\u0000","two"));push(v,X("z","three"));let saved:X=get(v,1);if lower_bound(v,"key","a\\u0000")!=1||upper_bound(v,"key","a\\u0000")!=2||lower_bound(v,"key","b")!=2||!eq(saved.label,"two"){return 1;}sort(v,"key",true);if lower_bound(v,"key","a",true)!=2||upper_bound(v,"key","a",true)!=3||!eq(saved.label,"two"){return 2;}return 0;}')
  run(P,'compiler',*mode,'build',s,'--cc',a.cc,'-o',exe);run(exe)
  s.write_text('fn main()->i64{let v:vec_str=vec_str();push_str(v,"a");push_str(v,"a");push_str(v,"z");if lower_bound(v,"a")!=0||upper_bound(v,"a")!=2{return 1;}let n:vec_i64=vec_i64();push_i64(n,-1);push_i64(n,2);return lower_bound(n,2)-1;}')
  run(P,'compiler',*mode,'build',s,'--cc',a.cc,'-o',exe);run(exe)
  # Existing names remain legal and resolve before contextual helpers.
  s.write_text('fn lower_bound(x:i64)->i64{return x+1;}fn upper_bound(x:i64)->i64{return x;}fn main()->i64{return lower_bound(upper_bound(0))-1;}')
  assert run(P,'compiler',*mode,'emit-c',s).stdout==run(B,'compiler',*mode,'emit-c',s).stdout
  run(P,'compiler',*mode,'build',s,'--cc',a.cc,'-o',exe);run(exe)
  # Existing ordering emitted C unchanged on an unrelated record sort.
  s.write_text('record X{v:u16;}fn main()->i64{let v:vec<X>=vec_new<X>();push(v,X(1u16));sort(v,"v");return 0;}')
  assert run(P,'compiler',*mode,'emit-c',s).stdout==run(B,'compiler',*mode,'emit-c',s).stdout
  for body in ['let v:vec<X>=vec_new<X>();return lower_bound(v,"missing",1u16);','let v:vec<X>=vec_new<X>();let field:str="v";return lower_bound(v,field,1u16);','let v:vec<X>=vec_new<X>();return lower_bound(v,"v",1);','let v:vec<X>=vec_new<X>();return lower_bound(v,"v",1u16,1);','let v:vec<bool>=vec_new<bool>();return lower_bound(v,true);']:
   s.write_text('record X{v:u16;}fn main()->i64{'+body+'}');run(P,'compiler',*mode,'check',s,code=1)
  s.write_text('fn worker(x:i64)->i64{let v:vec<i64>=vec_new<i64>();return lower_bound(v,x);}fn main()->i64{let v:vec<i64>=vec_new<i64>();let out:vec<i64>=parallel_map(v,worker,1);return 0;}')
  assert b'forbidden effect' in run(P,'compiler',*mode,'check',s,code=1).stderr
  print(mode,'6 independent frozen cases, 9 widths, byte key/reusable/legacy/descending, old C, type and worker refusal PASS',flush=True)
 for mode in [[],['--edition','graph-v1']]:
  s=w/'main.portal';h=w/'helper.portal';cache=w/('cache'+str(len(mode)))
  h.write_text('pub record X{key:u16;}pub fn find(v:vec<X>)->i64{return lower_bound(v,"key",2u16);}')
  s.write_text('use "helper.portal" as h;fn lower_bound(x:i64)->i64{return x;}fn main()->i64{let v:vec<h::X>=vec_new<h::X>();push(v,h::X(1u16));push(v,h::X(2u16));print_i64(h::find(v));return lower_bound(0);}')
  cmd=(P,'compiler',*mode,'build',s,'--cc',a.cc,'-o',exe,'--incremental-dir',cache)
  assert json.loads(run(*cmd).stdout.splitlines()[0])['compiled'] and run(exe).stdout==b'1'
  assert not json.loads(run(*cmd).stdout.splitlines()[0])['compiled']
  h.write_text(h.read_text().replace('lower_bound','upper_bound'))
  assert json.loads(run(*cmd).stdout.splitlines()[0])['compiled'] and run(exe).stdout==b'2'
  print(mode,'actual module contextual shadow and incremental warm/edit PASS',flush=True)
 for name in ('lower_bound','upper_bound'):
  row=json.loads(run(P,'api','--builtin','--format','json',name).stdout)['matches'][0]
  assert len(row['forms'])==4 and row['effect_categories']==['mutable_collection']
