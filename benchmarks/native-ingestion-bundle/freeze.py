from pathlib import Path
import json,random,hashlib,struct,zlib,os
p=Path.cwd();f=p/'fixtures';f.mkdir(exist_ok=True);rng=random.Random(0x674c82)
cases=[]
def sha(b):return hashlib.sha256(b).hexdigest()
def record(task,name,inputs,oracle,rc=0,aliases=()):
 d=f/(task+'-'+name);d.mkdir(exist_ok=True);hashes={}
 for n,data in inputs.items():(d/n).write_bytes(data);hashes[n]=sha(data)
 for alias,target in aliases:(d/alias).symlink_to(target)
 (d/'oracle').write_bytes(oracle)
 cases.append(dict(task=task,name=d.name,rc=rc,args=list(inputs),hashes=hashes,aliases=list(aliases),oracle_sha=sha(oracle)))
def ingest(name,shards,raw=None,rc=0,args=None,aliases=()):
 data={f's{i}.txt':(''.join(str(x)+'\n' for x in rows).encode()) for i,rows in enumerate(shards)}
 if raw:data.update(raw)
 out=b''
 if not rc:
  out=''.join(f'{i}\t{len(rows)}\t{sum(rows)}\t{min(rows) if rows else 0}\t{max(rows) if rows else 0}\n' for i,rows in enumerate(shards)).encode()+f'TOTAL\t{sum(map(len,shards))}\t{sum(map(sum,shards))}\n'.encode()
 record('ingest',name,data,out,rc,aliases)
 if args is not None:cases[-1]['args']=args
ingest('empty',[[]])
ingest('small',[[0,-1,1000000,-1000000],[],[3,-2,3]])
ingest('dense',[[rng.randint(-1000000,1000000) for _ in range(22000)] for j in range(12)])
ingest('skew',[[rng.randint(-1000000,1000000) for _ in range(n)] for n in [1,29000,23,12000,10000,11,100,18000]])
ingest('boundary',[[4]],raw={'s0.txt':b'0\n'*131072},rc=0);cases[-1]['oracle_sha']=sha(b'0\t131072\t0\t0\t0\nTOTAL\t131072\t0\n');(f/cases[-1]['name']/'oracle').write_bytes(b'0\t131072\t0\t0\t0\nTOTAL\t131072\t0\n')
ingest('no-final',[[4,-3]],raw={'s0.txt':b'4\n-3'})
ingest('duplicate-path',[[5,9],[5,9]],args=['s0.txt','s0.txt'])
for no,b in [('blank',b'1\n\n'),('plus',b'+1\n'),('range',b'1000001\n'),('utf8',b'1\n\xff\n'),('oversize',b'0\n'*131072+b'0'),('crlf',b'2\r\n')]:ingest(no,[[1],[3]],raw={'s1.txt':b},rc=2)
ingest('missing',[[1]],rc=2,args=['s0.txt','missing.txt'])
ingest('symlink',[[1]],rc=2,args=['link.txt'],aliases=[('link.txt','s0.txt')])
def bundle(rows):
 at=8+16*len(rows);table=bytearray();body=bytearray();expected=[]
 for k,blob in rows:
  c=zlib.adler32(blob)&0xffffffff
  table+=struct.pack('<IIII',k,at,len(blob),c);body+=blob;at+=len(blob);expected.append((k,len(blob),c))
 data=b'CBX1'+struct.pack('<I',len(rows))+table+body
 out=''.join(f'{k}\t{n}\t{c}\n' for k,n,c in sorted(expected)).encode()+f'TOTAL\t{len(rows)}\t{len(body)}\n'.encode()
 return data,out
for name,rows in [('empty',[]),('small',[(0,b''),(4294967295,b'\0\xffx'),(3,b'abc')]),('large',[(i*7919+17,rng.randbytes(rng.randint(0,3200))) for i in rng.sample(range(1700),1700)]),('maxcount',[(i,b'') for i in range(4096)]),('maxpayload',[(5,rng.randbytes(65536))])]:
 data,out=bundle(rows);record('bundle',name,{'bundle.bin':data},out)
data,out=bundle([(10,b'hello'),(20,b'world')])
def neg(name,data):record('bundle',name,{'bundle.bin':data},b'',2)
neg('magic',b'NOPE'+data[4:]);neg('short',data[:7]);neg('count',data[:4]+struct.pack('<I',4097)+data[8:])
neg('truncated-table',data[:30]);neg('truncated-payload',data[:-1]);neg('trailing',data+b'x')
x=bytearray(data);x[-1]^=1;neg('checksum',bytes(x))
x=bytearray(data);struct.pack_into('<I',x,24,10);neg('duplicate',bytes(x))
x=bytearray(data);struct.pack_into('<I',x,28,40);neg('overlap',bytes(x))
x=bytearray(data);struct.pack_into('<I',x,12,4294967295);neg('offset-max',bytes(x))
x=bytearray(data);struct.pack_into('<I',x,16,65537);neg('length-max',bytes(x))
record('bundle','symlink',{'bundle.bin':data},b'',2,[('link.bin','bundle.bin')]);cases[-1]['args']=['link.bin']
record('bundle','missing',{},b'',2);cases[-1]['args']=['missing.bin']
(p/'cases.json').write_text(json.dumps(cases,indent=2)+'\n')
