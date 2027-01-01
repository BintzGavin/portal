"""Compile and exercise the actual optional cached-build launcher."""
import json,os,pathlib,shutil,subprocess,sys,tempfile,time,statistics
P=pathlib.Path(sys.argv[1]).resolve()
def run(args,env=None):
 return subprocess.run(list(map(str,args)),capture_output=True,text=True,timeout=60,env=env)
def main():
 with tempfile.TemporaryDirectory(prefix='portal-native-cache-')as tmp:
  w=pathlib.Path(tmp);n=w/'portal-cache';root=w/'app';root.mkdir()
  r=run([P,'native-cache','--out',n]);assert r.returncode==0,r.stderr
  size=n.stat().st_size;original_helper=n.read_bytes()
  repeat=run([P,'native-cache','--out',n]);assert repeat.returncode!=0 and n.read_bytes()==original_helper
  (root/'portal.json').write_text(json.dumps(dict(name='app',edition='graph-v1',entry='main.portal',tests=[])))
  source=root/'main.portal'
  source.write_text('fn main()->i64{print_i64(42);return 0;}')
  out=root/'.portal/bin/app';receipt=root/'.portal/cached-full.json';guard=root/'.portal/cached-native.guard'
  def call(*args,hit=False,want='42',env=None,launcher=P,program=n):
   r=run([program,launcher,root,*args],env)
   assert r.returncode==0,(r.stdout,r.stderr)
   assert ('native receipt' in r.stdout)==hit,(r.stdout,r.stderr)
   assert subprocess.check_output([out],text=True)==want
  call();call(hit=True)
  original=out.read_bytes();t=out.stat().st_mtime_ns
  call(hit=True);assert out.stat().st_mtime_ns==t
  # Same-length source edit with original mtime; still cannot reuse.
  s=source.stat();source.write_text(source.read_text().replace('42','43'))
  os.utime(source,ns=(s.st_atime_ns,s.st_mtime_ns))
  call(want='43');call(hit=True,want='43')
  # New unseen source anywhere within the scanned project invalidates the guard.
  nested=root/'new';nested.mkdir();(nested/'extra.portal').write_text('fn unused()->i64{return 1;}')
  call(want='43');call(hit=True,want='43')
  (nested/'extra.portal').unlink();nested.rmdir()
  call(want='43');call(hit=True,want='43')
  call('gcc','Os',want='43');call('gcc','Os',hit=True,want='43')
  call(want='43');call(hit=True,want='43')
  env=dict(os.environ,PORTAL_TEST_NATIVE_GUARD='changed')
  call(want='43',env=env);call(hit=True,want='43',env=env)
  call(want='43');call(hit=True,want='43')
  out.chmod(0o644);call(want='43');call(hit=True,want='43')
  out.write_bytes(original);call(want='43');call(hit=True,want='43')
  guard.write_bytes(guard.read_bytes()[:-10]);call(want='43');call(hit=True,want='43')
  receipt.write_text('corrupt');call(want='43');call(hit=True,want='43')
  # A failed source edit won't run or publish the prior artifact as current.
  baseline=out.read_bytes();source.write_text('fn main()->i64{return nope;}')
  r=run([n,P,root]);assert r.returncode!=0 and 'native receipt'not in r.stdout and out.read_bytes()==baseline
  source.write_text('fn main()->i64{print_i64(43);return 0;}')
  call(want='43');call(hit=True,want='43')
  # Replacing a guard by a symlink can't mutate the target.
  other=w/'other';other.write_text('keep');guard.unlink();guard.symlink_to(other)
  r=run([n,P,root]);assert r.returncode!=0 and other.read_text()=='keep' and 'native receipt'not in r.stdout
  guard.unlink();call(want='43');call(hit=True,want='43')
  # Full Python and native cache commands should produce the same executable.
  samples=[[],[]]
  for k in range(9):
   for j in ([0,1]if k%2==0 else [1,0]):
    cmd=[P,'cached-build','--project',root]if j==0 else [n,P,root]
    z=time.perf_counter();r=run(cmd);samples[j].append((time.perf_counter()-z)*1000)
    assert r.returncode==0 and 'Reused 'in r.stdout and ('native receipt'in r.stdout)==(j==1),r
  print('verified native hits, all drift/failure controls and exact output; median ms Python/native',*[round(statistics.median(s),3)for s in samples],'helper bytes',size)
  # Source kit mutation must invalidate native guard; Python verifies and fails.
  sdk=w/'sdk';shutil.copytree(P.resolve().parents[1],sdk)
  new=sdk/'bin/portal';helper=w/'new-helper';r=run([new,'native-cache','--out',helper]);assert r.returncode==0,r.stderr
  call(want='43',launcher=new,program=helper);call(hit=True,want='43',launcher=new,program=helper)
  doc=sdk/'docs/SUPPORT.md';doc.write_text(doc.read_text()+'\nchanged\n')
  r=run([helper,new,root]);assert r.returncode!=0 and 'native receipt'not in r.stdout
  print('copied SDK mutation rejected')
if __name__=='__main__':main()
