import subprocess,pathlib,re,json,hashlib,base64,shutil
import argparse,tempfile
parser=argparse.ArgumentParser()
parser.add_argument('--portal',type=pathlib.Path,required=True)
parser.add_argument('--cc',default='gcc')
parser.add_argument('--peer-cc',default='clang-19')
parser.add_argument('--receipt',type=pathlib.Path)
opts=parser.parse_args()
p=opts.portal.resolve()
tmp=tempfile.TemporaryDirectory(prefix='portal-seeded-qa-')
root=pathlib.Path(tmp.name)
fixtures={'codec/properties.portal': 'use "./codec.portal" as codec;\npub fn test_roundtrip(seed:i64)->i64 {\n let n:i64=(seed%65536*197+23)%65536;\n let encoded:str=codec::encode(n);\n if len(encoded)!=2{return 1;}\n if value(read_u8(encoded,0))!=n%256{return 2;}\n if value(read_u8(encoded,1))!=n/256{return 3;}\n let decoded:result<i64>=codec::decode(encoded);\n if !is_ok(decoded){return 4;}\n if value(decoded)!=n{return 5;}\n return 0;\n}\npub fn test_boundary()->i64 {\n if len(codec::encode(65536))!=0{return 1;}\n return 0;\n}\n', 'codec/codec.portal': 'pub fn encode(n:i64)->str {\n let b:buffer=buffer_new();\n let w:result<i64>=buffer_write_int(b,n,2,false,false);\n if !is_ok(w){return "";}\n return buffer_value(b);\n}\npub fn decode(s:str)->result<i64>{ return read_u16_le(s,0); }\n', 'codec/named-tests.json': '{"version":1,"modules":["properties.portal"]}\n', 'codec/main.portal': 'fn main()->i64{return 0;}\n', 'codec/portal.json': '{"name":"codec","entry":"main.portal","tests":[]}\n', 'stock/properties.portal': 'use "./stock.portal" as inventory;\npub fn test_conservation(seed:i64)->i64 {\n let stock:i64=(seed%101*31+7)%101;\n let units:i64=(seed%103*17+3)%103-1;\n let result:result<i64>=inventory::withdraw(stock,units);\n if units<0||units>stock {\n  if is_ok(result){return 1;}\n } else {\n  if !is_ok(result){return 2;}\n  if value(result)<0||value(result)+units!=stock{return 3;}\n }\n return 0;\n}\npub fn test_boundary()->i64 {\n if is_ok(inventory::withdraw(0,1)){return 1;}\n return 0;\n}\n', 'stock/stock.portal': 'pub fn withdraw(stock:i64,units:i64)->result<i64> {\n if units<0||units>stock{return err<i64>("invalid withdrawal");}\n return ok<i64>(stock-units);\n}\n', 'stock/named-tests.json': '{"version":1,"modules":["properties.portal"]}\n', 'stock/main.portal': 'fn main()->i64{return 0;}\n', 'stock/portal.json': '{"name":"stock","entry":"main.portal","tests":[]}\n'}
for name,source in fixtures.items():
 path=root/name
 path.parent.mkdir(parents=True,exist_ok=True)
 path.write_text(source)
receipts=[]
def run(app,*args,expected=0,check=None,cc=None):
 cmd=[str(p),'--callables','--project',str(root/app),'test','--named','named-tests.json']
 cmd+=['--cc',cc or opts.cc]
 r=subprocess.run(cmd+list(args),capture_output=True,text=True)
 assert r.returncode==expected,(cmd,args,r.returncode,r.stdout,r.stderr)
 if check:check(r)
 receipts.append(dict(app=app,args=args,cc=cc,exit=r.returncode,stdout=r.stdout,stderr=r.stderr))
 return r
def tokens(r):return re.findall(r'^REPLAY (pt1_\S+)$',r.stdout,re.M)
def seeds(r):return list(map(int,re.findall(r'^FAIL .* seed=(\d+) \(',r.stdout,re.M)))
def assert_in(s,v):assert s in v,(s,v)
for cc in (opts.cc,opts.peer_cc):
 for app in ('codec','stock'):
  run(app,'--seeds','32',cc=cc,check=lambda r:assert_in('33/33',r.stdout))
  run(app,'--seeds','9223372036854775807:1',cc=cc,check=lambda r:assert_in('2/2',r.stdout))
for app in ('codec','stock'):
 r=run(app,'--seeds','1','--list-named')
 assert '(seeded)' in r.stdout and 'test_boundary' in r.stdout
for bad in ('0','-1','1:0','9223372036854775807:2','4097','2:100000','1:2:3','true'):
 run('codec','--seeds',bad,expected=1,check=lambda r:assert_in('seed',r.stderr))
run('codec','--seeds','4096',expected=1,check=lambda r:assert_in('4096 test processes',r.stderr))
run('codec','--seeds','1','--filter','*none',expected=1,check=lambda r:assert_in('no named tests match',r.stderr))
for app,file,old,new,oracle in [
 ('codec','codec.portal','buffer_write_int(b,n,2,false,false)','buffer_write_int(b,n,2,n%7==0,false)',lambda i: ((i%65536*197+23)%65536)%7==0 and (((i%65536*197+23)%65536)%256 != ((i%65536*197+23)%65536)//256)),
 ('stock','stock.portal','return ok<i64>(stock-units);','if units%7==0{return ok<i64>(stock-units+1);} return ok<i64>(stock-units);',lambda i: 0<=((i%103*17+3)%103-1)<=((i%101*31+7)%101) and ((i%103*17+3)%103-1)%7==0)]:
 path=root/app/file;orig=path.read_text();assert orig.count(old)==1
 try:
  path.write_text(orig.replace(old,new))
  gold=[i for i in range(32) if oracle(i)];assert gold
  r=run(app,'--seeds','32',expected=1)
  assert seeds(r)==gold,(app,seeds(r),gold)
  ts=tokens(r);assert len(ts)==len(gold)
  t=ts[0]
  decoded=json.loads(base64.urlsafe_b64decode(t[4:]+'='*(-len(t[4:])%4)))
  assert decoded[2]==gold[0]
  rr=run(app,'--replay',t,expected=1,cc=opts.peer_cc)
  assert seeds(rr)==[gold[0]] and tokens(rr)==[t]
  run(app,'--replay',t,'--filter','*',expected=1,check=lambda r:assert_in('omit filter/list',r.stderr))
  for bad in ('pt1_A','pt1_AAAA','pt1_'+('A'*4097),t+'='):
   run(app,'--replay',bad,expected=1,check=lambda r:assert_in('invalid replay token',r.stderr))
 finally:path.write_text(orig)
 run(app,'--replay',t,expected=1,check=lambda r:assert_in('source revision differs',r.stderr))
 run(app,'--seeds',f'{gold[0]}:1','--filter','*test_roundtrip' if app=='codec' else '*test_conservation',check=lambda r:assert_in('1/1',r.stdout))
# Legacy named runner still accepts existing zero-argument function.
legacy=root/'legacy';legacy.mkdir(exist_ok=True)
for name in ('main.portal','portal.json','named-tests.json'):
 shutil.copyfile(root/'codec'/name,legacy/name)
(legacy/'properties.portal').write_text('pub fn test_legacy()->i64{return 0;}\n')
run('legacy',check=lambda r:assert_in('PASS properties.portal::test_legacy\n1/1 named native tests passed\n',r.stdout))
# A legacy test writes the later test's source in the execution cwd.
# Both native modules must already have been compiled from the original snapshot.
mixed=root/'mixed';mixed.mkdir()
later='pub fn test_later(seed:i64)->i64 {if seed==7{return 1;} return 0;}\n'
(mixed/'later.portal').write_text(later)
(mixed/'writer.portal').write_text(f'pub fn test_write()->i64 {{let p:FilePatchReceipt=entry_patch(".","later.portal",{later.index("7")},"8",false); if p.status!=0||p.written!=1{{return 1;}} return 0;}}\n')
(mixed/'main.portal').write_text('fn main()->i64{return 0;}\n')
(mixed/'portal.json').write_text('{"name":"mixed","entry":"main.portal","tests":[]}\n')
(mixed/'named-tests.json').write_text('{"version":1,"modules":["writer.portal","later.portal"]}\n')
for cc in (opts.cc,opts.peer_cc):
 r=run('mixed','--seeds','7:2',expected=1,cc=cc)
 assert 'PASS writer.portal::test_write' in r.stdout and seeds(r)==[7] and 'PASS later.portal::test_later seed=8' in r.stdout
 t=tokens(r);assert len(t)==1
 replay=run('mixed','--replay',t[0],expected=1,cc=opts.peer_cc if cc==opts.cc else opts.cc)
 assert seeds(replay)==[7] and tokens(replay)==t and 'writer.portal' not in replay.stdout
 assert (mixed/'later.portal').read_text()==later
if opts.receipt:opts.receipt.write_text(json.dumps(receipts,indent=2))
print('PASS',len(receipts),'actual CLI invocations; deterministic seeded mutation and peer-compiler replay')
tmp.cleanup()
