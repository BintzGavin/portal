"""Whole executable native archive and independent held record workload."""
import argparse,hashlib,json,pathlib,random,statistics,subprocess,tempfile,time
p=argparse.ArgumentParser();p.add_argument('--stock',type=pathlib.Path,required=True);p.add_argument('--portal',type=pathlib.Path,required=True);p.add_argument('--cc',default='gcc');p.add_argument('--out',type=pathlib.Path);a=p.parse_args()
stock=a.stock.resolve();portal=a.portal.resolve();src=pathlib.Path(__file__).resolve().parent;rows=[]
def run(cmd,want=0,**opts):
 z=subprocess.run([str(x) for x in cmd],timeout=90,**opts)
 assert z.returncode==want,(cmd,z.returncode)
 return z
def sha(b):return hashlib.sha256(b).hexdigest()
rng=random.Random(20270102)
def mixed_hex(data):
 text=data.hex().encode()
 return bytes(c-32 if c>=97 and rng.getrandbits(1) else c for c in text)
with tempfile.TemporaryDirectory(prefix='portal-hex-native-') as d:
 root=pathlib.Path(d)
 # Freeze an ordinary binary asset payload and an unrelated line-oriented variable record stream.
 raw=rng.randbytes(16*1024*1024)
 archive=root/'archive.hex';archive.write_bytes(mixed_hex(raw))
 records=[];encoded=[]
 for i in range(12000):
  n=rng.choice([2,8,16,28,32,64,65,128,192,257,512,1024,2049])
  block=rng.randbytes(n);records.append(block);encoded.append(mixed_hex(block))
 ledger=root/'ledger.hex';ledger.write_bytes(b'\n'.join(encoded))
 datasets=[('archive',archive,raw),('records',ledger,b''.join(records))]
 for mode,flags in [('ordinary',[]),('typed',['--callables']),('graph',['--edition','graph-v1'])]:
  for app,filename,expected in datasets:
   exes={}
   for flavor,sdk in [('stock',stock),('candidate',portal)]:
    exe=root/(mode+'-'+app+'-'+flavor);exes[flavor]=exe
    run([sdk,'compiler',*flags,'build',src/(app+'.portal'),'--source-root',src,'--cc',a.cc,'-o',exe],capture_output=True)
    z=run([exe,filename],capture_output=True)
    assert z.stdout==expected and z.stderr==b''
   # Timing only ordinary end-to-end app; other editions serve paired functional proof.
   row={'app':app,'mode':mode,'input_bytes':filename.stat().st_size,'output_bytes':len(expected),'sha256':sha(expected)}
   if not flags:
    measurements={x:[] for x in exes}
    for i in range(7):
     order=list(exes);rng.shuffle(order)
     for flavor in order:
      t=time.perf_counter();run([exes[flavor],filename],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE);measurements[flavor].append(time.perf_counter()-t)
    row['elapsed_s']=measurements;row['median_s']={k:statistics.median(v)for k,v in measurements.items()}
    row['speedup']=row['median_s']['stock']/row['median_s']['candidate']
   rows.append(row);print(row['mode'],row['app'],row.get('speedup','exact'),flush=True)
if a.out:
 a.out.write_text(json.dumps({'compiler':subprocess.check_output([a.cc,'--version'],text=True).splitlines()[0],'cases':rows},indent=2)+'\n')
