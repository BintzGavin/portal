from pathlib import Path
import hashlib,json,sys
out=Path(sys.argv[1]);out.mkdir()
P=1000000007
PREFIX="zz-ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-".encode()
def route(i):return (PREFIX if i%19==0 else b'route-')+str(i).encode()
def hash_key(k):
 h=0
 for b in k:h=(h*131+b)%P
 return (h*131+257)%P
def digest(keys,ordered):
 h=0
 for k in keys:
  p=hash_key(k);h=((h*1009 if ordered else h)+p)%P
 return h
def line(name,keys,ordered=True):return f'{name}\t{len(keys)}\t{digest(keys,ordered)}\n'
def bounded(keys):return sorted(k for k in keys if b'a'<=k<b'route-50000')
def registry(n):
 a={route((i*37)%100003) for i in range(n)}|{b'',b'\xc3\xa9',b'a\0b',b'aa'}
 old=sorted(a)
 rows=[line('sorted',old),line('unordered',old,False),line('range',bounded(a))]
 b=a|{b'new-'+str(i).encode() for i in range(n//2+17)}
 rows += [line('current',sorted(b)),line('current-range',bounded(b))]
 old[0]=b'replacement';old.append(b'append')
 rows.append(line('changed-vector',old));rows.append(line('escaped',sorted([b'local-short',b'\xc3\xa9'])))
 return ''.join(rows).encode()
def erasable(n):
 a={route(i) for i in range(n)}|{b'',b'a\0b',b'\xc3\xa9'}
 old=sorted(a)
 rows=[line('saved',old),line('unordered',old,False),line('range',bounded(a))]
 b=a-{route(i) for i in range(0,n,3)}-{b'',b'a\0b'}
 b |= {b'a\0b'}|{b'new-'+str(i).encode() for i in range(n//2+17)}
 rows += [line('current',sorted(b)),line('current-range',bounded(b)),line('old-after',old)]
 return ''.join(rows).encode()
hashes={}
for app in ('registry','erasable'):
 for n in (0,17,2047,65537):
  name=f'{app}-{n}.oracle';data=(registry if app=='registry' else erasable)(n)
  (out/name).write_bytes(data);hashes[name]=hashlib.sha256(data).hexdigest()
print(json.dumps(hashes,sort_keys=True,indent=2))
(out/'manifest.json').write_text(json.dumps(hashes,sort_keys=True,indent=2)+'\n')
