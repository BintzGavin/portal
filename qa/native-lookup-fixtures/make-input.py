import pathlib,random,struct,json,bisect,hashlib
r=pathlib.Path(__file__).resolve().parent;rng=random.Random(50102);cases={}
def add(name,data,queries,want):
 for ext,value in [('in',data),('queries',queries),('want',want)]: (r/(name+'.'+ext)).write_bytes(value)
 cases[name]={k:hashlib.sha256(v).hexdigest()for k,v in [('input',data),('queries',queries),('output',want)]}
bits=[0,0x80000000,1,0x807fffff,0x7f7fffff,0xff7fffff,0x3f800000,0xbf800000]
bits += [x for x in (rng.getrandbits(32)for _ in range(4500))if x&0x7f800000!=0x7f800000]
bits += [0,0x80000000,0x3f800000]*100
pack=lambda xs:b''.join(struct.pack('<I',x)for x in xs)
f=lambda x:struct.unpack('<f',struct.pack('<I',x))[0]
queries=[(0,0x80000000),(0x7f7fffff,0x7f7fffff),(0xff7fffff,1),(0x3f800000,0x3f800000)]
queries += [(rng.choice(bits),rng.choice(bits))for _ in range(600)]
for name,values in [('telemetry-mixed',bits),('telemetry-empty',[]),('telemetry-single',[1])]:
 v=sorted(map(f,values));out=''.join(f'{bisect.bisect_left(v,f(a))}:{bisect.bisect_right(v,f(b))}\n'for a,b in queries).encode()
 add(name,pack(values),pack([x for pair in queries for x in pair]),out)
ids=[0,1,2**53-1,2**53+1,2**64-1,2**64-2]+[rng.randrange(0,10000)for _ in range(1200)]+[2**64-1]*100
rows=[dict(key=dict(sequence=v,channel=rng.randrange(65536)),label=f'event-{i} café')for i,v in enumerate(ids)]
queries=[(0,2**64-1),(2**64-1,2**64-1),(2**53-1,2**53+1),(10,0)]+[(rng.choice(ids),rng.choice(ids))for _ in range(600)]
for name,values in [('windows-mixed',rows),('windows-empty',[]),('windows-single',[rows[0]])]:
 v=sorted(x['key']['sequence']for x in values);out=''.join(f'{bisect.bisect_left(v,a)}:{bisect.bisect_left(v,b)}\n'for a,b in queries).encode()
 add(name,json.dumps(values,ensure_ascii=False,separators=(',',':')).encode(),b''.join(struct.pack('<QQ',a,b)for a,b in queries),out)
print(json.dumps(cases,indent=2))
