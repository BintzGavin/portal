"""Managed RC45→46 upgrade/rollback/reselection, retained output and package pin."""
import argparse,hashlib,json,pathlib,subprocess,sys,tempfile
p=argparse.ArgumentParser(description=__doc__);p.add_argument('old',type=pathlib.Path);p.add_argument('new',type=pathlib.Path);a=p.parse_args()
old=a.old.resolve(strict=True);new=a.new.resolve(strict=True)
def pin(kit):return hashlib.sha256((kit/'compiler/bundle/SHA256SUMS').read_bytes()).hexdigest()
with tempfile.TemporaryDirectory(prefix='portal-float-wire-lifecycle-')as td:
 w=pathlib.Path(td);home=w/'managed';portal=home/'current/bin/portal'
 def run(*args,code=0):
  q=subprocess.run(list(map(str,args)),cwd=w,capture_output=True,timeout=180)
  assert q.returncode==code,(args,q.returncode,q.stdout[-400:],q.stderr[-1200:]);return q
 def select(kit,*opts):
  run(sys.executable,'-B',kit/'install.py',home,*opts,'--doctor');run(sys.executable,'-B',kit/'install.py',home,'--verify')
  i=json.loads(run(portal,'--version','--json').stdout);assert i['source_sha256']==pin(kit)
  print('selected',i['kit'],i['source_sha256'],flush=True)
 def build(path,out,rc=0):
  return run(portal,'compiler','--edition','graph-v1','build',path,'--cc','/usr/bin/gcc','-o',out,code=rc)
 def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
 legacy=w/'legacy.portal';legacy.write_text('fn plus(x:i64)->i64{return x+1;}fn main()->i64{let f:fn(i64)->i64=plus;print_i64(f(41));return 0;}')
 app=w/'new.portal';app.write_text('fn main()->i64{let b:buffer=buffer_new();let r:result<i64>=buffer_write_f32(b,-0f32,true);if !is_ok(r){return 2;}let x:f32=value(read_f32_be(buffer_value(b),0));if !f32_signbit(x){return 3;}print("done");return 0;}')
 old_bin=w/'legacy';new_bin=w/'new';select(old);build(legacy,old_bin);legacy_sha=sha(old_bin);assert run(old_bin).stdout==b'42'
 select(new,'--upgrade');build(legacy,old_bin);assert sha(old_bin)==legacy_sha;build(app,new_bin);new_sha=sha(new_bin);assert run(new_bin).stdout==b'done'
 select(old,'--rollback',pin(old));build(legacy,old_bin);assert sha(old_bin)==legacy_sha
 assert build(app,new_bin,1).stderr and sha(new_bin)==new_sha
 select(new,'--use',pin(new));build(legacy,old_bin);build(app,new_bin);assert sha(old_bin)==legacy_sha and sha(new_bin)==new_sha and run(new_bin).stdout==b'done'
 print('RC45→46→45→46 exact legacy artifact, RC45 finite IEEE binary wire refusal retains output, RC46 reselection exact output PASS')
