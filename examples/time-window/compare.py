"""Compare the same complete native program with a per-window linear scan.
No compiler-specific optimization; this is an algorithm comparison."""
import json,pathlib,random,shutil,statistics,subprocess,sys,tempfile,time
src=pathlib.Path(__file__).resolve().parent
portal=pathlib.Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory()as tmp:
 root=pathlib.Path(tmp)
 for label in ('bounds','scan'):
  p=root/label
  shutil.copytree(src,p,ignore=shutil.ignore_patterns('.portal','__pycache__'))
  if label=='scan':
   f=p/'main.portal';s=f.read_text()
   start=s.index('  let begin:i64=');end=s.index('\n }',start)
   f.write_text(s[:start]+'''  var count:i64=0;
  for j in range(0,length(sorted)){
   let t:i64=get(sorted,j).timestamp;
   if t>=window.from && t<window.until{count=count+1;}
  }
  push(answer,count);'''+s[end:])
  subprocess.run([portal,'build'],cwd=p,check=True,stdout=subprocess.DEVNULL)
 binary=[root/x/'.portal/bin/time-window'for x in ('bounds','scan')]
 rng=random.Random(453381);results=[]
 for n,q in ((100,40),(1000,150),(5000,500),(12500,1000)):
  times=[rng.randrange(-100000,100001)for _ in range(n)]
  windows=[sorted([rng.randrange(-125000,125001),rng.randrange(-125000,125001)])for _ in range(q)]
  request=root/'request.json';request.write_text(json.dumps(dict(readings=[dict(timestamp=x,sensor='s')for x in times],windows=[{'from':a,'until':b}for a,b in windows])))
  want=[sum(a<=x<b for x in times)for a,b in windows]
  samples=[[],[]]
  for k in range(7):
   for idx in (range(2)if k%2==0 else (1,0)):
    start=time.perf_counter()
    r=subprocess.run([binary[idx],request],capture_output=True,timeout=60)
    samples[idx].append((time.perf_counter()-start)*1000)
    assert r.returncode==0 and json.loads(r.stdout)==want,(n,q,r.stderr)
  results.append(dict(rows=n,windows=q,bounds_ms=round(statistics.median(samples[0]),3),scan_ms=round(statistics.median(samples[1]),3)))
 print(json.dumps(dict(measurement='Seven alternating process-inclusive runs per algorithm, warm file cache; same sorting, I/O and JSON; same installed compiler',results=results),indent=2))
