from pathlib import Path
import os,subprocess,hashlib,sys,struct,sqlite3,json,tempfile,shutil,argparse
r=Path(__file__).resolve().parents[1]
a=argparse.ArgumentParser();a.add_argument('--baseline',type=Path,required=True);a.add_argument('--candidate',type=Path,required=True);a.add_argument('--cc',type=Path,required=True);a.add_argument('--out',type=Path);config=a.parse_args()
BASE=config.baseline.resolve();CAND=config.candidate.resolve();ex=r/'examples'
cc=config.cc.resolve();assert cc.exists()
def run(argv, cwd=None):
 p=subprocess.run([str(x)for x in argv],cwd=cwd,capture_output=True,timeout=120)
 return p.returncode,p.stdout,p.stderr
def require(q): assert q[0]==0,q;return q[1]
with tempfile.TemporaryDirectory(prefix='portal-parse-once-') as td:
 w=Path(td)
 # Independently calculated data, including malformed inputs.
 (w/'ledger').write_text('2 1 -6 broken 0 99 4 -5\n')
 pair=[(0x1000000000000004,0x900000001,42,0x99887766),(0xFFFFFFFFFFFFFFFF,5,0,0xFFFFFFFF)]
 (w/'archive').write_bytes(b''.join(struct.pack('>Q',a)+struct.pack('<Q',b)+struct.pack('>I',c)+struct.pack('<I',d) for a,b,c,d in pair))
 want=b''.join(struct.pack('<Q',a)+struct.pack('>Q',b)+struct.pack('<I',c)+struct.pack('>I',d) for a,b,c,d in pair) # documentation/actual write below checked by baseline; endianness booleans false little
 (w/'routing').write_text(json.dumps(dict(nodes=4,start=0,edges=[dict(source=0,target=1,cost=5),dict(source=0,target=2,cost=2),dict(source=2,target=1,cost=1),dict(source=1,target=3,cost=4)])))
 with sqlite3.connect(w/'inv.db') as db:
  db.execute("create table movement(sku integer,delta integer,location text,ts integer)")
  db.executemany("insert into movement values (?,?,?,?)",[(100,3,'X',1),(100,-1,'X',2),(200,5,'X',3),(200,100,'Y',4),(200,10,'X',7)])
 # Fresh flat module plus alias graph using same arithmetic independently.
 f=w/'flat';f.mkdir()
 (f/'lib.portal').write_text('fn score(n:i64)->i64{return n*n+3*n+7;}\n')
 (f/'main.portal').write_text('use "lib.portal";\nfn main()->i64{print_i64(score(12));return 0;}\n')
 g=w/'alias';g.mkdir()
 (g/'lib.portal').write_text('pub fn score(n:i64)->i64{return n*n+3*n+7;}\n')
 (g/'main.portal').write_text('use "lib.portal" as scores;\nfn main()->i64{print_i64(scores::score(12));return 0;}\n')
 cases=[
 ('ledger',ex/'ledger/main.portal',[w/'ledger'],(0,b'2 1 1\n'),['ordinary','typed','graph']),
 ('archive',ex/'archive-index/main.portal',[w/'archive'],(0,want),['ordinary','typed','graph']),
 ('routing',ex/'routing/main.portal',[w/'routing'],(0,b'[0,3,2,7]\n'),['graph']),
 ('flat',f/'main.portal',[],(0,b'187'),['ordinary']),
 ('alias',g/'main.portal',[],(0,b'187'),['ordinary','typed','graph']),
 ('inventory',ex/'inventory-report/main.portal',[w/'inv.db','X','1','6'],(0,b'100 2 2\n200 5 1\n'),['ordinary','typed','graph'])
 ]
 flags={'ordinary':[],'typed':['--callables'],'graph':['--edition','graph-v1']}
 checks=[]
 for name,src,args,expected,modes in cases:
  for mode in modes:
   vals=[]
   for tag,p in [('base',BASE),('candidate',CAND)]:
    command=[p,'compiler',*flags[mode]]
    code=require(run([*command,'emit-c',src,'--cc',cc],src.parent))
    out=w/f'{name}-{mode}-{tag}';require(run([*command,'build',src,'--cc',cc,'-o',out],src.parent))
    result=run([out,*args],w);vals.append((hashlib.sha256(code).hexdigest(),result,hashlib.sha256(out.read_bytes()).hexdigest()))
   assert vals[0][0]==vals[1][0] and vals[0][1]==vals[1][1],(name,mode,vals)
   if expected:assert vals[0][1][:2]==expected,(name,mode,vals[0],expected)
   else:assert vals[0][1][0]==0 and b'a' in vals[0][1][1] and b'b' in vals[0][1][1],vals
   checks.append(dict(name=name,mode=mode,c_sha256=vals[0][0],native_exact=vals[0][2]==vals[1][2],output_hex=vals[0][1][1].hex()))
   print(name,mode,'same C & native output',flush=True)
 for mode in flags:
  bad=g/'bad.portal';bad.write_text('use "lib.portal" as scores;\nfn main()->i64{return scores::absent();}\n')
  res=[run([p,'compiler',*flags[mode],'check',bad,'--cc',cc],g)for p in (BASE,CAND)]
  assert res[0]==res[1] and res[0][0]!=0
  checks.append(dict(name='invalid alias',mode=mode,diagnostic_equal=True))
 print('PASS',len(checks),'native/equivalent diagnostic cases',flush=True)
 if config.out:config.out.write_text(json.dumps(checks,indent=2)+'\n')
