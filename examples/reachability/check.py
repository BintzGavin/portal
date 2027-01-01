"""Independent BFS oracle with seeded networks, cycles and disconnected components."""
from collections import deque
from pathlib import Path
import json
import random
import subprocess
import sys
import tempfile

exe=Path(sys.argv[1] if len(sys.argv)>1 else ".portal/bin/reachability").resolve()
def oracle(n,edges,start):
    adj=[[] for _ in range(n)]
    for a,b in edges:adj[a].append(b)
    out=[-1]*n
    out[start]=0
    q=deque([start])
    while q:
        u=q.popleft()
        for v in adj[u]:
            if out[v]<0:out[v]=out[u]+1;q.append(v)
    return out
cases=[(1,[],0),(5,[(0,1),(1,2),(2,0),(0,2)],0),
       (8,[(3,4),(4,5),(5,4),(5,6),(3,4)],3)]
for seed in (1021,9733,19609,27143,65267,82883,223489):
    rng=random.Random(seed)
    n=rng.randrange(20,250)
    cases.append((n,[(rng.randrange(n),rng.randrange(n)) for _ in range(3*n)],rng.randrange(n)))
for n in (1000,5000,18000):
    cases.append((n,[(0,i) for i in range(1,n)]+[(i,i-1) for i in range(1,n)],0))
with tempfile.TemporaryDirectory()as tmp:
    f=Path(tmp)/"graph.json"
    for n,edges,start in cases:
        f.write_text(json.dumps(dict(nodes=n,start=start,edges=[dict(source=a,target=b) for a,b in edges])))
        r=subprocess.run([exe,f],capture_output=True,timeout=30)
        assert r.returncode==0 and json.loads(r.stdout)==oracle(n,edges,start), (r.returncode,r.stderr)
    for value in (dict(nodes=0,start=0,edges=[]),dict(nodes=2,start=2,edges=[]),
                  dict(nodes=2,start=0,edges=[dict(source=0,target=2)])):
        f.write_text(json.dumps(value))
        r=subprocess.run([exe,f],capture_output=True,timeout=10)
        assert r.returncode!=0 and not r.stdout
print(len(cases),"native graphs and three malformed controls passed")
