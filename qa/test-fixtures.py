"""Exercise ordinary and retained native fixture cases on a disposable project."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

P=str(Path(sys.argv[1]).resolve())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def check(root,*args,expected=0,contains=None):
 global count
 r=subprocess.run([P,*args],cwd=root,capture_output=True,text=True,timeout=60)
 assert r.returncode==expected,(args,r.returncode,r.stdout,r.stderr)
 if contains:assert contains in r.stdout+r.stderr,(args,r.stdout,r.stderr)
 count+=1
 return r
count=0
with tempfile.TemporaryDirectory(prefix='fixture-test-') as work:
 root=Path(work)
 manifest=root/'portal.json'
 manifest.write_text('{"name":"fixture","edition":"graph-v1","entry":"main.portal","tests":[]}')
 (root/'main.portal').write_text('''fn main()->i64 {
 let r:result<str>=try_read_file(arg(1));
 if !is_ok(r){print("missing\\n");return 1;}
 print(value(r));
 if eq(arg(2),"write"){
  let w:result<writer>=writer_create("files/output.txt");if !is_ok(w){return 2;}
  if !is_ok(writer_write(value(w),"new\\n")){return 3;}
  if !is_ok(writer_close(value(w))){return 4;}
 }
 return 0;
}''')
 (root/'files').mkdir()
 f=root/'files/input.txt';f.write_text('original\n')
 (root/'outside.txt').write_text('outside\n')
 cases=[dict(name='write',args=['files/input.txt','write'],stdout='original\n',stderr='',exit=0),
  dict(name='second',args=['files/output.txt','read'],stdout='missing\n',stderr='',exit=1),
  dict(name='outside',args=['outside.txt','read'],stdout='missing\n',stderr='',exit=1)]
 m=root/'cases.json'
 def save(c):m.write_text(json.dumps(dict(version=1,cases=c)))
 save(cases)
 args=['test','--cases','cases.json','--fixture','files/input.txt']
 check(root,*args,contains='3/3 native tests passed')
 assert f.read_text()=='original\n' and not (root/'files/output.txt').exists()
 check(root,*args,'--keep-build',contains='Kept ')
 exe=root/'.portal/bin/fixture';previous=sha(exe)
 check(root,'fast',*args,'--keep-build',contains='Kept ')
 assert sha(exe)==previous
 check(root,'test','--fixture','files/input.txt',expected=1,contains='requires --cases')
 check(root,*args,'--fixture','files/input.txt',expected=1,contains='duplicate fixture')
 check(root,'test','--cases','cases.json','--fixture','../outside',expected=1,contains='relative project data path')
 check(root,'test','--cases','cases.json','--fixture',str(f),expected=1,contains='relative project data path')
 (root/'alias').symlink_to(f)
 check(root,'test','--cases','cases.json','--fixture','alias',expected=1,contains='without symlinks');(root/'alias').unlink()
 check(root,'test','--cases','cases.json','--fixture','missing',expected=1,contains='without symlinks')
 # A real wrong output cannot replace the already-qualified executable.
 bad=[dict(cases[0],stdout='wrong\n'),*cases[1:]];save(bad)
 check(root,*args,'--keep-build',expected=1,contains='FAIL case write')
 assert sha(exe)==previous
 # Actual native module-side mutation of the original fixture is detected and prevents retention.
 save(cases)
 (root/'mutate.portal').write_text('''fn main()->i64{
 let t:result<TxnData>=txn_open("files/input.txt");if !is_ok(t){return 1;}
 let v:TxnData=value(t);
 if !is_ok(txn_write(v.handle,"changed\\n")){return 2;}
 if !is_ok(txn_close(v.handle)){return 3;}return 0;
}''')
 data=json.loads(manifest.read_text());data['tests']=['mutate.portal'];manifest.write_text(json.dumps(data))
 check(root,*args,'--keep-build',expected=1,contains='fixtures changed during tests')
 assert f.read_text()=='changed\n' and sha(exe)==previous
 # Ordinary no-flag behavior still runs in the project directory.
 data['tests']=[];manifest.write_text(json.dumps(data));f.write_text('original\n')
 save([dict(name='ordinary',args=['outside.txt','read'],stdout='outside\n',stderr='',exit=0)])
 check(root,'test','--cases','cases.json',contains='1/1 native tests passed')
 print(f'{count} native ordinary/retained fixture invocations passed')
