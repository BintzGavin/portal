"""Run a persistent application against a separate Python FIFO model."""
import concurrent.futures,collections,importlib.util,pathlib,random,tempfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('native',ROOT/'qa/bitwise-native.py')
b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
class Model:
 def __init__(self):self.jobs={};self.takes={};self.pending=collections.deque()
 def submit(self,i,v):
  if i in self.jobs:
   if self.jobs[i]!=v:return None
  else:self.jobs[i]=v;self.pending.append(i)
  return (i,v)
 def take(self,i):
  if i not in self.takes:
   j=self.pending.popleft() if self.pending else 0
   self.takes[i]=(j,self.jobs[j]) if j else (0,0)
  return self.takes[i]
def verify(exe,path,op,*args,expected=None):
 r=b.run([exe,path,op,*args])
 if expected is None:assert r.returncode!=0 and not r.stdout,(op,args,r)
 else:assert r.returncode==0 and tuple(map(int,r.stdout.split()))==expected,(op,args,expected,r)
 return r
def cohort(exe,path,seed):
 m=Model();rng=random.Random(seed)
 # Initial empty take must remain empty after jobs enter.
 verify(exe,path,'take',1,expected=m.take(1))
 verify(exe,path,'submit',1,7,expected=m.submit(1,7))
 verify(exe,path,'take',1,expected=m.take(1))
 for _ in range(120):
  op=rng.choice(('submit','submit','take','count'));i=rng.randrange(1,31)
  if op=='submit':
   v=rng.choice((-2**63,2**63-1,-5,0,4,7));expected=m.submit(i,v)
   old=path.read_bytes()
   verify(exe,path,op,i,v,expected=expected)
   if expected is None:assert path.read_bytes()==old
  elif op=='take':verify(exe,path,op,i,expected=m.take(i))
  else:verify(exe,path,op,expected=(len(m.pending),))
 # Drain and prove that loss of the client reply doesn't cause duplicate removal.
 for i in range(100,133):
  answer=m.take(i);r=b.run([exe,path,'take',i]);assert r.returncode==0
  verify(exe,path,'take',i,expected=answer)
 verify(exe,path,'count',expected=(0,))
 return len(m.jobs),len(m.takes)
def parallel(exe,path):
 def submit(n):return verify(exe,path,'submit',n,-n,expected=(n,-n))
 with concurrent.futures.ThreadPoolExecutor(max_workers=8)as pool:
  list(pool.map(submit,range(1,41)))
  list(pool.map(submit,range(1,41)))
 verify(exe,path,'count',expected=(40,))
 # Actual lock serialization's chosen FIFO order is persisted explicitly.
 fields=list(map(int,path.read_text().split()));jobs=[tuple(fields[i+1:i+3])for i in range(0,len(fields),4)]
 assert len(jobs)==40 and set(jobs)=={(n,-n)for n in range(1,41)}
 def take(n):
  r=b.run([exe,path,'take',n]);assert r.returncode==0
  return tuple(map(int,r.stdout.split()))
 with concurrent.futures.ThreadPoolExecutor(max_workers=8)as pool:
  result=list(pool.map(take,range(1,41)))
  retry=list(pool.map(take,range(1,41)))
 assert retry==result and set(result)==set(jobs)
 fields=list(map(int,path.read_text().split()))
 assert [tuple(fields[i+2:i+4])for i in range(160,len(fields),4)]==jobs
 verify(exe,path,'count',expected=(0,))
def corruption(exe,path):
 bad=['1 1 0','1 1 5 0 1 1 6 0','2 1 7 8','1 1 5 0 2 1 1 6','3 1 0 0','1 0 2 0','1 1 nope 0','1 1 2 3','2 1 0 0 2 1 0 0','1 1 5 0 2 1 0 0','1 2 5 0 1 3 6 0 2 1 3 6']
 for text in bad:
  path.write_text(text);old=path.read_bytes()
  verify(exe,path,'submit',22,4);assert path.read_bytes()==old
 return len(bad)
def main():
 with tempfile.TemporaryDirectory()as tmp:
  d=pathlib.Path(tmp);exe=d/'queue'
  for i,mode in enumerate(('ordinary','graph','typed')):
   r=b.build(ROOT/'examples/durable-queue/main.portal',exe,mode);assert r.returncode==0,(mode,r.stderr)
   n=cohort(exe,d/(mode+'-model'),91741+i)
   parallel(exe,d/(mode+'-parallel'));bad=corruption(exe,d/(mode+'-bad'))
   print(mode, '190+ model/retry calls;',n,'unique IDs; 80 concurrent submissions + 80 takes/retries; 11 corrupt histories rejected; FIFO replay passed')
if __name__=='__main__':main()
