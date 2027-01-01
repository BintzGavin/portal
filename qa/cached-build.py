"""Native cross-process cache controls for trusted single-writer graph projects."""
import json,os,pathlib,shutil,subprocess,sys,tempfile,time,statistics
P=pathlib.Path(sys.argv[1]).resolve()
def call(root,*args,env=None):
 return subprocess.run([P,'cached-build','--project',root,*args],capture_output=True,text=True,timeout=60,env=env)
def ok(root,args=(),*,reused=False,expected='42',env=None):
 r=call(root,*args,env=env)
 assert r.returncode==0,(r.returncode,r.stdout,r.stderr)
 assert ('Reused 'in r.stdout)==reused,(r.stdout,r.stderr)
 assert subprocess.check_output([root/'.portal/bin/app'],text=True,timeout=10)==expected
 return r
def main():
 with tempfile.TemporaryDirectory(prefix='portal-cache-')as tmp:
  w=pathlib.Path(tmp);root=w/'app';root.mkdir()
  (root/'portal.json').write_text(json.dumps(dict(name='app',edition='graph-v1',entry='main.portal',tests=[])))
  source=root/'main.portal';module=root/'calc.portal'
  module.write_text('pub fn answer()->i64{return 42;}')
  source.write_text('use "calc.portal" as calc;fn main()->i64{print_i64(calc::answer());return 0;}')
  out=root/'.portal/bin/app';receipt=root/'.portal/cached-full.json'
  ok(root)
  assert receipt.is_file()
  original=out.read_bytes();stamp=out.stat().st_mtime_ns
  ok(root,reused=True);assert out.stat().st_mtime_ns==stamp
  measurements=[]
  for i in range(7):
   t=time.perf_counter();ok(root,reused=True);measurements.append((time.perf_counter()-t)*1000)
  module.write_text('pub fn answer()->i64{return 43;}');ok(root,expected='43');ok(root,reused=True,expected='43')
  source.write_text('use "calc.portal" as calc;fn main()->i64{print_i64(calc::answer()+1);return 0;}')
  ok(root,expected='44');ok(root,reused=True,expected='44')
  stamp=out.stat().st_mtime_ns
  ok(root,('--opt','Os'),expected='44');ok(root,('--opt','Os'),reused=True,expected='44')
  ok(root,expected='44');assert out.stat().st_mtime_ns!=stamp
  env=dict(os.environ,PORTAL_CACHE_TEST_PROBE='changed')
  ok(root,expected='44',env=env);ok(root,reused=True,expected='44',env=env)
  ok(root,expected='44');ok(root,reused=True,expected='44')
  # A changed mode or executable cannot masquerade as a cache hit.
  out.chmod(0o644);ok(root,expected='44');ok(root,reused=True,expected='44')
  out.write_bytes(original);ok(root,expected='44');ok(root,reused=True,expected='44')
  receipt.write_text('invalid json');ok(root,expected='44');ok(root,reused=True,expected='44')
  incomplete=json.loads(receipt.read_text());incomplete['sdk_paths']={};receipt.write_text(json.dumps(incomplete))
  ok(root,expected='44');ok(root,reused=True,expected='44')
  prior=out.read_bytes();source.write_text('fn main()->i64{return nonsense;}')
  r=call(root);assert r.returncode!=0 and 'Reused 'not in r.stdout and out.read_bytes()==prior
  source.write_text('use "calc.portal" as calc;fn main()->i64{print_i64(calc::answer()+1);return 0;}')
  ok(root,reused=True,expected='44')
  # Cache and output links cannot make the tool modify other files.
  external=w/'external';external.write_text('KEEP')
  receipt.unlink();receipt.symlink_to(external)
  r=call(root);assert r.returncode!=0 and external.read_text()=='KEEP'
  receipt.unlink();ok(root,expected='44')
  out.unlink();out.symlink_to(external)
  r=call(root);assert r.returncode!=0 and external.read_text()=='KEEP'
  out.unlink();ok(root,expected='44')
  # A modified SDK must not reuse a receipt or overwrite last good output.
  copy=w/'sdk';shutil.copytree(P.resolve().parents[1],copy)
  launcher=copy/'bin/portal'
  command=[launcher,'cached-build','--project',root]
  r=subprocess.run(command,capture_output=True,text=True,timeout=60);assert r.returncode==0,r.stderr
  r=subprocess.run(command,capture_output=True,text=True,timeout=60);assert r.returncode==0 and 'Reused 'in r.stdout,r.stderr
  last=out.read_bytes()
  doc=copy/'docs/SUPPORT.md';doc.write_text(doc.read_text()+'\nmodified SDK\n')
  r=subprocess.run(command,capture_output=True,text=True,timeout=60)
  assert r.returncode!=0 and out.read_bytes()==last and 'Reused 'not in r.stdout,(r.stdout,r.stderr)
  print('native cross-process hit, source/module/profile/env drift, damaged output/receipt, failed build, symlink controls PASS')
  print('cached CLI plus actual executable median ms:',round(statistics.median(measurements),3))
if __name__=='__main__':main()
