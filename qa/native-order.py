"""Native packed scalar sort and stable nested record field-sort oracles."""
import argparse,pathlib,subprocess,tempfile,sys,shutil,json,struct
p=argparse.ArgumentParser();p.add_argument('portal',type=pathlib.Path);p.add_argument('--baseline',type=pathlib.Path,required=True);p.add_argument('--cc',required=True);a=p.parse_args()
P=a.portal.resolve();B=a.baseline.resolve();F=pathlib.Path(__file__).resolve().parent/'native-order-fixtures'
def run(*args,code=0):
 r=subprocess.run(list(map(str,args)),capture_output=True,timeout=120);assert r.returncode==code,(args,r.returncode,r.stderr[-2000:]);return r
with tempfile.TemporaryDirectory()as td:
 w=pathlib.Path(td)
 for f in F.iterdir():shutil.copyfile(f,w/f.name)
 assert json.loads(run(sys.executable,'-B',w/'make-input.py').stdout)==json.loads((w/'manifest.json').read_text())
 exe=w/'out';modes=[[],['--callables'],['--edition','graph-v1']]
 for mode in modes:
  for name in ['signal','shipment']:
   s=w/(name+'.portal');assert b'sort:' in run(B,'compiler',*mode,'check',s,code=1).stderr
   run(P,'compiler',*mode,'build',s,'--cc',a.cc,'-o',exe)
   for f in sorted(w.glob(name+'-*.in')):
    r=run(exe,f);assert r.stdout==f.with_suffix('.want').read_bytes() and not r.stderr,(mode,name,f)
  s=w/'control.portal'
  for t,small,big in [('u8','0u8','255u8'),('u16','0u16','65535u16'),('u32','0u32','4294967295u32'),('u64','0u64','18446744073709551615u64'),('i8','-128i8','127i8'),('i16','-32768i16','32767i16'),('i32','-2147483648i32','2147483647i32')]:
   s.write_text(f'fn main()->i64{{let v:vec<{t}>=vec_new<{t}>();push(v,{big});push(v,{small});push(v,{big});sort(v);if get(v,0)!={small}||get(v,1)!={big}||get(v,2)!={big}{{return 1;}}return 0;}}')
   run(P,'compiler',*mode,'build',s,'--cc',a.cc,'-o',exe);run(exe)
  # Stable text key including NUL, reusable cells move with records; retain earlier read.
  s.write_text('record X{key:str;label:str;}fn main()->i64{let v:vec<X>=vec_reuse<X>();push(v,X("z","one"));push(v,X("a\\u0000","two"));push(v,X("z","three"));let saved:X=get(v,0);sort(v,"key");if !eq(get(v,0).label,"two")||!eq(get(v,1).label,"one")||!eq(get(v,2).label,"three"){return 1;}set(v,1,X("z","changed"));if !eq(saved.label,"one"){return 2;}sort(v,"key",true);if !eq(get(v,0).label,"changed")||!eq(get(v,1).label,"three"){return 3;}return 0;}')
  run(P,'compiler',*mode,'build',s,'--cc',a.cc,'-o',exe);run(exe)
  # Legacy C output exact, user symbol shadow unchanged.
  for source in ['fn main()->i64{let v:vec<i64>=vec_new<i64>();push(v,1);sort(v);return 0;}', 'fn main()->i64{let v:vec<f64>=vec_new<f64>();push(v,1.0);sort(v);return 0;}', 'fn main()->i64{let v:vec<str>=vec_reuse<str>();push(v,"x");sort(v);return 0;}', 'fn sort(x:i64,y:str)->i64{return x;}fn main()->i64{return sort(0,"x");}']:
   s.write_text(source);assert run(P,'compiler',*mode,'emit-c',s).stdout==run(B,'compiler',*mode,'emit-c',s).stdout
  for body in ['let v:vec<X>=vec_new<X>();sort(v,"missing");','let v:vec<X>=vec_new<X>();let field:str="key";sort(v,field);','let v:vec<X>=vec_new<X>();sort(v,"key",1);','let v:vec<X>=vec_new<X>();sort(v,"flag");','let v:vec<u16>=vec_new<u16>();sort(v,"key");']:
   s.write_text('record X{key:u16;flag:bool;}fn main()->i64{'+body+'return 0;}')
   run(P,'compiler',*mode,'check',s,code=1)
  print(mode,'8 frozen independent cases, all 7 widths, stable byte-key reusable alias, unchanged legacy C and type refusals PASS',flush=True)
 for mode in [[],['--edition','graph-v1']]:
  s=w/'main.portal';h=w/'helper.portal';cache=w/('cache'+str(len(mode)))
  h.write_text('pub record Row{key:u16;label:str;}pub fn order(rows:vec<Row>)->void{sort(rows,"key");}')
  s.write_text('use "helper.portal" as h;fn main()->i64{let v:vec<h::Row>=vec_new<h::Row>();push(v,h::Row(2u16,"later"));push(v,h::Row(1u16,"first"));h::order(v);print(get(v,0).label);return 0;}')
  cmd=(P,'compiler',*mode,'build',s,'--cc',a.cc,'-o',exe,'--incremental-dir',cache)
  assert json.loads(run(*cmd).stdout.splitlines()[0])['compiled'] and run(exe).stdout==b'first'
  assert not json.loads(run(*cmd).stdout.splitlines()[0])['compiled']
  h.write_text(h.read_text().replace('sort(rows,"key")','sort(rows,"key",true)'))
  assert json.loads(run(*cmd).stdout.splitlines()[0])['compiled'] and run(exe).stdout==b'later'
  print(mode,'actual cross-module incremental field ordering warm and edit PASS',flush=True)
 api=json.loads(run(P,'api','--builtin','--format','json','sort').stdout)['matches'][0]
 assert any(f['syntax']=='sort(v: vec<R>, field: str, descending: bool) -> void' for f in api['forms']) and api['effect_categories']==['mutable_collection']
