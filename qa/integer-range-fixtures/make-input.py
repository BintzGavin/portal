import random,hashlib,json,pathlib
root=pathlib.Path(__file__).resolve().parent
def build(name):
 rng=random.Random(80361 if name=='timeline' else 74013);keys=[-(1<<63),(1<<63)-1,-1,0,1]+[rng.randrange(-100000,100000) for _ in range(600)]
 d={};data=[];out=[]
 def put(k,op):
  n=rng.randrange(-1000,1000);label='item-'+str(rng.randrange(10000))
  data.append(f'{op}\t{k}\t{n}' if name=='timeline' else f'{op}\t{k}\t{label}\t{n}')
  if op=='A':
   out.append('A0\n' if k in d else 'A1\n')
   if k in d:return
  d[k]=(label,n)
 def query(lo,hi):
  data.append(f'Q\t{lo}\t{hi}');ids=[k for k in sorted(d) if lo<=k<hi]
  if name=='timeline':out.append(f'{len(ids)}:{sum(d[k][1] for k in ids)}\n')
  else:
   out.append(f'Q{len(ids)}\n');out.extend(f'{k}:{d[k][0]}:{d[k][1]}\n' for k in ids)
 query(-5,5)
 for k in keys[:250]:put(k,'S')
 for i in range(2100):
  k=rng.choice(keys);n=rng.randrange(5)
  if n==0:put(k,'S')
  elif n==1:put(k,'A' if name=='inventory' else 'S')
  elif n==2:
   data.append(f'D\t{k}')
   if name=='inventory':out.append('D1\n' if k in d else 'D0\n')
   d.pop(k,None)
  else:query(k,rng.choice(keys))
 for lo,hi in [(keys[0],keys[1]),(-1,1),(0,0),(1,-1),(keys[1],keys[1]),(keys[0],keys[0]+1)]:query(lo,hi)
 raw='\n'.join(data).encode();want=''.join(out).encode()
 (root/(name+'.in')).write_bytes(raw);(root/(name+'.want')).write_bytes(want)
 return dict(ops=len(data),queries=sum(x.startswith('Q') for x in data),input=hashlib.sha256(raw).hexdigest(),output=hashlib.sha256(want).hexdigest())
print(json.dumps({n:build(n) for n in ('timeline','inventory')},indent=2))
