import json,struct,random,pathlib,hashlib,math
r=pathlib.Path(__file__).resolve().parent;rng=random.Random(49019);cases={}
def add(name,data,want):
 (r/(name+'.in')).write_bytes(data);(r/(name+'.want')).write_bytes(want)
 cases[name]=dict(input=hashlib.sha256(data).hexdigest(),output=hashlib.sha256(want).hexdigest())
bits=[0,0x80000000,0x3f800000,0xbf800000,0x7f7fffff,0xff7fffff,1,0x807fffff]
bits += [x for x in (rng.getrandbits(32)for _ in range(5000))if x&0x7f800000!=0x7f800000]
val=lambda x:struct.unpack('<f',struct.pack('<I',x))[0]
pack=lambda x:b''.join(struct.pack('<I',y)for y in x)
for name,array in [('signal-mixed',bits),('signal-sorted',sorted(bits,key=val)),('signal-reverse',sorted([x for x in bits if x not in (0,0x80000000)],key=val,reverse=True)),('signal-empty',[])]:
 add(name,pack(array),pack(sorted(array,key=val)).hex().encode())
add('signal-invalid',pack(bits)+b'\0',b'invalid')
enc=lambda x:json.dumps(x,ensure_ascii=False,separators=(',',':')).encode()
v=[{'rank':{'deadline':2**64-1,'weight':65535},'code':'X','label':'first'}, {'rank':{'deadline':0,'weight':0},'code':'Y','label':'zero'}]
for i in range(1200):
 v.append({'rank':{'deadline':rng.choice([0,2**64-1,2**53+1,2**53+2,rng.randrange(200)]),'weight':rng.choice([0,1,255,65535,rng.randrange(100)])},'code':str(i),'label':'parcel café 😀'})
add('shipment-mixed',enc(v),enc(sorted(v,key=lambda x:(x['rank']['deadline'],-x['rank']['weight']))))
add('shipment-empty',b'[]',b'[]')
add('shipment-invalid',enc(v+[{'rank':{'deadline':2**64,'weight':0},'code':'bad','label':'bad'}]),b'invalid')
print(json.dumps(cases,indent=2))
