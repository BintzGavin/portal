from pathlib import Path
import argparse,hashlib,json,os,random,selectors,shlex,shutil,subprocess,sys,tempfile,time
p=argparse.ArgumentParser()
for key in ('prior-kit','kit','held','warehouse','oracle','prior-qa','out'):p.add_argument('--'+key,type=Path,required=True)
p.add_argument('--gcc',default='gcc');p.add_argument('--clang',required=True);p.add_argument('--pin-cpu',type=int)
a=p.parse_args()
prior=a.prior_kit.resolve();kit=a.kit.resolve();held=a.held.resolve();qa=a.prior_qa.resolve()
out=a.out.resolve();out.mkdir(parents=True,exist_ok=False)
if a.pin_cpu is not None:os.sched_setaffinity(0,{a.pin_cpu})
os.environ['PYTHONDONTWRITEBYTECODE']='1'
def sha(b):return hashlib.sha256(b).hexdigest()
def run(args,*,cwd=None,env=None,input=None):
 z=subprocess.run(list(map(str,args)),cwd=cwd,env=env,input=input,capture_output=True,timeout=120)
 return z.returncode,z.stdout,z.stderr
def ok(args,**kw):
 z=run(args,**kw);assert z[0]==0,(args,z[2]);return z
def install(k,h,*flags):return ok([sys.executable,'-B',k/'install.py',h,*flags])
def slot(h):return(h/'current').resolve().name
def command(P,root,verb,cc,*args):return [P,'--project',root,verb,'--cc',cc,*args]
def mkproject(root,source,tests=(),extra=None):
 root.mkdir()
 (root/'portal.json').write_text(json.dumps(dict(name=root.name,entry='main.portal',tests=list(tests),**(extra or {})))+'\n')
 (root/'main.portal').write_text(source)
def native(P,root,cc):
 ok(command(P,root,'build',cc));return root/'.portal/bin'/root.name
rows=[];timing=[]
def compare(label,old,new,success=True):
 assert old==new,(label,old,new)
 if success is not None:assert (old[0]==0)==success,(label,old)
 rows.append({'case':label,'exit':old[0],'stdout_sha256':sha(old[1]),'stderr_sha256':sha(old[2])})
def timed(args):
 with tempfile.TemporaryFile()as stdout,tempfile.TemporaryFile()as stderr:
  start=time.monotonic_ns();p=subprocess.Popen(list(map(str,args)),stdout=stdout,stderr=stderr)
  _,status,usage=os.wait4(p.pid,0);p.returncode=os.waitstatus_to_exitcode(status)
  wall=(time.monotonic_ns()-start)/1e6
  stdout.seek(0);stderr.seek(0);o=stdout.read();e=stderr.read()
  assert p.returncode==0 and not e,(p.returncode,e)
  return dict(cpu_ms=(usage.ru_utime+usage.ru_stime)*1e3,wall_ms=wall,process_peak_rss_kib=usage.ru_maxrss,stdout_sha256=sha(o))
with tempfile.TemporaryDirectory(prefix='portal-ordinary-rc98-')as td:
 root=Path(td);warehouse=root/'warehouse';warehouse.mkdir()
 for f in a.warehouse.glob('*'):
  if f.is_file():shutil.copyfile(f,warehouse/f.name)
 cases=json.loads(a.oracle.read_text());expected=cases[-1]['want'];expected_bytes=(' '.join(map(str,expected))+'\n').encode()
 (out/'warehouse-oracle.json').write_text(json.dumps(cases,indent=2)+'\n')
 for app in ('catalog','worker'):mkproject(root/app,(held/'portal'/f'{app}.portal').read_text())
 mkproject(root/'vector',(qa/'vector-extend/controls.portal').read_text())
 fixture=held/'fixtures';heldcases=json.loads((held/'cases.json').read_text())
 iso=root/'isolate'
 mkproject(iso,'record Same { x:i64; } fn main()->i64{let v:Same=Same(4);return v.x-4;}',['one.portal','bad.portal','two.portal','generic.portal'])
 (iso/'one.portal').write_text('record Same { x:str; } fn main()->i64{let v:Same=Same("ok");if eq(v.x,"ok"){return 0;}return 1;}')
 (iso/'bad.portal').write_text('record Same { q:bool; } fn main()->i64{return missing;}')
 (iso/'two.portal').write_text('enum Same { A; B; } fn main()->i64{if Same::A==Same::A{return 0;}return 1;}')
 (iso/'generic.portal').write_text('fn id<T>(x:T)->T{return x;} fn main()->i64{return id<i64>(0);}')
 closure='fn apply(x:i64)->fn(i64)->i64{return lambda(x)(y:i64)->i64{return x+y;};} fn main()->i64{let f:fn(i64)->i64=apply(18);print_i64(f(24));return 0;}'
 mkproject(root/'typed',closure);mkproject(root/'graph',closure,extra={'edition':'graph-v1'})
 for profile,flag,cc in [('source','--source-only',a.gcc),('image','--precompile',a.clang)]:
  cc=str(Path(shutil.which(cc) or cc).resolve())
  h=root/f'home-{profile}';install(prior,h,flag);install(prior,h,'--verify');prev=slot(h);P=h/'current/bin/portal'
  assert ok([P,'--version'])[1].strip()==b'1.22.0-rc.97'
  assert ((h/'current/FRONTEND.bin').is_file())==(profile=='image')
  def suite(P):
   results={}
   for app in ('catalog','worker','warehouse','vector'):
    work=root/app;results[app+'-check']=ok(command(P,work,'check',cc));exe=native(P,work,cc);results[app+'-binary']=sha(exe.read_bytes())
    if app=='warehouse':
     assert ok([exe])[1]==expected_bytes;results[app+'-tests']=ok(command(P,work,'test',cc))
    if app=='vector':assert ok([exe])[1]==b'OK'
    for c in heldcases:
     if c['task']!=app:continue
     data=fixture/c['name']
     if app=='catalog':
      z=run([exe,data,'old.tsv','new.tsv']);assert z==(c['rc'],(data/'oracle').read_bytes(),b''),c;results[c['name']]=sha(z[1])
     elif app=='worker':
      z=run([exe],input=(data/'input').read_bytes());wanted=[json.loads(x)for x in (data/'oracle').read_bytes().splitlines()]
      assert z[0]==c['rc'] and not z[2] and [json.loads(x)for x in z[1].splitlines()]==wanted,c;results[c['name']]=sha(z[1])
    if app=='worker':
     with subprocess.Popen([exe],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)as proc:
      frames=(fixture/'worker-29/input').read_bytes().splitlines(keepends=True)
      wanted=[json.loads(x)for x in (fixture/'worker-29/oracle').read_bytes().splitlines()]
      try:
       with selectors.DefaultSelector()as sel:
        sel.register(proc.stdout,selectors.EVENT_READ)
        for i,frame in enumerate(frames):
         proc.stdin.write(frame if frame.endswith(b'\n')else frame+b'\n');proc.stdin.flush()
         assert sel.select(5),'missing interactive response'
         assert json.loads(proc.stdout.readline())==wanted[i]
       proc.stdin.close();assert proc.wait(timeout=5)==0 and not proc.stderr.read()
      finally:
       if proc.poll() is None:proc.kill()
     results['interactive_worker_frames']=len(frames)
   for name in ('typed','graph'):
    args=[P,*(['--callables']if name=='typed'else []),'--project',root/name]
    results[name+'-check']=ok([*args,'check','--cc',cc]);results[name+'-run']=ok([*args,'run','--cc',cc]);assert results[name+'-run'][1]==b'42'
   return results
  stock=suite(P)
  wrapper=root/f'count-{profile}';log=root/f'calls-{profile}'
  wrapper.write_text('#!/bin/sh\nphase=other\nfor arg in "$@"; do case "$arg" in -fsyntax-only) phase=syntax;; -dumpmachine) phase=target;; esac; done\nprintf "%s\\n" "$phase" >> '+shlex.quote(str(log))+'\nexec '+shlex.quote(cc)+' "$@"\n')
  wrapper.chmod(0o755);log.write_text('')
  ok(command(P,warehouse,'check',wrapper));stock_calls=log.read_text().splitlines()
  assert stock_calls.count('syntax')==9 and stock_calls.count('target')==9
  old_bad={v:run(command(P,iso,v,cc))for v in ('check','test')}
  assert all(z[0]==1 and b'missing'in z[2]for z in old_bad.values())
  assert b'OK check two.portal'in old_bad['check'][1] and b'PASS two.portal'in old_bad['test'][1]
  sourcefile=warehouse/'stock.portal';original=sourcefile.read_bytes()
  def edit_cycle(P):
   outrows=[]
   for changed,want in [(False,expected),(True,(expected[0],expected[1]+expected[0],expected[2])),(False,expected)]:
    sourcefile.write_bytes(original.replace(b'units*(j+1)',b'units*(j+2)')if changed else original)
    ok(command(P,warehouse,'check',cc));exe=native(P,warehouse,cc);z=ok([exe])
    assert z[1]==(' '.join(map(str,want))+'\n').encode();outrows.append(sha(exe.read_bytes()))
   assert outrows[0]!=outrows[1] and outrows[0]==outrows[2]
   return outrows
  old_edit=edit_cycle(P)
  install(kit,h,'--upgrade',flag);install(kit,h,'--verify');new=slot(h)
  assert prev!=new and ok([P,'--version'])[1].strip()==b'1.22.0-rc.98'
  assert ((h/'current/FRONTEND.bin').is_file())==(profile=='image')
  assert suite(P)==stock
  log.write_text('');ok(command(P,warehouse,'check',wrapper));assert log.read_text().splitlines()==stock_calls
  for v,z in old_bad.items():compare(profile+':isolated-'+v,z,run(command(P,iso,v,cc)),False)
  assert edit_cycle(P)==old_edit
  env=os.environ.copy();env['PYTHONPATH']=str(root);oldP=h/'versions'/prev/'bin/portal'
  compare(profile+':pythonpath',run(command(oldP,warehouse,'check',cc),env=env),run(command(P,warehouse,'check',cc),env=env))
  exe=warehouse/'.portal/bin/warehouse';oldsha=sha(exe.read_bytes());entry=warehouse/'main.portal';old_entry=entry.read_bytes()
  entry.write_bytes(old_entry.replace(b'return 0;',b'return missing;'))
  compare(profile+':invalid-build',run(command(oldP,warehouse,'build',cc)),run(command(P,warehouse,'build',cc)),False)
  assert sha(exe.read_bytes())==oldsha;entry.write_bytes(old_entry)
  rng=random.Random(98)
  for rep in range(3):
   choices=[('rc97',oldP),('rc98',P)];rng.shuffle(choices)
   for name,launcher in choices:timing.append(dict(profile=profile,rep=rep,version=name,**timed(command(launcher,warehouse,'check',cc))))
  assert len({r['stdout_sha256']for r in timing if r['profile']==profile})==1
  install(kit,h,'--rollback',prev);install(kit,h,'--verify')
  assert slot(h)==prev and ok([P,'--version'])[1].strip()==b'1.22.0-rc.97'
  assert sha(native(P,warehouse,cc).read_bytes())==stock['warehouse-binary']
  install(kit,h,'--use',new);install(kit,h,'--verify')
  assert slot(h)==new and ok([P,'--version'])[1].strip()==b'1.22.0-rc.98'
  assert sha(native(P,warehouse,cc).read_bytes())==stock['warehouse-binary']
  rows.append({'profile':profile,'compiler_version':ok([cc,'--version'])[1].decode().splitlines()[0],'old_slot':prev,'new_slot':new,'suite':{k:v for k,v in stock.items()if not isinstance(v,tuple)},'driver_operations':stock_calls,'semantic_edit_binary_sha256':old_edit,'verified_upgrade':True,'verified_rollback':True,'verified_reselection':True})
(out/'installed-qualification.json').write_text(json.dumps(rows,indent=2)+'\n')
(out/'installed-check-pairs.json').write_text(json.dumps(timing,indent=2)+'\n')
print('RC98 managed source / image scoped installed qualification passed.')
