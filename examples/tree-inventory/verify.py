"""Compare two native tree-inventory programs against independent OS metadata."""
import pathlib,os,stat,random,subprocess,sys,time,tempfile,statistics,json
SEED=126731
def make(root,depth,breadth,files,seed):
 rng=random.Random(seed);root.mkdir()
 def node(p,depth,left):
  for i in range(files):
   f=p/f'file-{i:05d}.dat'
   with f.open('wb')as w:w.truncate(rng.randrange(40_000_001))
  if depth:
   for j in range(breadth):
    d=p/f'dir-{j:02d}';d.mkdir();node(d,depth-1,left+1)
  (p/'link').symlink_to('missing-target')
 node(root,depth,0)
def oracle(root):
 totals=[0,0,0,0] # files, dirs excluding root, others, logical bytes
 for path, dirs, files in os.walk(root,followlinks=False):
  for n in dirs+files:
   mode=(st:=os.lstat(os.path.join(path,n))).st_mode
   if stat.S_ISREG(mode):totals[0]+=1;totals[3]+=st.st_size
   elif stat.S_ISDIR(mode):totals[1]+=1
   else:totals[2]+=1
 return (' '.join(map(str,totals))+'\n').encode()
def run(exe,path):
 return subprocess.run([str(exe),str(path)],capture_output=True,timeout=20)
def main():
 paths=[pathlib.Path(x).resolve()for x in sys.argv[1:]]
 assert paths,'supply one or more executables'
 with tempfile.TemporaryDirectory(prefix='tree-inventory-')as td:
  root=pathlib.Path(td)
  rng=random.Random(SEED)
  plan=[(0,0,0),(0,0,1),(1,2,5),(2,3,20),(3,2,37),(0,0,4000),(2,5,150)]
  measurements=[]
  for i,(d,b,n) in enumerate(plan):
   p=root/f'case{i}';make(p,d,b,n,rng.randrange(100000))
   want=oracle(p)
   for exe in paths:
    r=run(exe,p);assert r.returncode==0 and r.stdout==want,(str(exe),i,r.returncode,r.stdout,r.stderr,want)
   if i>=3:
    samples=[[]for _ in paths]
    for k in range(8):
     order=range(len(paths))if k%2==0 else reversed(range(len(paths)))
     for j in order:
      t=time.perf_counter();r=run(paths[j],p);samples[j].append((time.perf_counter()-t)*1000)
      assert r.returncode==0 and r.stdout==want
    measurements.append(dict(case=i,files=int(want.split()[0]),output=want.decode().strip(),medianMs=[round(statistics.median(x),3)for x in samples]))
  # Both implementations explicitly bound depth and entries.
  deep=root/'too-deep';deep.mkdir();leaf=deep
  for i in range(17):leaf=leaf/'dir';leaf.mkdir()
  wide=root/'too-wide';wide.mkdir()
  for i in range(4097):(wide/f'{i:05}').touch()
  for exe in paths:
   for p in (root/'missing',root/'case0'/'link',deep,wide):
    r=run(exe,p);assert r.returncode!=0 and not r.stdout,(exe,p,r)
   r=run(exe,root/'case1'/'file-00000.dat');assert r.returncode!=0 and not r.stdout
  print(json.dumps(dict(executables=[str(p)for p in paths],passed=len(plan)*len(paths),negative=5*len(paths),measurements=measurements),indent=2))
if __name__=='__main__':main()
