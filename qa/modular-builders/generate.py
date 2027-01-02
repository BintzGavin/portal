# portal-rc71-modular-noescape-fixtures.py
# Independent ordinary file inputs and output oracle, frozen before native run.
# Mixed realistic text lengths and sensor group sizes, no tuned threshold.
from pathlib import Path
import random,struct,hashlib,json
root=Path('noescape-fixtures');root.mkdir(exist_ok=True)
manifest=[]
for name,n in [('small',113),('ordinary',15000),('large',60000)]:
 r=random.Random(949117+n);d=root/name;d.mkdir(exist_ok=True)
 # Inventory/report labels: short names, paths, Unicode and human annotations.
 # Rows are little-endian u16 label length, bytes, signed i64 measurement.
 labels=[b'alpha',b'packing-bin',b'yard/west/section-3', 'café/部品'.encode(),b'order-ABC123',b'']
 with (d/'report.bin').open('wb') as inp,(d/'report.expected').open('wb') as out:
  for i in range(n):
   k=r.randrange(7)
   if k<6:
    label=labels[k]+(b'-'+str(i).encode() if k!=5 and i%3==0 else b'')
   else:
    label=('inventory transfer from warehouse zone '+str(i%51)+' to receiving station '+str(i%19)+'; batch '+str(i)).encode()
    if i%5==0:label+=b' / documented inspection and staging notes '*r.randrange(2,8)
   v=r.randrange(-1000000,1000001)
   inp.write(struct.pack('<H',len(label))+label+struct.pack('<q',v))
   out.write(b'item\t'+label+b'\t'+str(v).encode()+b'\n')
 # Independent sensor windows of varied naturally small and larger group sizes.
 # Each group has count u16 followed by signed little-endian i64 readings.
 # Calibration is reading*2+3, and independent aggregate oracle.
 sizes=[0,1,3,5,8,12,20,32,48,64]
 samples=0;total=0;minimum=None;maximum=None
 with (d/'sensor.bin').open('wb') as inp:
  for i in range(n):
   k=r.choice(sizes);inp.write(struct.pack('<H',k))
   readings=[r.randrange(-1000000,1000001) for j in range(k)]
   if readings:inp.write(struct.pack('<'+'q'*k,*readings))
   for a in readings:
    v=a*2+3;samples+=1;total+=v
    minimum=v if minimum is None else min(minimum,v)
    maximum=v if maximum is None else max(maximum,v)
 (d/'sensor.expected').write_text(f'{n} {samples} {total} {minimum if minimum is not None else 0} {maximum if maximum is not None else 0}\n')
 manifest.append(dict(case=name,rows=n,files={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(d.iterdir()) if p.is_file()}))
Path('noescape-fixtures.sha.json').write_text(json.dumps(manifest,indent=2)+'\n')
