"""Signed ordered map queries: frozen native applications and compatibility."""
import argparse,pathlib,subprocess,tempfile,sys,shutil,json
p=argparse.ArgumentParser();p.add_argument('portal',type=pathlib.Path);p.add_argument('--baseline',type=pathlib.Path,required=True);p.add_argument('--cc',required=True);a=p.parse_args()
P=a.portal.resolve();B=a.baseline.resolve();F=pathlib.Path(__file__).resolve().parent/'integer-range-fixtures'
def run(*args,code=0):
 r=subprocess.run(list(map(str,args)),capture_output=True,timeout=180);assert r.returncode==code,(args,r.returncode,r.stderr[-2000:]);return r
with tempfile.TemporaryDirectory()as td:
 w=pathlib.Path(td)
 for f in F.iterdir():shutil.copyfile(f,w/f.name)
 assert json.loads(run(sys.executable,'-B',w/'make-input.py').stdout)==json.loads((w/'manifest.json').read_text())
 cases=['timeline','inventory'];exe=w/'out'
 for mode in [[],['--callables'],['--edition','graph-v1']]:
  for f in cases:
   src=w/(f+'.portal')
   assert b'map_range_keys requires string keys' in run(B,'compiler',*mode,'check',src,code=1).stderr
   run(P,'compiler',*mode,'build',src,'--cc',a.cc,'-o',exe)
   out=run(exe,w/(f+'.in'));assert out.stdout==(w/(f+'.want')).read_bytes() and not out.stderr
  s=w/'control.portal'
  s.write_text('fn main()->i64{let m:map<i64,str>=map_new<i64,str>();map_store(m,-9,"old");map_store(m,0,"x");map_store(m,4,"y");let saved:vec<i64>=map_range_keys(m,-9,5);arena{let gone:bool=map_erase(m,0);map_store(m,2,"z");map_store(m,-9,"new");let keys:vec<i64>=map_range_keys(m,-9,5);if length(keys)!=3||get(keys,0)!=-9||get(keys,1)!=2||get(keys,2)!=4||!gone{return 1;}}if length(saved)!=3||get(saved,1)!=0{return 2;}return 0;}')
  run(P,'compiler',*mode,'build',s,'--cc',a.cc,'-o',exe);run(exe)
  s.write_text('fn main()->i64{let m:map<i64,str>=map_new<i64,str>();map_store(m,-9,"old");let keys:vec<i64>=map_keys(m);return 0;}')
  assert run(P,'compiler',*mode,'emit-c',s).stdout==run(B,'compiler',*mode,'emit-c',s).stdout
  s.write_text('fn map_range_keys(n:i64)->i64{return n+1;}fn main()->i64{return map_range_keys(0)-1;}')
  assert run(P,'compiler',*mode,'emit-c',s).stdout==run(B,'compiler',*mode,'emit-c',s).stdout
  run(P,'compiler',*mode,'build',s,'--cc',a.cc,'-o',exe);run(exe)
  s.write_text('fn main()->i64{let m:map<i64,str>=map_new<i64,str>();return length(map_range_keys(m,"a","z"));}')
  assert b'expected i64, got str' in run(P,'compiler',*mode,'check',s,code=1).stderr
  print(mode,'two frozen native applications, independent owner/snapshot, invalid type, exact legacy C PASS',flush=True)
 for mode in [[],['--edition','graph-v1']]:
  main=w/'main.portal';helper=w/'helper.portal';cache=w/('cache-'+str(len(mode)))
  main.write_text('use "helper.portal" as h;fn main()->i64{let m:map<i64,i64>=map_new<i64,i64>();map_store(m,1,9);map_store(m,2,7);return h::report(m);}')
  helper.write_text('pub fn report(m:map<i64,i64>)->i64{let v:vec<i64>=map_range_keys(m,1,2);print_i64(length(v));return 0;}')
  cmd=(P,'compiler',*mode,'build',main,'--cc',a.cc,'-o',exe,'--incremental-dir',cache)
  cold=json.loads(run(*cmd).stdout.splitlines()[0]);assert cold['compiled'] and run(exe).stdout==b'1'
  assert not json.loads(run(*cmd).stdout.splitlines()[0])['compiled']
  helper.write_text(helper.read_text().replace('map_range_keys(m,1,2)','map_keys(m)'))
  changed=json.loads(run(*cmd).stdout.splitlines()[0]);assert set(changed['compiled'])==set(cold['compiled']) and run(exe).stdout==b'2'
  print(mode,'imported range layout edit invalidation and exact warm reuse PASS',flush=True)
 api=json.loads(run(P,'api','--builtin','--format','json','map_range_keys').stdout)['matches'][0]
 assert any(x['syntax']=='map_range_keys(m: map<i64,T>, low: i64, high: i64) -> vec<i64>' for x in api['forms']) and api['effect_categories']==['mutable_collection']
