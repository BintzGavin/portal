"""Native explicit SQLite access modes and a real pre-existing ledger query."""
import argparse,hashlib,json,pathlib,random,sqlite3,subprocess,sys,tempfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
P=ROOT/'kit/compiler/bundle/bin/portal'
PROGRAM=r'''
fn open(path:str,mode:str)->result<database>{
 if eq(mode,"legacy"){return db_open(path);}
 return db_open_mode(path,mode);
}
fn main()->i64{
 let opened:result<database>=open(arg(1),arg(2));
 if !is_ok(opened){return 2;}
 let db:database=value(opened);
 if eq(arg(3),"write"){
  if !is_ok(db_exec(db,"CREATE TABLE IF NOT EXISTS test(n INTEGER)")){return 3;}
  if !is_ok(db_exec(db,"INSERT INTO test VALUES(7)")){return 3;}
 }else if eq(arg(3),"statement-write"){
  let q:result<statement>=db_prepare(db,"INSERT INTO test VALUES(9)");
  if !is_ok(q){return 4;}
  let st:statement=value(q);if !is_ok(stmt_step(st)){return 3;}
  if !is_ok(stmt_close(st)){return 3;}
 }else{
  let r:result<statement>=db_prepare(db,"SELECT n FROM test ORDER BY rowid");
  if !is_ok(r){return 4;}
  let s:statement=value(r);
  while true{
   let row:result<i64>=stmt_step(s);if !is_ok(row){return 4;}if value(row)==0{break;}
   let value_:result<i64>=stmt_i64(s,0);if !is_ok(value_){return 4;}
   print_i64(value(value_));print("\n");
  }
  if !is_ok(stmt_close(s)){return 4;}
 }
 if !is_ok(db_close(db)){return 5;}return 0;
}
'''
def run(args,expected=0):
 r=subprocess.run(list(map(str,args)),capture_output=True,timeout=60)
 assert r.returncode==expected,(args,r.returncode,r.stderr,r.stdout)
 return r.stdout
def build(src,out,mode,cc):
 cmd=[sys.executable,'-B',P.resolve().parents[1]/'lib/portal.py','--callables']if mode=='typed'else[P,'compiler']+(['--edition','graph-v1']if mode=='graph'else[])
 run([*cmd,'build',src,'--cc',cc,'-o',out])
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--cc',default='gcc');a=ap.parse_args()
 with tempfile.TemporaryDirectory(prefix='sqlite-open-')as tmp:
  d=pathlib.Path(tmp);src=d/'check.portal';src.write_text(PROGRAM);exe=d/'check';report=d/'report'
  rng=random.Random(777052)
  for mode in ('ordinary','graph','typed'):
   build(src,exe,mode,a.cc);build(ROOT/'examples/inventory-report/main.portal',report,mode,a.cc)
   missing=d/(mode+'-missing.db')
   for access in ('read-only','read-write','invalid'):
    run([exe,missing,access,'read'],2);assert not missing.exists()
   run([exe,missing,'create','write']);assert missing.exists()
   prior=missing.read_bytes()
   assert run([exe,missing,'read-only','read'])==b'7\n'
   run([exe,missing,'read-only','write'],3);run([exe,missing,'read-only','statement-write'],3);assert missing.read_bytes()==prior
   run([exe,missing,'read-write','write'])
   assert run([exe,missing,'read-only','read'])==b'7\n7\n'
   run([exe,':memory:','read-only','read'],2)
   run([exe,':memory:','read-write','write'],2)
   run([exe,':memory:','create','write'])
   for access in ('read-only','read-write','create'):
    run([exe,'file:'+str(d/'uri.db'),access,'write'],2);assert not (d/'uri.db').exists()
   run([exe,'','create','write'],2)
   run([exe,missing,'READ-ONLY','read'],2)
   # File permission read-only fallback is rejected for explicit write mode
   # when run unprivileged; SQLite is authoritative for actual access.
   missing.chmod(0o444)
   if not __import__('os').access(missing,__import__('os').W_OK):
    run([exe,missing,'read-write','write'],2)
    run([exe,missing,'create','write'],2)
    assert run([exe,missing,'legacy','read'])==b'7\n7\n'
    assert run([exe,missing,'read-only','read'])==b'7\n7\n'
   missing.chmod(0o644)
   legacy=d/(mode+'-legacy.db');run([exe,legacy,'legacy','write']);assert run([exe,legacy,'legacy','read'])==b'7\n'
   for count in (0,7,400,6000):
    db=d/f'{mode}-{count}.db'
    rows=[(rng.randrange(-10,40),rng.choice(['east','west','café; DROP TABLE movement;--']),rng.randrange(-500,500),rng.randrange(-100,100))for _ in range(count)]
    with sqlite3.connect(db)as c:
     c.execute('CREATE TABLE movement(sku INTEGER,location TEXT,ts INTEGER,delta INTEGER)')
     c.execute('CREATE INDEX movement_window ON movement(location,ts,sku)')
     c.executemany('INSERT INTO movement VALUES(?,?,?,?)',rows)
    del c
    # No database operations from the application are allowed to modify main.
    identity=hashlib.sha256(db.read_bytes()).digest()
    for location,lo,hi in [('west',-500,500),('east',-20,60),('café; DROP TABLE movement;--',-499,499),('none',-50,50),('west',0,0)]:
     accum={}
     for sku,loc,ts,delta in rows:
      if loc==location and lo<=ts<hi:
       old=accum.get(sku,(0,0));accum[sku]=(old[0]+delta,old[1]+1)
     want=''.join(f'{k} {v[0]} {v[1]}\n' for k,v in sorted(accum.items())).encode()
     assert run([report,db,location,lo,hi])==want
    assert hashlib.sha256(db.read_bytes()).digest()==identity
    run([report,db,'west',100,0],1)
    run([report,db,'west','bad',0],1)
    run([report,d/'nonexistent.db','west',0,1],2);assert not (d/'nonexistent.db').exists()
   print(mode,'explicit mode, missing-file, URI, write refusal, ordinary in-memory database and 20 independent ledger queries passed',flush=True)
  # Source-level capability remains classified as SQLite rather than unknown.
  r=subprocess.run([P,'compiler','effects',src],capture_output=True,text=True,timeout=30)
  assert r.returncode==0 and '"sqlite"'in r.stdout,(r.returncode,r.stderr,r.stdout)
if __name__=='__main__':main()
