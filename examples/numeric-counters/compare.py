"""Measure map representation on two ordinary applications, not a microbenchmark."""
import importlib.util,json,os,pathlib,random,statistics,subprocess,sys,tempfile,time,shutil
HERE=pathlib.Path(__file__).resolve().parent
ROOT=HERE.parents[1];QUEUE=ROOT/'examples/durable-queue'
spec=importlib.util.spec_from_file_location('queue',ROOT/'qa/durable-queue.py')
q=importlib.util.module_from_spec(spec);spec.loader.exec_module(q)
def run(args,**kw):return subprocess.run(list(map(str,args)),capture_output=True,timeout=120,**kw)
def median(xs):return round(statistics.median(xs),3)
def timing(exe,args,want):
 start=time.perf_counter_ns();r=run([exe,*args]);elapsed=(time.perf_counter_ns()-start)/1e6
 assert r.returncode==0 and r.stdout==want,(exe,r.stderr,r.stdout[:80]);return round(elapsed,3)
def main():
 if len(sys.argv)!=4:raise SystemExit('usage: compare.py PORTAL BLOOD CLANG')
 portal,blood,clang=[str(pathlib.Path(x).resolve(strict=True))for x in sys.argv[1:]]
 env=dict(os.environ,BLOOD_CC=clang)
 with tempfile.TemporaryDirectory(prefix='numeric-apps-')as temp:
  d=pathlib.Path(temp);rng=random.Random(109842017)
  # Fixed independent workloads: varied distinct IDs and repeated IDs, including signed extremes.
  counter_cases=[]
  lo=-2**63;hi=2**63-1
  for n,kinds in ((1000,100),(50000,5000),(50000,50000),(200000,20000)):
   keys=[lo,hi,0,*[rng.randrange(lo,hi+1)for _ in range(kinds-3)]]
   rows=[(rng.choice(keys),rng.randrange(-10000,10001))for _ in range(n)]
   model={}
   for k,v in rows:model[k]=model.get(k,0)+v
   body=''.join(f'{k} {v}\n'for k,v in rows).encode()
   path=d/f'counter-{n}-{kinds}';path.write_bytes(body)
   expected=(''.join(f'{k} {model[k]}\n'for k in sorted(model))+'rejected 0\n').encode()
   counter_cases.append((path,n,len(model),expected))
  queue_cases=[]
  for n in (100,1000,10000,50000):
   path=d/f'queue-{n}';path.write_text(''.join(f'1 {i+1} {rng.randrange(lo,hi+1)} 0\n'for i in range(n)))
   queue_cases.append((path,n,f'{n}\n'.encode()))
  queue_bins=[];counter_bins=[]
  for file,group in [(QUEUE/'main.portal',queue_bins),(QUEUE/'integer-keys.portal',queue_bins),(HERE/'string-keys.portal',counter_bins),(HERE/'main.portal',counter_bins)]:
   exe=d/f'app-{len(queue_bins)}-{len(counter_bins)}';r=run([portal,'compiler','build',file,'--cc',clang,'--opt','O2','-o',exe]);assert r.returncode==0,r.stderr
   group.append(exe)
  exe=d/'blood-queue';r=run([blood,'--db',d/'blood-db','build','--offline','--release','--opt','2','-o',exe],env=env,cwd=QUEUE/'blood');assert r.returncode==0,r.stderr
  queue_bins.append(exe)
  for exe in queue_bins+counter_bins:
   r=run([shutil.which('strip'),exe]);assert r.returncode==0,r.stderr
  # Check exact actual application outcomes against the prior independent model.
  for i,exe in enumerate(queue_bins):
   q.cohort(exe,d/f'model-{i}',91741);q.parallel(exe,d/f'parallel-{i}');q.corruption(exe,d/f'bad-{i}')
  # Same durable queue shared by old representation, native integer map and Blood.
  shared=d/'shared';model=q.Model()
  for i in range(1,41):q.verify(queue_bins[i%3],shared,'submit',i,-i,expected=model.submit(i,-i))
  for i in range(1,41):q.verify(queue_bins[i%3],shared,'take',i,expected=model.take(i))
  for i in range(1,11):q.verify(queue_bins[(i+1)%3],shared,'take',i,expected=model.take(i))
  q.verify(queue_bins[0],shared,'count',expected=(0,))
  def measures(cases,bins,queue=False):
   result=[]
   for path,n,k,want in ((p,n,n,w)for p,n,w in cases)if queue else cases:
    samples=[[]for _ in bins];original=path.read_bytes()
    for repeat in range(7):
     order=list(range(len(bins)));order=order[repeat%len(bins):]+order[:repeat%len(bins)]
     for i in order:samples[i].append(timing(bins[i],[path,'count']if queue else[path],want))
    assert path.read_bytes()==original
    result.append(dict(rows=n,distinctKeys=k,inputBytes=len(original),samplesMs=samples,medianMs=[median(xs)for xs in samples]))
   return result
  result=dict(portalVersion=run([portal,'--version','--json']).stdout.decode().strip(),bloodVersion=run([blood,'--version'],env=env).stdout.decode().strip(),clang=run([clang,'--version']).stdout.decode().splitlines()[0],queueOrder=['Portal string keys','Portal integer keys','Blood integer keys'],counterOrder=['Portal string keys','Portal integer keys'],strippedQueueBytes=[p.stat().st_size for p in queue_bins],strippedCounterBytes=[p.stat().st_size for p in counter_bins],queue=measures(queue_cases,queue_bins,True),counters=measures(counter_cases,counter_bins),crossClientOperations=91,oraclePerQueue={'modelRetry':190,'concurrentProcesses':160,'corruptHistories':11},scope='Warm OS cache, actual process startup, full file parse/map/output. Counter outputs verified against independent Python, queue unchanged bytes and exact counts. No compiler tuning or power-loss injection. Counter legacy map keeps a vector of accepted keys, both sort signed output. No total peak memory measurement.')
  print(json.dumps(result,indent=2))
if __name__=='__main__':main()
