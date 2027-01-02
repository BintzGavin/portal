"""Focused native driver workflow qualification, actual Clang/GCC.
Use unversioned exact RC98+candidate; no toolchain install or publication.
"""
import argparse,hashlib,json,os,selectors,shlex,shutil,subprocess,sys,tempfile
from pathlib import Path
p=argparse.ArgumentParser()
for name in ('base','kit','held','out','clang'):p.add_argument('--'+name,type=Path,required=True)
a=p.parse_args();base=a.base.resolve();kit=a.kit.resolve();held=a.held.resolve();clang=a.clang.resolve()
out=a.out.resolve();out.mkdir(parents=True,exist_ok=False)
assert clang.is_file()
normal=os.environ.copy();normal['PYTHONDONTWRITEBYTECODE']='1'
def sha(b):return hashlib.sha256(b).hexdigest()
def run(args,env=normal,cwd=None,input=None):
 z=subprocess.run(list(map(str,args)),env=env,cwd=cwd,input=input,capture_output=True,timeout=120)
 return z.returncode,z.stdout,z.stderr
def ok(args,**kw):
 z=run(args,**kw);assert z[0]==0,(args,z);return z
def expected_failure(args,**kw):
 z=run(args,**kw);assert z[0]!=0,(args,z);return z
def active(h):return(h/'current').resolve().name
rows=[]
def record(case,**kw):rows.append(dict(case=case,**kw))
def phase_count(log,phase):return log.read_text().splitlines().count(phase)
def install(k,h,*args,env=normal):return ok([sys.executable,'-B',k/'install.py',h,*args],env=env)
def session(portal,workspace,args,requests,env=normal,callback=None):
 proc=subprocess.Popen([str(portal),'check-session','--workspace',str(workspace),*map(str,args)],env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,bufsize=1)
 res=[]
 try:
  with selectors.DefaultSelector()as sel:
   sel.register(proc.stdout,selectors.EVENT_READ)
   def reply():
    assert sel.select(30),'session reply timeout'
    line=proc.stdout.readline()
    assert line,('session ended',proc.poll())
    return json.loads(line)
   ready=reply();assert ready.get('ready')is True,ready
   for i,req in enumerate(requests):
    if callback:callback('before',i,req,None)
    proc.stdin.write(json.dumps(req)+'\n');proc.stdin.flush()
    r=reply();res.append(r)
    if callback:callback('after',i,req,r)
   proc.stdin.write('{"quit":true}\n');proc.stdin.flush();assert reply()=={'bye':True}
   proc.stdin.close();assert proc.wait(timeout=10)==0,proc.stderr.read()
   assert not proc.stderr.read()
  return ready,res
 finally:
  if proc.poll()is None:proc.kill();proc.wait()
def source_request(path,**kw):return {'source':str(path),'root':str(path.parent),**kw}
def comparable(r):
 # Exact status/diagnostic/native proof fields; process/time/SDK-bound key differ.
 return {k:r[k]for k in ('exit','stdout','stderr','cache','cached','generated_sha256','native_runtime_header','assist')if k in r}
with tempfile.TemporaryDirectory(prefix='portal-explicit-driver-')as td:
 root=Path(td);tools=root/'toolbin';tools.mkdir();log=root/'driver.log';log.write_text('')
 # Do not claim a GCC-free distribution: the installed host GCC libraries,
 # headers/startup objects remain present. Only GCC driver discovery is absent.
 python=Path(sys.executable).resolve()
 for name,src in [('python3',python)]+[(n,Path(shutil.which(n)).resolve())for n in ('ld','as','addr2line','ar','ranlib')if shutil.which(n)]:
  (tools/name).symlink_to(src)
 driver=tools/'selected-clang'
 wrapper='''#!/bin/sh
phase=other
for a in "$@"; do
 case "$a" in
  -dumpmachine) phase=target;;
  -fsyntax-only) phase=syntax;;
  -o) if [ "$phase" = other ]; then phase=build; fi;;
 esac
done
printf '%s\\n' "$phase" >> LOG
exec CLANG "$@"
'''.replace('LOG',shlex.quote(str(log))).replace('CLANG',shlex.quote(str(clang)))
 driver.write_text(wrapper);driver.chmod(0o755)
 env=normal.copy();env['PATH']=str(tools)
 assert shutil.which('gcc',path=env['PATH'])is None
 assert shutil.which('selected-clang',path=env['PATH'])==str(driver)
 b=base/'compiler/bundle/bin/portal';c=kit/'compiler/bundle/bin/portal'
 # Fresh install preflight must fail before creating the home when selection
 # is absent/misplaced; preserve existing default path.
 invalid=root/'invalid-home'
 z=expected_failure([sys.executable,'-B',kit/'install.py',invalid,'--cc','selected-clang'],env=env)
 assert b'--cc requires --doctor'in z[2] and not invalid.exists()
 z=expected_failure([sys.executable,'-B',kit/'install.py',invalid,'--doctor','--cc','does-not-exist'],env=env)
 assert b'C driver not found'in z[2] and not invalid.exists()
 home=root/'managed'
 start=phase_count(log,'build')
 z=install(kit,home,'--source-only','--doctor','--cc','selected-clang',env=env)
 assert phase_count(log,'build')-start==2
 install(kit,home,'--verify',env=env);source_slot=active(home);P=home/'current/bin/portal'
 assert not(home/'current/FRONTEND.bin').exists()
 record('source-install-doctor',native_build_calls=2,slot=source_slot,gcc_on_path=False)
 start=phase_count(log,'build')
 install(kit,home,'--upgrade','--precompile','--doctor','--cc',driver,env=env)
 assert phase_count(log,'build')-start==2
 image_slot=active(home);assert image_slot!=source_slot and (home/'current/FRONTEND.bin').is_file()
 install(kit,home,'--verify',env=env)
 record('image-upgrade-doctor',native_build_calls=2,slot=image_slot)
 # Native failure must not switch the current version.
 bad=tools/'failing-clang'
 bad.write_text(wrapper.replace('exec '+shlex.quote(str(clang))+' "$@"','if [ "$phase" = build ]; then exit 17; fi\nexec '+shlex.quote(str(clang))+' "$@"'));bad.chmod(0o755)
 start=phase_count(log,'build')
 z=expected_failure([sys.executable,'-B',kit/'install.py',home,'--use',source_slot,'--doctor','--cc',bad],env=env)
 assert active(home)==image_slot and phase_count(log,'build')-start==1
 install(kit,home,'--verify',env=env)
 install(kit,home,'--use',source_slot,'--doctor','--cc',driver,env=env)
 assert active(home)==source_slot
 install(kit,home,'--verify',env=env)
 record('failed-selection-preserves-active-and-successful-reselection',failed_driver_calls=1,slot=source_slot)
 # Existing explicit support probe uses real driver and both native checks.
 support=json.loads(ok([P,'support','--cc',driver],env=env)[1])
 assert support['ok'] and support['driver']['family']=='clang' and support['doctor']=='pass'
 record('actual-explicit-support-probe',driver=support['driver'],inventory=support['inventory'],doctor=support['doctor'])
 # Two held independent native programs, with no GCC executable on PATH.
 facts=json.loads((held/'cases.json').read_text());fixtures=held/'fixtures'
 for name in ('catalog','worker'):
  source=held/'portal'/f'{name}.portal';exe=root/name
  ok([P,'compiler','build',source,'--cc',driver,'-o',exe],env=env)
  n=0
  for case in facts:
   if case['task']!=name:continue
   path=fixtures/case['name']
   if name=='catalog':
    z=run([exe,path,'old.tsv','new.tsv'],env=env)
    assert z==(case['rc'],(path/'oracle').read_bytes(),b''),case
   else:
    z=run([exe],env=env,input=(path/'input').read_bytes())
    expected=[json.loads(l)for l in (path/'oracle').read_bytes().splitlines()]
    assert z[0]==case['rc'] and not z[2] and [json.loads(l)for l in z[1].splitlines()]==expected,case
   n+=1
  record('held-'+name,cases=n,binary_sha256=sha(exe.read_bytes()))
 # Relative driver path is resolved in caller cwd, not the source workspace.
 source_root=root/'diagnose-project';source_root.mkdir();fault=source_root/'fault.portal'
 fault.write_text('fn quotient(x:i64)->i64 {\n return 42/x;\n}\nfn main()->i64 {return quotient(0);}\n')
 start=phase_count(log,'build')
 z=run([P,'diagnose','--cc',Path('toolbin')/'selected-clang','--source-root',source_root,fault],env=env,cwd=root)
 report=json.loads(z[1])
 assert z[0]==1 and report['status']=='runtime_failed' and report['exit']==1 and report['problem'] is None and 'invalid division' in report['stderr']['text'] and phase_count(log,'build')-start==1,report
 frames=report['source_frames'];assert any(f['file']=='fault.portal' and f['line']==4 and f['native_symbol']=='f_main' for f in frames) and {'lt_panic','lt_div'}<={f['native_symbol'] for f in report['native_frames']}, report
 record('clang-native-debug-fault-stack',status=report['status'],frames=[{'file':f['file'],'line':f['line'],'native_symbol':f['native_symbol']}for f in frames],driver_build_calls=1)
 # Default GCC actual diagnosis on the exact same source, old vs candidate.
 oldz=run([b,'diagnose','--source-root',source_root,fault]);newz=run([c,'diagnose','--source-root',source_root,fault]);assert oldz[0]==newz[0]==1;old=json.loads(oldz[1]);new=json.loads(newz[1])
 assert old['status']==new['status']=='runtime_failed'
 semantic=lambda r:[(f['file'],f['line'],f['native_symbol'])for f in r['source_frames']]
 assert semantic(old)==semantic(new) and old['exit']==new['exit']
 record('default-gcc-native-debug-parity',frames=semantic(old))
 # Retained fresh sessions: ordinary, typed, graph, assist, emit-c, edit and recovery.
 work=root/'session';work.mkdir();main=work/'main.portal';orig='fn main()->i64 {print("ok");return 0;}\n';main.write_text(orig)
 typed=work/'typed.portal';typed.write_text('fn make(x:i64)->fn(i64)->i64{return lambda(x)(y:i64)->i64{return x+y;};} fn main()->i64{let f:fn(i64)->i64=make(3);return f(4)-7;}\n')
 graph=work/'graph.portal';graph.write_text('fn main()->i64{let x:vec<i64>=vec_new<i64>();push(x,7);return get(x,0)-7;}\n')
 reqs=[source_request(main),source_request(main),source_request(typed,callables=True),source_request(graph,edition='graph-v1'),source_request(main,mode='assist',limit=0),source_request(main,mode='emit-c'),source_request(main),source_request(main),source_request(main),source_request(main)]
 counts=[];before=[]
 def fresh_cb(stage,i,req,r):
  if stage=='before':
   if i==6:main.write_text(orig.replace('"ok"','"edited"'))
   if i==7:main.write_text(orig.replace('return 0','return missing'))
   if i==8:main.write_text(orig)
   if i==9:driver.write_text(wrapper+'\n# changed direct executable\n')
   before.append(phase_count(log,'syntax'))
  else:
   change=phase_count(log,'syntax')-before[-1];counts.append(change)
   if i==9:assert 'restart check session'in r.get('protocol_error','') and change==0,r
   elif i==7:assert r['exit']!=0 and 'missing'in r['stderr'] and change==0,r
   elif i==5:
    assert r['exit']==0 and r['stdout'] and change==0,r
    direct=ok([P,'compiler','emit-c',main],env=env)[1].decode();assert r['stdout']==direct
   elif i==4:assert r['exit']==0 and r['assist']['ok'] and change>=1,r
   else:assert r['exit']==0 and r['cache']=='bypass' and change==1,r
 ready,res=session(P,work,['--cc','selected-clang'],reqs,env,fresh_cb)
 assert ready['check_policy']=='fresh-native' and ready['target']
 record('explicit-clang-fresh-session',target=ready['target'],native_syntax_calls_per_request=counts,ordinary_typed_graph_assist=True,emit_c_parity=True,edit_recovery=True,driver_mutation_refusal=True)
 driver.write_text(wrapper);driver.chmod(0o755)
 for flag in ('--native-runtime-check','--precompile-runtime'):
  z=expected_failure([P,'check-session','--workspace',work,'--cc',driver,flag],env=env)
  assert b'omit --cc'in z[2]
 record('explicit-driver-rejects-gcc-only-header-options',count=2)
 # Default GCC existing receipt + PCH behaviors. Keep exact status/diagnostics;
 # omit elapsed/PID/epoch receipt keys, which intentionally reflect the SDK.
 for flags in ([],['--native-runtime-check'],['--precompile-runtime']):
  if flags==['--precompile-runtime']:qs=[source_request(main,mode='assist',limit=0,compact=True)]
  else:qs=[source_request(main),source_request(main),source_request(main),source_request(main)]
  def baseline_cb(stage,i,req,r):
   if stage=='before' and flags!=['--precompile-runtime']:
    if i==2:main.write_text(orig.replace('return 0','return missing'))
    if i==3:main.write_text(orig)
  main.write_text(orig);br,bo=session(b,work,flags,qs,normal,baseline_cb)
  main.write_text(orig);cr,co=session(c,work,flags,qs,normal,baseline_cb)
  assert [comparable(x)for x in bo]==[comparable(x)for x in co],(flags,bo,co)
  if not flags:assert bo[0]['cache']=='miss' and bo[1]['cache']=='hit',bo
  headers={k:br[k]for k in ('runtime_header_bytes','native_runtime_headers')if k in br}
  assert set(headers)=={k for k in ('runtime_header_bytes','native_runtime_headers')if k in cr}
  if 'native_runtime_headers'in headers:assert {k:bool(v)for k,v in headers['native_runtime_headers'].items()}=={k:bool(v)for k,v in cr['native_runtime_headers'].items()}
  if 'runtime_header_bytes'in headers:assert bool(headers['runtime_header_bytes'])==bool(cr['runtime_header_bytes'])
  record('legacy-default-gcc-'+(' '.join(flags)or'dependency-receipt'),modes=[{k:r[k]for k in ('exit','cache','cached','native_runtime_header')if k in r}for r in bo],runtime_headers=headers)
 install(kit,home,'--verify',env=env)
(out/'explicit-driver-qualification.json').write_text(json.dumps({'scope':'Pinned actual Linux GNU Clang, no GCC driver on controlled PATH; existing host GCC libraries/headers may be used. No new platform or ABI claim. Existing default GCC check result receipts and PCH options retained.','controls':rows},indent=2)+'\n')
print(json.dumps({'controls':len(rows),'result':'pass'},indent=2))

# Worker audit: actual RC98 install.py --doctor --cc, portal diagnose --cc and
# portal check-session --cc all rejected explicit argument (before writes).
# Candidate source overlay and this harness syntax compiled with no workspace
# writes. Expected pre-version source manifest a4ba4a6372f51bfa3d0ae158972ddb8fefe0c85773bc9ba2c635347c8bb2dab9,
# kit be0162614239829a3990928eecd1aa36737104492c24115549832049be3644ec.
# Actual native qualification not executed by read-only worker.

