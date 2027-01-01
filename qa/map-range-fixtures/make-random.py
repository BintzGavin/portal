import random,bisect,pathlib,hashlib,json
P=pathlib.Path(__file__).resolve().parent
r=random.Random(5378321)
keys=[b"",b"\x00",b"\xff",b"a\x00z",b"a\xff"]+[f"{i%31:02}/r{i:05}/é".encode()+([b"\x00",b"\xff",b""][i%3]) for i in range(1800)]
keys+=[b"long/"+bytes([253])*1024+str(i).encode() for i in range(30)]
d={};ops=[];out=[];queries=0
def store(op,k):
 value=r.randbytes(11).hex().encode()+b"\x00\xff"
 ops.append(b"\t".join((op,k,value)))
 if op==b"A":
  present=k in d;out.append(b"A0\n" if present else b"A1\n")
  if present:return
 d[k]=value
def query(a,b):
 global queries
 queries+=1;ops.append(b"\t".join((b"Q",a,b)))
 match=sorted(k for k in d if a<=k<b)
 out.append(b"Q"+str(len(match)).encode()+b"\n")
 out.extend(k+b"\t"+d[k]+b"\n" for k in match)
for i,k in enumerate(keys[:900]):store(b"S",k)
for i in range(2400):
 k=r.choice(keys);n=r.randrange(4)
 if n==0:store(b"S",k)
 elif n==1:store(b"A",k)
 elif n==2:
  ops.append(b"D\t"+k);out.append(b"D1\n" if k in d else b"D0\n");d.pop(k,None)
 else:
  a,b=r.choice(keys),r.choice(keys)
  if i%5:a,b=sorted((a,b))
  query(a,b)
 if i%29==0:query(b"",b"\xff\xff")
query(b"",b"\xff\xff");query(b"",b"");query(b"z",b"a")
data=b"\n".join(ops);oracle=b"".join(out)
(P/"randomized.in").write_bytes(data);(P/"randomized.want").write_bytes(oracle)
(P/"binary-key").write_bytes(b"\xff\x00"+bytes(range(256))*1025)
(P/"randomized.json").write_text(json.dumps({"seed":5378321,"ops":len(ops),"queries":queries,"input_sha256":hashlib.sha256(data).hexdigest(),"oracle_sha256":hashlib.sha256(oracle).hexdigest(),"output_bytes":len(oracle)},indent=2)+"\n")
