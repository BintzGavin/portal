"""Compare the same actual file-inspection utility using original/current Portal and Blood."""
import hashlib,json,os,pathlib,random,re,statistics,subprocess,sys,tempfile,time
HERE=pathlib.Path(__file__).resolve().parent
def run(args,**kwargs):return subprocess.run(list(map(str,args)),capture_output=True,timeout=120,**kwargs)
def main():
 if len(sys.argv)!=5:raise SystemExit('usage: compare.py PRIOR_PORTAL PORTAL BLOOD CLANG')
 prior,portal,blood,clang=[pathlib.Path(x).resolve(strict=True)for x in sys.argv[1:]]
 env={**os.environ,'BLOOD_CC':str(clang)}
 with tempfile.TemporaryDirectory()as tmp:
  w=pathlib.Path(tmp);rng=random.Random(990233);files=[]
  # Generate and independently hash an unfamiliar cohort before building either implementation.
  for i in range(180):
   f=w/('fixture %03d.dat'%i);f.write_bytes(rng.randbytes((i*7919)%131072));files.append(f)
  expected=[(hashlib.sha256(f.read_bytes()).hexdigest()+'  '+str(f)+'\n').encode()for f in files]
  labels=['Portal RC14','Portal candidate','Blood 0.0.28']
  fresh={k:[]for k in labels};repeat={k:[]for k in labels};bins={}
  for j in range(3):
   for i in ([(j+k)%3 for k in range(3)]):
    label=labels[i];out=w/f'bin-{i}-{j}';db=w/f'blood-db-{j}'
    args=[prior if i==0 else portal,'compiler','build',HERE/'main.portal','--cc',clang,'--opt','O2','-o',out]if i<2 else [blood,'--db',db,'build','--offline','--release','--opt','2','-o',out]
    for store in (fresh,repeat):
     start=time.monotonic_ns();r=run(args,cwd=HERE if i<2 else HERE/'blood',env=env);store[label].append((time.monotonic_ns()-start)/1e6);assert r.returncode==0,(label,r.stderr)
    bins[label]=out
  for bin in bins.values():assert run(['strip',bin]).returncode==0
  for bin in bins.values():
   for arg,want in (([files[0]],expected[0]),([files[5],files[2]],expected[5]+expected[2])):
    r=run([bin,*arg]);assert r.returncode==0 and r.stdout==want
   for arg,want in (([],b''),([w/'missing'],b''),([files[1],w/'missing'],expected[1]),([w],b'')):
    r=run([bin,*arg]);assert r.returncode!=0 and r.stdout==want
  rows=[]
  for n in (8,64,180):
   samples={k:[]for k in labels}
   for j in range(7):
    order=labels[j%3:]+labels[:j%3]
    if j%2:order.reverse()
    for label in order:
     start=time.monotonic_ns();r=run([bins[label],*files[:n]]);samples[label].append((time.monotonic_ns()-start)/1e6)
     assert r.returncode==0 and r.stdout==b''.join(expected[:n]),(label,r.returncode,r.stderr)
   rows.append(dict(files=n,medianMs={k:statistics.median(v)for k,v in samples.items()},samplesMs=samples))
  result=dict(labels=labels,compiler=run([clang,'--version']).stdout.decode().splitlines()[0],
    positivePerBinary=2,negativePerBinary=4,strippedBytes={k:v.stat().st_size for k,v in bins.items()},
    needed={k:re.findall(r'Shared library: \[(.*?)\]',run(['readelf','-d',v]).stdout.decode())for k,v in bins.items()},
    freshBuildMs=fresh,repeatBuildMs=repeat,medianFreshMs={k:statistics.median(v)for k,v in fresh.items()},
    medianRepeatMs={k:statistics.median(v)for k,v in repeat.items()},runtime=rows)
  print(json.dumps(result,indent=2))
if __name__=='__main__':main()
