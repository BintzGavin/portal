from pathlib import Path
import argparse,hashlib,json,statistics,subprocess,tempfile,time,wave,sqlite3,sys
p=argparse.ArgumentParser();p.add_argument('baseline',type=Path);p.add_argument('candidate',type=Path);p.add_argument('--cc',default='gcc');a=p.parse_args()
root=Path(__file__).resolve().parents[1]
p0,p1=a.baseline.resolve(),a.candidate.resolve()
def run(cmd,out=None):
 q=subprocess.run(list(map(str,cmd)),capture_output=True,timeout=180)
 assert q.returncode==0,(cmd,q.returncode,q.stderr[-1100:])
 if out is not None:assert q.stdout==out,(q.stdout,out)
 return q.stdout
sha=lambda b:hashlib.sha256(b).hexdigest()
with tempfile.TemporaryDirectory(prefix='portal-package-memo-') as t:
 w=Path(t)
 def jf(name,x):f=w/name;f.write_text(json.dumps(x));return f
 route=jf('route.json',{'nodes':3,'start':0,'edges':[{'source':0,'target':1,'cost':9},{'source':0,'target':2,'cost':1},{'source':2,'target':1,'cost':2}]})
 tw=jf('window.json',{'readings':[{'timestamp':10,'sensor':'x'},{'timestamp':5,'sensor':'y'},{'timestamp':10,'sensor':'z'}],'windows':[{'from':5,'until':10},{'from':10,'until':11}]})
 reach=jf('reach.json',{'nodes':4,'start':0,'edges':[{'source':0,'target':1},{'source':1,'target':2}]})
 db=w/'inventory.db'
 with sqlite3.connect(db) as c:c.executescript("CREATE TABLE movement(sku INTEGER,location TEXT,ts INTEGER,delta INTEGER);INSERT INTO movement VALUES(12,'west',50,4),(12,'west',70,-1);")
 wav=w/'test.wav'
 with wave.open(str(wav),'wb')as z:z.setnchannels(2);z.setsampwidth(2);z.setframerate(48000);z.writeframes(b'\0'*64)
 cases=[('routing',[route],[0,3,1]),('time-window',[tw],[1,2]),('reachability',[reach],[0,1,2,-1]),('inventory-report',[db,'west','0','100'],b'12 3 2'),('wavinfo',[wav],{'channels':2,'sample_rate':48000,'bits_per_sample':16,'frames':16,'data_bytes':64,'chunks':2})]
 results=[]
 for name,args,expect in cases:
  src=root/'examples'/name;entry=src/'main.portal'; opts=['--source-root',src,'--cc',a.cc,'--opt','O2']
  c=[run([P,'compiler','--edition','graph-v1','emit-c',entry,*opts])for P in (p0,p1)]
  assert c[0]==c[1],name
  times=[[],[]];rss=[[],[]];binaries=[set(),set()];sizes=[set(),set()]
  for i in range(3):
   for n in ((0,1)if i%2==0 else(1,0)):
    exe=w/f'{name}-{n}-{i}';tm=w/'time.txt'
    wrapper='import subprocess,sys,time,resource,json; t=time.perf_counter(); q=subprocess.run(sys.argv[1:],capture_output=True); dt=(time.perf_counter()-t)*1000; assert q.returncode==0,q.stderr; print(json.dumps([dt,resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss]))'; ms,peak=json.loads(run([sys.executable,'-c',wrapper,(p0,p1)[n],'compiler','--edition','graph-v1','build',entry,*opts,'-o',exe]));times[n].append(ms);rss[n].append(peak)
    data=exe.read_bytes();binaries[n].add(sha(data));sizes[n].add(len(data))
    out=run([exe,*args])
    if isinstance(expect,bytes):assert out.strip()==expect,(name,out)
    elif name=='wavinfo':
     z=json.loads(out)
     # use output field names defined by the existing example
     print('wav native',z,flush=True)
     assert z==expect,(z,expect)
    else:assert json.loads(out)==expect,(name,out)
  assert binaries[0]==binaries[1] and len(binaries[0])==1,(name,binaries)
  row=dict(app=name,cBytes=len(c[0]),cSHA=sha(c[0]),binaryBytes=next(iter(sizes[0])),binarySHA=next(iter(binaries[0])),medianBuildMs=[statistics.median(t)for t in times],maxRSSKiB=[max(r)for r in rss])
  results.append(row);print(json.dumps(row),flush=True)
 print('PASS',len(results),'native app oracles, byte-identical C/binaries; complete build time separate from frontend')
