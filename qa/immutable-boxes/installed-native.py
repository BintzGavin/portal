#!/usr/bin/env python3
"""Actual isolated A candidate QA. Does not read independent private holdouts."""
from pathlib import Path
import argparse,hashlib,json,os,subprocess,sys,tempfile
p=argparse.ArgumentParser()
p.add_argument('--base',type=Path,required=True)
p.add_argument('--candidate',type=Path,required=True)
p.add_argument('--fixtures',type=Path,required=True,help='directory with frozen pricing-A.portal and directory-A.portal')
p.add_argument('--driver',required=True)
p.add_argument('--out',type=Path,required=True);a=p.parse_args()
B=a.base.resolve();C=a.candidate.resolve();F=a.fixtures.resolve();out=a.out.resolve();assert not out.exists();out.mkdir(parents=True)
expected_pins={'portal_core.py':'a4546b935550ac794a4349a87a8090050a90eb890041a92537d935cf0d5cb3df','portal_frontend.py':'ce1393bb0e3bf167387f1dc57bc1c3039354828a8639bfb65a3d6128a5614b62','payload_enums.py':'616dbaf0f59c823d09dbc4bef3540891590fe54dcadcf31252e7d513636623af','effect_report.py':'c96389fd287b06b05605868c5ae5413e3198c38968ff8204edc9a3975f9c1f43','box_codegen.py':'126eb0e2edb83b9da15872e02523c2f04367ae64edf74eb6197c38a1832a1b9a','portal.py':'919c76dc9785971b04c399df4aa0b2f33c2d3fe5ee31153fc5d8fbb2db687b53'}
sha=lambda b:hashlib.sha256(b).hexdigest()
assert sha((B/'SHA256SUMS').read_bytes())=='9a77e413a6f7e3d2a932ae128790dbbdaa93136261fcbf38ed93cce81a6b8108'
assert all(sha((C/'lib'/n).read_bytes())==h for n,h in expected_pins.items())
os.environ['PYTHONDONTWRITEBYTECODE']='1'
P=C/'bin/portal';Q=B/'bin/portal'
def run(cmd,success=True):
 z=subprocess.run(list(map(str,cmd)),capture_output=True,timeout=120)
 if success:assert z.returncode==0,(cmd,z.stdout,z.stderr)
 return z
def build(p,flags,src,root,cc,exe,extra=()):
 return run([p,'compiler',*flags,'build',src,'--source-root',root,'--cc',cc,'--opt','O2','-o',exe,*extra])
def emit(p,flags,src,root):return run([p,'compiler',*flags,'emit-c',src,'--source-root',root]).stdout
modes=[('typed',['--callables']),('graph',['--edition','graph-v1'])]
cases={'pricing-A.portal':'5be0d8b00bfc652f775e318190a87f5c083856cb60353f62ea9ed2df5b064ba2','directory-A.portal':'5629317d26f45608af661fde2ffa2d5b61c4c233a032fef78a7e5ad53b350f19','assembly-result.portal':'63d70a5d6c94b141a6345a612f6d976eff918640a12e5cdb102ed6302393e33f'}
rows=[];parity=[];negative=[];lifetime=[]
with tempfile.TemporaryDirectory(prefix='portal-box-qa-') as td:
 d=Path(td)
 # Source fixture scope: independently frozen app source, then new focused ownership probes.
 for cc in [a.driver]:
  for mode,flags in modes:
   for name,h in cases.items():
    src=F/name;exe=d/f'{Path(cc).name}-{mode}-{name}'
    build(P,flags,src,F,cc,exe);z=run([exe])
    assert not z.stderr and sha(z.stdout)==h,(name,mode,z.stdout)
    rows.append(dict(driver=Path(cc).name,mode=mode,case=name,stdout_sha256=h,exit=0))
   # Actual generated-C lifetime instrumentation on both original apps.
   for name,h in cases.items():
    src=F/name;cfile=d/f'{Path(cc).name}-{mode}-{name}.c';cfile.write_bytes(emit(P,flags,src,F));exe=cfile.with_suffix('.track')
    run([cc,'-std=c11','-O2','-DLT_TRACK','-I',C/'lib',cfile,'-lm','-o',exe])
    z=run([exe]);assert sha(z.stdout)==h and b'tracked blocks=0 readers=0' in z.stderr
    lifetime.append(dict(driver=Path(cc).name,mode=mode,case=name,tracked=z.stderr.decode().strip()))
 # Deep promotion stress: no recursive user walk or arbitrary depth cap.
 chain=d/'chain.portal'
 chain.write_text('''enum Chain { End; Next(box<Chain>); }
fn build()->box<Chain>{
 arena{
  var p:box<Chain>=box_new<Chain>(Chain::End);
  var i:i64=0;while i<20000{p=box_new<Chain>(Chain::Next(p));i=i+1;}
  return p;
 }
}
fn main()->i64{
 var p:box<Chain>=build();var n:i64=0;var done:bool=false;
 while !done{
  match box_value<Chain>(p){
   Chain::End{done=true;}
   Chain::Next(q){p=q;n=n+1;}
  }
 }
 print_i64(n);return 0;
}
''')
 for cc in [a.driver]:
  for mode,flags in modes:
   cfile=d/f'chain-{Path(cc).name}-{mode}.c';cfile.write_bytes(emit(P,flags,chain,d));exe=cfile.with_suffix('.track')
   run([cc,'-std=c11','-O2','-DLT_TRACK','-I',C/'lib',cfile,'-lm','-o',exe])
   z=run([exe]);assert z.stdout==b'20000' and b'tracked blocks=0 readers=0'in z.stderr
   lifetime.append(dict(driver=Path(cc).name,mode=mode,case='deep-20000-boxes',tracked=z.stderr.decode().strip()))
 # Getter returns a copy: mutating that copy cannot rewrite the box snapshot.
 snapshot=d/'snapshot.portal';snapshot.write_text('''record Value { n:i64; }
fn main()->i64{let b:box<Value>=box_new<Value>(Value(1));var v:Value=box_value<Value>(b);v.n=2;print_i64(box_value<Value>(b).n);return 0;}
''')
 for mode,flags in modes:
  exe=d/f'snapshot-{mode}';build(P,flags,snapshot,d,a.driver,exe);assert run([exe]).stdout==b'1'
 # Exact old generated C on no-box actual legacy callable; previous legal generic record named box must still work.
 legacy=d/'legacy.portal';legacy.write_text('''record Pair { count:i64; distance:f64; }
fn make(x:Pair)->fn(i64)->Pair{arena{let captured:Pair=x;return lambda(captured)(delta:i64)->Pair{return Pair(captured.count+delta,captured.distance);};}}
fn main()->i64{let f:fn(i64)->Pair=make(Pair(40,1.5));let r:Pair=f(2);print_i64(r.count);return 0;}
''')
 oldgeneric=d/'oldgeneric.portal';oldgeneric.write_text('''record box<T> { item:T; }
fn main()->i64{let b:box<i64>=box::<i64>(4);print_i64(b.item);return 0;}
''')
 for mode,flags in modes:
  for src in (legacy,oldgeneric):
   # If prior syntax rejects a case, compare rejection; old valid C must be byte-exact.
   old=run([Q,'compiler',*flags,'emit-c',src,'--source-root',d],False)
   new=run([P,'compiler',*flags,'emit-c',src,'--source-root',d],False)
   assert old.returncode==new.returncode
   if old.returncode==0:assert old.stdout==new.stdout
   parity.append(dict(mode=mode,case=src.name,prior_exit=old.returncode,source_sha256=sha(old.stdout)if old.returncode==0 else None))
 # Refusals are focused on affected boundaries, not unrelated suites.
 E='enum Node { End; Next(box<Node>); } '
 negatives={
 'inline-cycle':(E+'record Broken { next:Broken; } fn main()->i64{let x:box<Node>=box_new<Node>(Node::End);return 0;}','recursive inline nominal'),
 'unknown-target':('fn main()->i64{let x:box<i64>=box_new<i64>(1);return 0;}','concrete ordinary nominal'),
 'wrong-nominal':('record A {n:i64;} record B {n:i64;} fn main()->i64{let x:box<A>=box_new<A>(A(1));let y:B=box_value<B>(x);return 0;}','expected'),
 'outer-escape':(E+'fn main()->i64{var x:box<Node>=box_new<Node>(Node::End);arena{x=box_new<Node>(Node::Next(x));}return 0;}','arena reference escape'),
 'mutable-proxy':('record A {n:i64;} fn main()->i64{var x:box<A>=box_new<A>(A(1));x.n=2;return 0;}','unknown field'),
 'box-vector':(E+'fn main()->i64{let v:vec<box<Node>>=vec_new<box<Node>>();return 0;}','box-containing wrapper'),
 'nominal-vector':(E+'fn main()->i64{let v:vec<Node>=vec_new<Node>();return 0;}','box-containing wrapper'),
 'nominal-map':(E+'fn main()->i64{let v:map<Node>=map_new<Node>();return 0;}','box-containing wrapper'),
 'nested-result':(E+'fn make()->result<result<box<Node>>>{return ok<result<box<Node>>>(ok<box<Node>>(box_new<Node>(Node::End)));} fn main()->i64{return 0;}','box-containing wrapper'),
 'generic-mix':(E+'fn same<T>(x:T)->T{return x;} fn main()->i64{let x:box<Node>=box_new<Node>(Node::End);return 0;}','excludes generic'),
 'callable-mix':(E+'fn main()->i64{let x:box<Node>=box_new<Node>(Node::End);let f:fn()->i64=lambda()()->i64{return 1;};return 0;}','excludes first-class callable'),
 'native-mix':('extern "crypto" fn sha256(data:str)->result<str>; '+E+'fn main()->i64{let x:box<Node>=box_new<Node>(Node::End);return 0;}','unavailable with native'),
 'worker-mix':(E+'fn worker(x:i64)->i64{return x;} fn main()->i64{let x:box<Node>=box_new<Node>(Node::End);let v:vec<i64>=vec_new<i64>();let o:vec<i64>=parallel_map(v,worker,1);return 0;}','excludes named worker'),
 'optional-mix':(E+'fn main()->i64{let x:box<Node>=box_new<Node>(Node::End);let z:i64?=present<i64>(1);return 0;}','excludes optional/frozen')}
 for mode,flags in modes:
  for key,(source,msg) in negatives.items():
   src=d/f'{key}.portal';src.write_text(source+'\n');z=run([P,'compiler',*flags,'check',src,'--source-root',d,'--cc',a.driver],False)
   assert z.returncode!=0 and msg.encode() in z.stderr,(key,mode,z.returncode,z.stderr)
   negative.append(dict(mode=mode,case=key,refused=True))
 z=run([P,'compiler','check',snapshot,'--source-root',d,'--cc',a.driver],False);assert z.returncode!=0 and (b'local typed or graph-v1' in z.stderr or b'expected =, got <' in z.stderr), (z.returncode,z.stderr)
 # Graph module + incremental cross-unit ownership. Edit only chain construction count, then reuse restored revision.
 work=d/'modules';work.mkdir();module=work/'chain.portal';main=work/'main.portal'
 module_source='''pub enum Chain { End; Next(box<Chain>); }
pub fn build()->box<Chain>{arena{var p:box<Chain>=box_new<Chain>(Chain::End);var i:i64=0;while i<LEN{p=box_new<Chain>(Chain::Next(p));i=i+1;}return p;}}
'''
 main.write_text('''use "chain.portal" as chain;
fn main()->i64{var p:box<chain::Chain>=chain::build();var n:i64=0;var done:bool=false;while !done{match box_value<chain::Chain>(p){chain::Chain::End{done=true;}chain::Chain::Next(q){p=q;n=n+1;}}}print_i64(n);return 0;}
''')
 cache=[]
 for n in (10,11,11,10):
  module.write_text(module_source.replace('LEN',str(n)));exe=work/'app'
  z=build(P,['--edition','graph-v1'],main,work,a.driver,exe,['--incremental-dir',work/'inc'])
  assert run([exe]).stdout==str(n).encode()
  vals=[json.loads(line)for line in(z.stdout+z.stderr).decode().splitlines()if line.startswith('{')];assert len(vals)==1
  cache.append({'compiled':vals[0]['compiled'],'reused':vals[0]['reused']})
 assert bool(cache[0]['compiled']) and bool(cache[1]['compiled']) and not cache[2]['compiled'] and not cache[3]['compiled']
 (out/'incremental.json').write_text(json.dumps(cache,indent=2)+'\n')
receipt={'source_hashes':expected_pins,'native_exact_app_rows':rows,'lifetime':lifetime,'legacy_parity':parity,'refusals':negative,'graph_module_incremental':cache,'private_holdout':'not accessed or executed'}
(out/'qualification.json').write_text(json.dumps(receipt,indent=2)+'\n')
print('PASS',len(rows),'original native app rows',len(lifetime),'tracked lifetime rows',len(negative),'refusals',len(parity),'legacy parity controls')


