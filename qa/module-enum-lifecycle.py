"""Managed RC39→40 upgrade, rollback and reselect using the exact source kits."""
import argparse,hashlib,json,pathlib,subprocess,sys,tempfile
p=argparse.ArgumentParser(description=__doc__);p.add_argument('old',type=pathlib.Path);p.add_argument('new',type=pathlib.Path);a=p.parse_args()
old=a.old.resolve(strict=True);new=a.new.resolve(strict=True)
def pin(kit):return hashlib.sha256((kit/'compiler/bundle/SHA256SUMS').read_bytes()).hexdigest()
with tempfile.TemporaryDirectory(prefix='portal-enum-lifecycle-')as td:
 w=pathlib.Path(td);home=w/'managed';portal=home/'current/bin/portal'
 def run(*args,code=0):
  q=subprocess.run(list(map(str,args)),cwd=w,capture_output=True,timeout=180)
  assert q.returncode==code,(args,q.returncode,q.stdout[-400:],q.stderr[-1200:]);return q
 def select(kit,*opts):
  run(sys.executable,'-B',kit/'install.py',home,*opts,'--doctor')
  run(sys.executable,'-B',kit/'install.py',home,'--verify')
  i=json.loads(run(portal,'--version','--json').stdout);assert i['source_sha256']==pin(kit)
  print('selected',i['kit'],i['source_sha256'],flush=True)
 def build(path,out):
  run(portal,'compiler','--edition','graph-v1','build',path,'--cc','/usr/bin/gcc','-o',out)
  return hashlib.sha256(out.read_bytes()).hexdigest()
 (w/'stock.portal').write_text('pub enum Status { Available; Missing; }\npub fn classify(n:i64)->Status{if n>0{return Status::Available;}return Status::Missing;}')
 main=w/'main.portal';main.write_text('use "stock.portal" as stock;\nfn main()->i64{let s:stock::Status=stock::classify(5);match s{stock::Status::Available{print("available");return 0;}stock::Status::Missing{return 2;}}}')
 flat=w/'flat.portal';flat.write_text((w/'stock.portal').read_text()+'\n'+main.read_text().split('\n',1)[1].replace('stock::',''))
 legacy=w/'legacy';app=w/'app'
 select(old);legacy_sha=build(flat,legacy);assert run(legacy).stdout==b'available'
 select(new,'--upgrade');assert build(flat,legacy)==legacy_sha;app_sha=build(main,app);assert run(app).stdout==b'available'
 select(old,'--rollback',pin(old));assert build(flat,legacy)==legacy_sha
 assert run(portal,'compiler','--edition','graph-v1','build',main,'--cc','/usr/bin/gcc','-o',app,code=1).stderr
 assert hashlib.sha256(app.read_bytes()).hexdigest()==app_sha
 select(new,'--use',pin(new));assert build(flat,legacy)==legacy_sha and build(main,app)==app_sha and run(app).stdout==b'available'
 print('RC39→40→39→40 exact legacy executable, old compiler refuses imported enum without replacing output, reselected new executable/output exact PASS')
