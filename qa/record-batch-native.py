"""Native plain-data record batches: frozen binary decode and JSON inventory."""
import argparse,pathlib,subprocess,tempfile,sys,shutil,json
p=argparse.ArgumentParser();p.add_argument('portal',type=pathlib.Path);p.add_argument('--baseline',type=pathlib.Path,required=True);p.add_argument('--cc',required=True);a=p.parse_args()
P=a.portal.resolve();B=a.baseline.resolve();F=pathlib.Path(__file__).resolve().parent/'record-batch-fixtures'
def run(*args,code=0):
 r=subprocess.run(list(map(str,args)),capture_output=True,timeout=180);assert r.returncode==code,(args,r.returncode,r.stderr[-2000:]);return r
with tempfile.TemporaryDirectory()as td:
 w=pathlib.Path(td)
 for f in F.iterdir():shutil.copyfile(f,w/f.name)
 assert json.loads(run(sys.executable,'-B',w/'make-input.py').stdout)==json.loads((w/'manifest.json').read_text())
 exe=w/'out';modes=[[],['--callables'],['--edition','graph-v1']]
 for mode in modes:
  for name in ['packet','inventory']:
   src=w/(name+'.portal');assert b'prototype excludes fixed-width vector ownership results' in run(B,'compiler',*mode,'check',src,code=1).stderr
   run(P,'compiler',*mode,'build',src,'--cc',a.cc,'-o',exe)
   for data in sorted(w.glob(name+'-*.in')):
    r=run(exe,data);assert r.stdout==data.with_suffix('.want').read_bytes() and not r.stderr,(mode,name,data)
  s=w/'held.portal'
  # Outer shared vector stays identical when returned through inner arena.
  s.write_text('record Item{id:u16;label:str;}fn keep(v:vec<Item>)->result<vec<Item>>{arena{return ok<vec<Item>>(v);}}fn make()->result<vec<Item>>{arena{arena{let v:vec<Item>=vec_new<Item>();push(v,Item(65535u16,concat("a","b")));return ok<vec<Item>>(v);}}}fn main()->i64{let v:vec<Item>=value(make());let kept:vec<Item>=value(keep(v));if !same_vec(v,kept)||get(v,0).id!=65535u16||!eq(get(v,0).label,"ab"){return 1;}return 0;}')
  run(P,'compiler',*mode,'build',s,'--cc',a.cc,'-o',exe);run(exe)
  # Legacy scalar result code generation exact; existing typed/plain batch exact.
  s.write_text('fn make()->result<vec<i64>>{arena{let v:vec<i64>=vec_new<i64>();push(v,42);return ok<vec<i64>>(v);}}fn main()->i64{print_i64(get(value(make()),0));return 0;}')
  assert run(P,'compiler',*mode,'emit-c',s).stdout==run(B,'compiler',*mode,'emit-c',s).stdout
  s.write_text('record Item{id:i64;label:str;}fn make()->result<vec<Item>>{arena{let v:vec_reuse<Item>=vec_reuse<Item>();push(v,Item(7,"ok"));return ok<vec<Item>>(v);}}fn main()->i64{print(get(value(make()),0).label);return 0;}'.replace('v:vec_reuse<Item>','v:vec<Item>'))
  if mode:assert run(P,'compiler',*mode,'emit-c',s).stdout==run(B,'compiler',*mode,'emit-c',s).stdout
  run(P,'compiler',*mode,'build',s,'--cc',a.cc,'-o',exe);assert run(exe).stdout==b'ok'
  print(mode,'seven frozen exact cases, nested escape/outer identity, ordinary legacy plain batches and prior C identity PASS',flush=True)
  negatives=[
   'record P{x:u64[];}fn get()->result<vec<P>>{let v:vec<P>=vec_new<P>();return ok<vec<P>>(v);}fn main()->i64{return 0;}',
   'fn f()->result<vec<buffer>>{let v:vec<buffer>=vec_new<buffer>();return ok<vec<buffer>>(v);}fn main()->i64{return 0;}',
   'record P{x:u16;}extern "local" fn batch()->result<vec<P>>;fn main()->i64{return 0;}']
  for bad in negatives:s.write_text(bad);run(P,'compiler',*mode,'check',s,code=1)
 for mode in [[],['--edition','graph-v1']]:
  s=w/'main.portal';h=w/'data.portal';cache=w/('cache'+str(len(mode)))
  s.write_text('use "data.portal" as d;fn main()->i64{let v:vec<d::Item>=value(d::load());print(u16_text(get(v,0).id));return 0;}')
  h.write_text('pub record Item{id:u16;}pub fn load()->result<vec<Item>>{arena{let v:vec<Item>=vec_new<Item>();push(v,Item(7u16));return ok<vec<Item>>(v);}}')
  cmd=(P,'compiler',*mode,'build',s,'--cc',a.cc,'-o',exe,'--incremental-dir',cache)
  a0=json.loads(run(*cmd).stdout.splitlines()[0]);assert a0['compiled'] and run(exe).stdout==b'7'
  assert not json.loads(run(*cmd).stdout.splitlines()[0])['compiled']
  h.write_text(h.read_text().replace('7u16','8u16'));assert json.loads(run(*cmd).stdout.splitlines()[0])['compiled'] and run(exe).stdout==b'8'
  print(mode,'actual cross-module incremental native batch warm/edit PASS',flush=True)
