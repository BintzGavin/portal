import json,hashlib,heapq,random,sys,subprocess,tempfile,time,statistics
from pathlib import Path
root=Path(__file__).resolve().parent
cases=[]
def oracle(n,edges,start):
 adjacency=[[] for _ in range(n)]
 for u,v,w in edges: adjacency[u].append((v,w))
 d=[None]*n; d[start]=0; q=[(0,start)]
 while q:
  cost,u=heapq.heappop(q)
  if d[u]!=cost:continue
  for v,w in adjacency[u]:
   c=cost+w
   if d[v] is None or c<d[v]:d[v]=c;heapq.heappush(q,(c,v))
 return [-1 if v is None else v for v in d]
for i,(n,edges,start) in enumerate([(1,[],0),(5,[(0,1,8),(0,2,1),(2,1,1),(1,3,0)],0),(3,[(0,1,9),(0,1,3),(1,2,0),(2,0,1)],0),(4,[(0,1,1)],3)]):
 cases.append({'input':{'nodes':n,'start':start,'edges':[{'source':u,'target':v,'cost':w} for u,v,w in edges]},'expected':oracle(n,edges,start)})
for seed in [1093,6007,24719,37781,83177,131071,524287]:
 r=random.Random(seed);n=r.randrange(10,100);edges=[(r.randrange(n),r.randrange(n),r.randrange(0,1000)) for _ in range(n*6)];s=r.randrange(n)
 cases.append({'input':{'nodes':n,'start':s,'edges':[{'source':u,'target':v,'cost':w} for u,v,w in edges]},'expected':oracle(n,edges,s)})
args=[{'nodes':0,'start':0,'edges':[]},{'nodes':1,'start':1,'edges':[]},{'nodes':2,'start':0,'edges':[{'source':0,'target':2,'cost':1}]},{'nodes':2,'start':0,'edges':[{'source':0,'target':1,'cost':-1}]}]
for x in args:cases.append({'input':x,'error':1})
# The first 15 cases were frozen before either Portal implementation was written.
encoded=json.dumps(cases,separators=(',',':'))+'\n'
assert hashlib.sha256(encoded.encode()).hexdigest()=='2947456bbf9c4c16220c0e2342536b9033feb2667bd2fb09ba55e787b1f002ee'
exe=root/'.portal/bin/route'
with tempfile.TemporaryDirectory(prefix='portal-route-') as temporary:
 path=Path(temporary)/'network.json'
 def execute(network,expected=None,error=0):
  path.write_text(json.dumps(network))
  started=time.perf_counter()
  run=subprocess.run([str(exe),str(path)],capture_output=True,text=True,timeout=30)
  elapsed=(time.perf_counter()-started)*1000
  assert run.returncode==error,(run.returncode,run.stdout,run.stderr)
  if error==0:assert json.loads(run.stdout)==expected,run.stdout
  return elapsed
 for case in cases:
  execute(case['input'],case.get('expected'),case.get('error',0))
 print('15 frozen correctness cases passed')
 for n in (500,2000,6000):
  r=random.Random(6127+n)
  edges=[(i,(i+1)%n,17) for i in range(n)]+[(r.randrange(n),r.randrange(n),r.randrange(0,1000)) for _ in range(n*4)]
  data={'nodes':n,'start':0,'edges':[{'source':a,'target':b,'cost':c} for a,b,c in edges]}
  expected=oracle(n,edges,0)
  durations=[execute(data,expected) for _ in range(5)]
  print(f'{n} vertices, {len(edges)} edges: 5/5 oracle matches, median {statistics.median(durations):.2f} ms')
 path.write_text('{')
 assert subprocess.run([str(exe),str(path)],capture_output=True,timeout=30).returncode==1
 assert subprocess.run([str(exe),str(path)+'.missing'],capture_output=True,timeout=30).returncode==1
 assert subprocess.run([str(exe)],capture_output=True,timeout=30).returncode==1
 print('Malformed JSON, missing file, and missing argument rejected')
print(f'Native binary: {exe.stat().st_size} bytes')
