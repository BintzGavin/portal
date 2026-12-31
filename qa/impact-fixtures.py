"""Run with an installed Portal executable. Disposable native fixture controls."""
import hashlib,json,os,subprocess,sys,tempfile,shutil
from pathlib import Path
portal=str(Path(sys.argv[1]).resolve())
assert Path(portal).is_file()
checks=0
def call(root,*args,code=0):
    global checks
    p=subprocess.run([portal,'impact',*args],cwd=root,text=True,capture_output=True,timeout=60)
    assert p.returncode==code,(args,p.returncode,p.stdout,p.stderr)
    checks+=1
    return json.loads(p.stdout) if p.stdout.strip() else p.stderr
with tempfile.TemporaryDirectory(prefix='portal-fixtures-') as d:
    root=Path(d)
    (root/'portal.json').write_text('{"name":"fixture","edition":"graph-v1","entry":"main.portal","tests":[]}')
    (root/'main.portal').write_text('''fn main()->i64 {
 let input:result<str>=try_read_file(arg(1));
 if !is_ok(input){print("missing\\n");return 1;}
 print(value(input));
 if eq(arg(2),"write"){
  let w:result<writer>=writer_create("files/output.txt");if !is_ok(w){return 2;}
  let n:result<i64>=writer_write(value(w),"changed\\n");if !is_ok(n){return 3;}
  if !is_ok(writer_close(value(w))){return 4;}
 }
 return 0;
}''')
    (root/'files').mkdir(); f=root/'files'/'input.txt';f.write_text('original\n')
    (root/'not-in-fixtures.txt').write_text('outside\n')
    cases=[dict(name='write',args=['files/input.txt','write'],stdout='original\n',stderr='',exit=0),dict(name='read',args=['files/input.txt','read'],stdout='original\n',stderr='',exit=0),dict(name='not-declared',args=['not-in-fixtures.txt','read'],stdout='missing\n',stderr='',exit=1),dict(name='no-cross-case-output',args=['files/output.txt','read'],stdout='missing\n',stderr='',exit=1)]
    manifest=root/'cases.json';manifest.write_text(json.dumps(dict(version=1,cases=cases)))
    args=['--cases','cases.json','--fixture','files/input.txt']
    first=call(root,*args);assert first['status']=='preview' and first['entry_cases']['fixtures']=={'files/input.txt':hashlib.sha256(f.read_bytes()).hexdigest()}
    f.write_text('edited\n'); assert 'reviewed plan changed' in call(root,*args,'--expect',first['plan'],'--run',code=1)
    f.write_text('original\n'); verified=call(root,*args,'--expect',first['plan'],'--run');assert verified['status']=='cases-passed' and all(x['outcome']=='passed' for x in verified['entry_cases']['results'])
    assert f.read_text()=='original\n' and not (root/'files'/'output.txt').exists()
    # Failure stays failure, even when source and fixtures are unchanged.
    cases[1]['stdout']='incorrect\n';manifest.write_text(json.dumps(dict(version=1,cases=cases)))
    failure=call(root,*args,'--run',code=1);assert failure['status']=='failed' and failure['entry_cases']['results'][1]['outcome']=='failed'
    assert 'requires --cases' in call(root,'--fixture','files/input.txt',code=1)
    assert 'duplicate fixture' in call(root,*args,'--fixture','files/input.txt',code=1)
    assert 'relative project data path' in call(root,'--cases','cases.json','--fixture','../anything',code=1)
    assert 'relative project data path' in call(root,'--cases','cases.json','--fixture',str(f),code=1)
    (root/'alias').symlink_to(f)
    assert 'regular file without symlinks' in call(root,'--cases','cases.json','--fixture','alias',code=1)
    assert 'regular file without symlinks' in call(root,'--cases','cases.json','--fixture','missing',code=1)
    assert 'regular file without symlinks' in call(root,'--cases','cases.json','--fixture','files',code=1)
    # Compatibility: without --fixture, the ordinary cwd remains the project.
    manifest.write_text(json.dumps(dict(version=1,cases=[dict(name='ordinary',args=['not-in-fixtures.txt','read'],stdout='outside\n',stderr='',exit=0)])))
    normal=call(root,'--cases','cases.json','--run');assert normal['status']=='cases-passed' and 'fixtures' not in normal['entry_cases']
print(f'{checks} native impact fixture invocations passed')
