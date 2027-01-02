from pathlib import Path
import hashlib,json,struct,zlib
p=Path.cwd();f=p/'supplement';f.mkdir(exist_ok=True);out=[]
def sha(b):return hashlib.sha256(b).hexdigest()
def case(task,name,data,oracle,rc):
 d=f/(task+'-'+name);d.mkdir(exist_ok=True);(d/'input').write_bytes(data);(d/'oracle').write_bytes(oracle)
 out.append(dict(task=task,name=d.name,rc=rc,input_sha=sha(data),oracle_sha=sha(oracle)))
case('ingest','leading-zero',b'00000000000000000000000000000000000000000000000000000000\n-000\n000001\n',b'0\t3\t1\t0\t1\nTOTAL\t3\t1\n',0)
case('ingest','numeric-overflow',b'9999999999999999999999999999999999999\n',b'',2)
count=64;pos=8+16*count;left=4194304-pos;table=bytearray();body=bytearray();rows=[]
for i in range(count):
 n=min(65536,left);left-=n;k=4294967295-i
 blob=(bytes(range(256))*257)[:n]
 c=zlib.adler32(blob)&0xffffffff
 table+=struct.pack('<IIII',k,pos,n,c);body+=blob;pos+=n;rows.append((k,n,c))
assert pos==4194304 and left==0
data=b'CBX1'+struct.pack('<I',count)+table+body;assert len(data)==4194304
oracle=''.join(f'{k}\t{n}\t{c}\n' for k,n,c in sorted(rows)).encode()+f'TOTAL\t{count}\t{len(body)}\n'.encode()
case('bundle','exact-cap',data,oracle,0);case('bundle','over-cap',data+b'x',b'',2)
(p/'supplement-cases.json').write_text(json.dumps(out,indent=2)+'\n')
