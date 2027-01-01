"""Actual read-only inventory query over the same system SQLite engine."""
import hashlib,json,os,pathlib,random,re,shutil,sqlite3,statistics,subprocess,sys,tempfile,time
HERE=pathlib.Path(__file__).resolve().parent
def run(args,**kwargs):return subprocess.run(list(map(str,args)),capture_output=True,timeout=120,**kwargs)
def main():
 if len(sys.argv)!=5:raise SystemExit('usage: compare.py PORTAL BLOOD CLANG HOST_SQLITE_SO')
 portal,blood,clang,sqlite=[pathlib.Path(x).resolve(strict=True)for x in sys.argv[1:]]
 env={**os.environ,'BLOOD_CC':str(clang)}
 with tempfile.TemporaryDirectory()as tmp:
  w=pathlib.Path(tmp);rng=random.Random(470089)
  # Freeze data and independent Python (not SQL) oracle before building programs.
  cohorts=[]
  for n in (0,100,10000,100000,500000):
   db=w/f'{n}.db';rows=[(rng.randrange(-20,2000),rng.choice(['east','west','café; DROP TABLE movement;--']),rng.randrange(-10000,10000),rng.randrange(-100,100))for _ in range(n)]
   with sqlite3.connect(db)as c:
    c.execute('CREATE TABLE movement(sku INTEGER,location TEXT,ts INTEGER,delta INTEGER)')
    c.execute('CREATE INDEX movement_window ON movement(location,ts,sku)')
    c.executemany('INSERT INTO movement VALUES(?,?,?,?)',rows)
   del c
   cases=[]
   for location,lo,hi in [('west',-10000,10000),('east',-100,600),('café; DROP TABLE movement;--',-5000,9999),('absent',-1,1),('west',3,3)]:
    acc={}
    for sku,loc,ts,delta in rows:
     if loc==location and lo<=ts<hi:
      old=acc.get(sku,(0,0));acc[sku]=(old[0]+delta,old[1]+1)
    want=''.join(f'{k} {v[0]} {v[1]}\n'for k,v in sorted(acc.items())).encode()
    cases.append((location,lo,hi,want))
   cohorts.append((n,db,hashlib.sha256(db.read_bytes()).hexdigest(),cases))
  invalid_db=[]
  for name,sql,parameters in [('wrong-schema','CREATE TABLE unrelated(n INTEGER)',[]),('overflow','CREATE TABLE movement(sku INTEGER,location TEXT,ts INTEGER,delta INTEGER)',[(1,'west',0,(1<<63)-1),(1,'west',1,1)]),('wrong-type','CREATE TABLE movement(sku TEXT,location TEXT,ts INTEGER,delta INTEGER)',[('not-an-integer','west',0,1)])]:
   db=w/(name+'.db')
   with sqlite3.connect(db)as con:
    con.execute(sql)
    if parameters:con.executemany('INSERT INTO movement VALUES(?,?,?,?)',parameters)
   con.close();invalid_db.append((db,hashlib.sha256(db.read_bytes()).digest()))
  # Blood's first-party package is not present offline on the test host.
  # Both Blood FFI and C use a thin external bridge to the same SQLite runtime
  # as Portal. Stage a copy of the host library only for the local linker.
  pkg=w/'blood';shutil.copytree(HERE/'blood',pkg)
  vendor=pkg/'vendor/lib';vendor.mkdir(parents=True);shutil.copyfile(sqlite,vendor/'libsqlite3.so')
  manifest=pkg/'package.blood';manifest.write_text(manifest.read_text().replace('libs: ["sqlite3"]','libs: ["sqlite3"], lib_dirs: ["vendor/lib"]'))
  labels=['Portal','Blood FFI','C']
  fresh={k:[]for k in labels};repeat={k:[]for k in labels};bins={}
  for j in range(3):
   for i in ([(j+k)%3 for k in range(3)]):
    label=labels[i];out=w/f'bin-{i}-{j}';db=w/f'blood-db-{j}'
    args=([portal,'compiler','build',HERE/'main.portal','--cc',clang,'--opt','O2','-o',out]if i==0 else [blood,'--db',db,'build','--offline','--release','--opt','2','-o',out]if i==1 else [clang,'-O2',HERE/'reference.c',HERE/'blood/sqlite_bridge.c',sqlite,'-o',out])
    for store in (fresh,repeat):
     t=time.monotonic_ns();r=run(args,cwd=pkg if i==1 else HERE,env=env);store[label].append((time.monotonic_ns()-t)/1e6);assert r.returncode==0,(label,r.stderr)
    bins[label]=out
  for bin in bins.values():assert run(['strip',bin]).returncode==0
  for bin in bins.values():
   for n,db,identity,cases in cohorts:
    for location,lo,hi,want in cases:
     r=run([bin,db,location,lo,hi]);assert r.returncode==0 and r.stdout==want,(n,location,r)
    assert hashlib.sha256(db.read_bytes()).hexdigest()==identity
   for args in ([],[cohorts[0][1],'east',2,1],[cohorts[0][1],'west','bad',1],[w/'missing.db','west',0,1]):
    r=run([bin,*args]);assert r.returncode!=0 and not r.stdout
   assert not (w/'missing.db').exists()
   for db,identity in invalid_db:
    r=run([bin,db,'west',-10,10]);assert r.returncode!=0 and not r.stdout,(db,r)
    assert hashlib.sha256(db.read_bytes()).digest()==identity
  rows=[]
  for n,db,identity,cases in cohorts:
   if n==0:continue
   loc,lo,hi,want=cases[0];samples={k:[]for k in labels}
   for j in range(7):
    order=labels[j%3:]+labels[:j%3]
    if j%2:order.reverse()
    for label in order:
     t=time.monotonic_ns();r=run([bins[label],db,loc,lo,hi]);samples[label].append((time.monotonic_ns()-t)/1e6)
     assert r.returncode==0 and r.stdout==want,(label,r)
   assert hashlib.sha256(db.read_bytes()).hexdigest()==identity
   rows.append(dict(inputRows=n,outputRows=len(want.splitlines()),medianMs={k:statistics.median(v)for k,v in samples.items()},samplesMs=samples))
  result=dict(compiler=run([clang,'--version']).stdout.decode().splitlines()[0],sqliteSha256=hashlib.sha256(sqlite.read_bytes()).hexdigest(),positivePerBinary=25,negativePerBinary=7,
    strippedBytes={k:v.stat().st_size for k,v in bins.items()},
    needed={k:re.findall(r'Shared library: \[(.*?)\]',run(['readelf','-d',v]).stdout.decode())for k,v in bins.items()},
    freshBuildMs=fresh,repeatBuildMs=repeat,medianFreshMs={k:statistics.median(v)for k,v in fresh.items()},medianRepeatMs={k:statistics.median(v)for k,v in repeat.items()},runtime=rows)
  print(json.dumps(result,indent=2))
if __name__=='__main__':main()
