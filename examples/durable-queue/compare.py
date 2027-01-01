"""Equivalent local FIFO applications, measured only after output verification."""
import importlib.util,json,os,pathlib,random,shutil,statistics,subprocess,sys,tempfile,time
HERE=pathlib.Path(__file__).resolve().parent
ROOT=HERE.parents[1]
spec=importlib.util.spec_from_file_location('queue',ROOT/'qa/durable-queue.py')
q=importlib.util.module_from_spec(spec);spec.loader.exec_module(q)
def run(args,**kw):return subprocess.run(list(map(str,args)),capture_output=True,timeout=120,**kw)
def timed(args,**kw):
 start=time.perf_counter_ns();r=run(args,**kw);return r,(time.perf_counter_ns()-start)/1e6
def main():
 if len(sys.argv)!=4:raise SystemExit('usage: compare.py PORTAL BLOOD CLANG')
 portal,blood,clang=map(lambda p:str(pathlib.Path(p).resolve(strict=True)),sys.argv[1:])
 env=dict(os.environ,BLOOD_CC=clang)
 with tempfile.TemporaryDirectory(prefix='local-fifo-')as temp:
  d=pathlib.Path(temp)
  # Freeze one independently modeled workload and large immutable count inputs.
  m=q.Model();rng=random.Random(202701010345)
  ops=[]
  for i in range(1,41):
   x=rng.randrange(-2**63,2**63);ops.append(('submit',(i,x),m.submit(i,x)))
  for i in range(1,41):ops.append(('take',(i,),m.take(i)))
  for i in range(1,11):ops.append(('take',(i,),m.take(i)))
  ops.append(('count',(),(0,)))
  fixtures=[]
  for n in (100,1000,10000,50000):
   p=d/f'history-{n}';p.write_text(''.join(f'1 {i+1} {rng.randrange(-2**63,2**63)} 0\n'for i in range(n)))
   fixtures.append((p,n))
  cold=[[],[]];warm=[[],[]];bins=[None,None]
  for repeat in range(3):
   for i in (0,1)if repeat%2==0 else(1,0):
    out=d/f'app-{i}-{repeat}'
    cmd=[portal,'compiler','build',HERE/'main.portal','--cc',clang,'--opt','O2','-o',out] if i==0 else [blood,'--db',d/f'blood-db-{repeat}','build','--offline','--release','--opt','2','-o',out]
    cwd=HERE if i==0 else HERE/'blood'
    for group in (cold,warm):
     r,ms=timed(cmd,cwd=cwd,env=env);assert r.returncode==0,(i,r.stderr)
     group[i].append(round(ms,3))
    bins[i]=out
  for exe in bins:
   r=run([shutil.which('strip'),exe]);assert r.returncode==0,r.stderr
  # The identical existing Python behavioral oracle challenges both binaries.
  for i,exe in enumerate(bins):
   q.cohort(exe,d/f'model{i}',91741);q.parallel(exe,d/f'concurrent{i}');q.corruption(exe,d/f'corrupt{i}')
  # Real cross-language use of the very same queue, not merely two oracles.
  shared=d/'shared'
  for j,(kind,args,want) in enumerate(ops):
   q.verify(bins[j%2],shared,kind,*args,expected=want)
  # Same serial workload, same operations and independent expected output.
  serial=[[],[]];snapshots=[]
  for repeat in range(3):
   for i in (0,1)if repeat%2==0 else(1,0):
    path=d/f'work-{i}-{repeat}';start=time.perf_counter_ns()
    for kind,args,want in ops:q.verify(bins[i],path,kind,*args,expected=want)
    serial[i].append(round((time.perf_counter_ns()-start)/1e6,3))
    snapshots.append(path.read_bytes())
    assert path.stat().st_mode&0o777==0o600
  assert all(x==shared.read_bytes()for x in snapshots)
  # Count reads the whole snapshot, no write, and input size changes.
  count=[]
  for path,n in fixtures:
   samples=[[],[]];before=path.read_bytes()
   for repeat in range(7):
    for i in (0,1)if repeat%2==0 else(1,0):
     r,ms=timed([bins[i],path,'count']);assert r.returncode==0 and int(r.stdout)==n,(i,n,r)
     samples[i].append(round(ms,3))
   assert path.read_bytes()==before
   count.append(dict(records=n,size=len(before),samplesMs=samples,medianMs=[round(statistics.median(x),3)for x in samples]))
  result=dict(languages=['Portal','Blood'],compiler=[run([portal,'--version','--json']).stdout.decode().strip(),run([blood,'--version'],env=env).stdout.decode().strip()],clang=run([clang,'--version']).stdout.decode().splitlines()[0],strippedBytes=[x.stat().st_size for x in bins],freshBuildMs=cold,unchangedBuildMs=warm,serial91OperationMs=serial,count=count,serialOperations=len(ops),crossLanguageOperations=len(ops),perLanguage={'modelRetry':190,'concurrentProcesses':160,'corruptHistories':11},scope='stable private ASCII local snapshots; no crash or I/O fault injection, no distributed execution; repeated builds include driver startup; serial times include subprocess startup, synced writes and oracle assertions')
  print(json.dumps(result,indent=2))
if __name__=='__main__':main()
