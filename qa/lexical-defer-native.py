from pathlib import Path
import subprocess,hashlib,os,argparse,tempfile,shutil,sqlite3
parser=argparse.ArgumentParser()
parser.add_argument('portal',type=Path);parser.add_argument('--baseline',type=Path,required=True);parser.add_argument('--cc',action='append',required=True)
a=parser.parse_args();P=a.portal.resolve();B=a.baseline.resolve();temp=tempfile.TemporaryDirectory(prefix='portal-lexical-defer-');F=Path(temp.name)
for f in (Path(__file__).parent/'lexical-defer-fixtures').glob('*.portal'):shutil.copy2(f,F/f.name)
for name,data in [('normal',b'abc'),('empty',b''),('breaker',b'B'),('bad',b'!')]: (F/name).write_bytes(data)
db=sqlite3.connect(F/'jobs.sqlite');db.execute('CREATE TABLE jobs(id INTEGER PRIMARY KEY,value)');db.executemany('INSERT INTO jobs VALUES (?,?)',[(1,7),(2,14),(3,-1),(4,'bad')]);db.commit();db.close()
def run(args):
 q=subprocess.run(list(map(str,args)),capture_output=True,timeout=120);assert q.returncode==0,(args,q.returncode,q.stderr[-1500:]);return q.stdout
file=F/'file-batch.portal';sql=F/'sqlite-batch.portal';n=F/'normal';emp=F/'empty';br=F/'breaker';bad=F/'bad';miss=F/'absent-no-file';db=F/'jobs.sqlite'
cases={
file:[([n]*24,'ok:72|'+','.join(map(str,[*range(24),999]))+'\n'),([n,emp,n,br,n],'ok:6|0,1,2,3,999\n'),([n,bad,n],'err:bad record|0,1,999\n'),([n,miss,n],'err:not a regular input file|0,999\n'),([],'ok:0|999\n')],
sql:[([db]+[1,2]*20,'ok:420|'+','.join(str(x) for i in range(40) for x in [i*10+1,i*10+2])+',999\n'),([db,1,99,2,3,1],'ok:21|1,2,11,12,21,22,31,32,999\n'),([db,1,4,2],'err:integer column required|1,2,11,12,999\n'),([miss,1],'err:database open failed|999\n')],
F/'scope-controls.portal':[([],'4,3,1,90,6,7,5,91,20,10,40,31,11,50,92\n')],
F/'scope-extra.portal':[([],'2,1,3,80,60,70,80,61,71,100,103,102,101,105,104,107,106,110,109,108\n')],
F/'no-defer-legacy.portal':[([],'item-7')],F/'top-level-defer-legacy.portal':[([],'5,4,5,4\n')]}
digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
h=digest(db);count=0;old=0
for mode in [[],['--callables'],['--edition','graph-v1']]:
 for f in [F/'top-level-defer-legacy.portal',F/'no-defer-legacy.portal']:
  new=run([P,'compiler',*mode,'emit-c',f]);oldc=run([B,'compiler',*mode,'emit-c',f]);assert new==oldc,(mode,f);old+=1
 for cc in a.cc:
  for f,c in cases.items():
   exe=F/'matrix-run'
   run([P,'compiler',*mode,'build',f,'--cc',cc,'-o',exe])
   for args,w in c:
    actual=run([exe,*args]);assert actual==w.encode(),(mode,cc,f,args,actual,w);count+=1
  print(mode,cc,'PASS',count,flush=True)
assert digest(db)==h
print('native execution controls',count,'legacy exact emitted C',old,'exact database unchanged',flush=True)
