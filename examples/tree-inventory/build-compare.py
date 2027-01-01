"""Measure direct native builds on fresh local DBs and repeated builds, with no network."""
import json,os,pathlib,subprocess,sys,tempfile,time,statistics,shutil
HERE=pathlib.Path(__file__).resolve().parent
def main():
 if len(sys.argv)!=4:raise SystemExit('usage: build-compare.py PORTAL BLOOD CLANG')
 portal,blood,clang=[str(pathlib.Path(p).resolve(strict=True))for p in sys.argv[1:]]
 # Callers choose an already installed Blood 0.0.28 and compatible Clang.
 env=dict(os.environ,BLOOD_CC=clang)
 with tempfile.TemporaryDirectory(prefix='tree-build-')as temp:
  w=pathlib.Path(temp);cold=[[],[]];warm=[[],[]]
  for k in range(3):
   for j in ([0,1]if k%2==0 else [1,0]):
    db=w/f'{j}-{k}-db';exe=w/f'{j}-{k}-exe'
    cwd=HERE if j==0 else HERE/'blood'
    cmd=[portal,'compiler','build',HERE/'main.portal','--cc',clang,'--opt','O2','-o',exe]if j==0 else [blood,'--db',db,'build','--offline','--release','--opt','2','-o',exe]
    for samples in (cold,warm):
     t=time.perf_counter()
     p=subprocess.run(cmd,cwd=cwd,env=env,capture_output=True,timeout=90)
     samples[j].append(round((time.perf_counter()-t)*1000,2))
     assert p.returncode==0,(p.returncode,p.stderr)
     assert exe.is_file()
  print(json.dumps(dict(order=['Portal/Clang','Blood/Clang'],freshLocalDb=cold,repeatSameDb=warm,medianFresh=[statistics.median(x)for x in cold],medianRepeat=[statistics.median(x)for x in warm]),indent=2))
  # Separately show the supported resident GNU graph session. It is not the
  # same invocation/build mode as the direct Clang comparison above.
  app=w/'app';app.mkdir();shutil.copyfile(HERE/'main.portal',app/'main.portal')
  (app/'portal.json').write_text(json.dumps(dict(name='inventory',edition='graph-v1',entry='main.portal',tests=[])))
  a=subprocess.Popen([portal,'build-session','--workspace',w,'--graph-full','--preview','--cc','gcc'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
  samples=[]
  try:
   for i in range(7):
    t=time.perf_counter()
    a.stdin.write(json.dumps(dict(id=i+1,project='app',opt='O2'))+'\n');a.stdin.flush()
    r=json.loads(a.stdout.readline())
    assert r['status']=='ok',r
    elapsed=round((time.perf_counter()-t)*1000,3)
    samples.append(dict(ms=elapsed,reused=r['cache']['executable_reused']))
   assert all(x['reused']for x in samples[1:])
   a.stdin.write('{"quit":true}\n');a.stdin.flush()
   a.stdin.close();assert a.wait(timeout=15)==0
  finally:
   if a.poll() is None:a.kill();a.wait()
  print(json.dumps(dict(residentPortalGcc=samples,medianHit=statistics.median(x['ms']for x in samples[1:])),indent=2))
if __name__=='__main__':main()
