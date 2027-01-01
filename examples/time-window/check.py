"""Independent timestamp-window count, with unsorted input and duplicate keys."""
from pathlib import Path
import bisect,json,random,subprocess,sys,tempfile
exe=Path(sys.argv[1]if len(sys.argv)>1 else ".portal/bin/time-window").resolve()
rng=random.Random(887628);lo=-(1<<63);hi=(1<<63)-1
cases=[]
for n in (0,1,2,13,64,100,257,1000,2500,5000,12500):
 times=[rng.randrange(-3000,3000)if i%17 else rng.choice([lo,hi,0])for i in range(n)]
 windows=[(lo,lo),(lo,hi),(hi,hi),(-1,1)]
 windows += [tuple(sorted((rng.randrange(-4000,4000),rng.randrange(-4000,4000))))for _ in range(150)]
 cases.append((times,windows))
with tempfile.TemporaryDirectory()as tmp:
 f=Path(tmp)/"request.json"
 for v,windows in cases:
  f.write_text(json.dumps(dict(readings=[dict(timestamp=x,sensor="café-"+str(i%7))for i,x in enumerate(v)],windows=[{"from":a,"until":b}for a,b in windows]),ensure_ascii=False))
  sorted_=sorted(v);want=[bisect.bisect_left(sorted_,b)-bisect.bisect_left(sorted_,a)for a,b in windows]
  if len(v)<1000:assert want==[sum(a<=x<b for x in v)for a,b in windows]
  r=subprocess.run([exe,f],capture_output=True,timeout=30)
  assert r.returncode==0 and json.loads(r.stdout)==want,(len(v),r.returncode,r.stderr)
 for req in ({"readings":[],"windows":[{"from":5,"until":4}]},{"readings":[{"timestamp":"s","sensor":"x"}],"windows":[]},{"readings":[],"windows":[{"from":0}]}):
  f.write_text(json.dumps(req));r=subprocess.run([exe,f],capture_output=True,timeout=10)
  assert r.returncode!=0 and not r.stdout
print(len(cases),"native timestamp datasets,",sum(len(x[1])for x in cases),"actual query answers, three invalid controls passed")
