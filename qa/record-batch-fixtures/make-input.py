import json,random,struct,pathlib,hashlib
r=pathlib.Path(__file__).resolve().parent
rng=random.Random(54681)
cases={}
def add(name,data,want):
 (r/(name+'.in')).write_bytes(data);(r/(name+'.want')).write_bytes(want)
 cases[name]={'input':hashlib.sha256(data).hexdigest(),'output':hashlib.sha256(want).hexdigest()}
bits=[0,0x80000000,1,0x807fffff,0x7f7fffff,0xff7fffff]
bits += [x for x in (rng.getrandbits(32) for _ in range(2000)) if x&0x7f800000!=0x7f800000]
records=[(0,0,bits[0]),(65535,2**64-1,bits[1])]+[(rng.randrange(65536),rng.getrandbits(64),x)for x in bits]
raw=b''.join(struct.pack('<HQI',*x)for x in records)
want=''.join(f'{p}:{s}:{struct.pack("<I",b).hex()}\n'for p,s,b in records).encode()
add('packet-valid',raw,want);add('packet-empty',b'',b'');add('packet-truncated',raw[:-1],b'invalid');add('packet-nonfinite',raw+struct.pack('<HQI',1,2,0x7f800000),b'invalid')
v=[{'detail':{'sku':0,'units':0},'label':'empty'}, {'detail':{'sku':2**64-1,'units':65535},'label':'sensor'}]+[{'detail':{'sku':rng.getrandbits(64),'units':rng.randrange(65536)},'label':f'café-{i}-"quoted"'} for i in range(500)]
encode=lambda x:json.dumps(x,ensure_ascii=False,separators=(',',':')).encode()
add('inventory-valid',encode(v),encode(v));add('inventory-empty',b'[]',b'[]');add('inventory-invalid',encode(v+[{'detail':{'sku':2**64,'units':1},'label':'bad'}]),b'invalid')
print(json.dumps(cases,indent=2))
