#!/usr/bin/env python3
"""Explicit typed Portal project workflows on the qualified compiler.
The existing ordinary project tool remains unchanged."""
import portal_layout as layout_names
import argparse,json,os,pathlib,subprocess,sys,tempfile,selectors,signal,time,re,ctypes
import portal_workspace
ROOT=pathlib.Path(__file__).resolve().parent
def err(msg):raise portal_workspace.ProjectError(msg)
def compile_source(root,source,cmd,opts,output=None,capture=False):
 args=[sys.executable,'-B',str(ROOT/'portal.py'),*(['--edition','graph-v1'] if opts.graph else ['--callables']),cmd,str(source),'--source-root',str(root)]
 if output is not None:args+=['-o',str(output)]
 if opts.graph and getattr(opts,'incremental',False):
  cache=root/layout_names.cache(root)/'graph-incremental'
  if cache.is_symlink():err('graph incremental cache must not be a symlink')
  args+=['--incremental-dir',str(cache)]
 if getattr(opts,'opt',None) is not None:args+=['--opt',opts.opt]
 if getattr(opts,'cc',None) is not None:args+=['--cc',opts.cc]
 if getattr(opts,'allow_effects',None) is not None:args+=['--allow-effects',opts.allow_effects]
 if getattr(opts,'native_receipt',None) is not None:
  args+=['--native-receipt',opts.native_receipt]
 if getattr(opts,'native_manifest',None) is not None:
  manifest=opts.native_manifest
  if not manifest.is_absolute():manifest=root/manifest
  args+=['--native-manifest',str(manifest)]
 # A project build owns one compiler invocation. Keep run, test, check
 # and the ordinary launch path isolated as before.
 if getattr(opts,'jobs',None) is not None:
  if not (cmd=='build' and opts.command=='build' and opts.graph and opts.incremental and not capture):
   err('--jobs requires graph-v1 build --incremental')
  import portal
  caller=pathlib.Path.cwd()
  try:
   os.chdir(root)
   try:status=portal.cli(args[3:],jobs=opts.jobs) or 0
   except SystemExit as exc:status=exc.code or 0
  finally:os.chdir(caller)
  return subprocess.CompletedProcess(args,status)
 if getattr(opts,'isolated',None) is not None:
  if getattr(opts,'command',None)=='run' and opts.incremental:
   # Route compiler statistics to stderr without touching the program stream.
   return opts.isolated(root,args,capture,redirect=True)
  return opts.isolated(root,args,capture)
 return subprocess.run(args,cwd=root,capture_output=capture,text=capture,stdout=sys.stderr if getattr(opts,'command',None)=='run' and getattr(opts,'incremental',False) else None)
def output_dir(preview,root=None):
 return layout_names.cache(root)+('/preview' if preview else '/bin')
def build(root,name,entry,opts):
 folder=output_dir(getattr(opts,'preview',False),root)
 for path in (root/layout_names.cache(root),root/folder,root/folder/name):
  if path.is_symlink():err('output must not be a symlink: '+str(path))
 out=portal_workspace.contained(root,folder+'/'+name,'output')
 out.parent.mkdir(parents=True,exist_ok=True)
 with tempfile.TemporaryDirectory(prefix='portal-link-',dir=out.parent) as tmp:
  exe=pathlib.Path(tmp)/name
  if compile_source(root,entry,'build',opts,exe).returncode:
   print('Build failed; previous executable left unchanged.',file=sys.stderr);return None
  os.replace(exe,out)
 return out
# Explicit bounded black-box fixtures for the already declared entry executable.
# No manifest grammar or implicit shell execution; trusted native programs are not sandboxed.
CASE_LIMIT=1048576
def read_cases(root,path):
 path=portal_workspace.contained(root,path,'case manifest','.json',True)
 def unique(pairs):
  out={}
  for k,v in pairs:
   if k in out:err('duplicate case manifest key: '+k)
   out[k]=v
  return out
 if path.stat().st_size>4*CASE_LIMIT:err('case manifest too large')
 try:data=json.loads(path.read_text(encoding='utf-8'),object_pairs_hook=unique)
 except (UnicodeError,ValueError) as exc:err('invalid case manifest: '+str(exc))
 if not isinstance(data,dict) or set(data)!={'version','cases'} or type(data['version']) is not int or data['version']!=1 or not isinstance(data['cases'],list) or not 1<=len(data['cases'])<=256:err('case manifest requires version 1 and 1..256 cases')
 names=set();out=[];needed={'name','args','exit','stdout','stderr'}
 for c in data['cases']:
  if not isinstance(c,dict) or not needed<=set(c) or set(c)-needed-{'stdin','timeout_ms'}:err('invalid case fields')
  name=c['name']
  if not isinstance(name,str) or not re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.-]{0,63}',name) or name in names:err('invalid or duplicate case name')
  names.add(name)
  args=c['args']
  if not isinstance(args,list) or len(args)>128 or any(not isinstance(a,str) or '\0' in a for a in args):err('invalid case arguments: '+name)
  if type(c['exit']) is not int or not 0<=c['exit']<=255:err('invalid case exit: '+name)
  ms=c.get('timeout_ms',10000)
  if type(ms)is not int or not 1<=ms<=30000:err('invalid case timeout: '+name)
  texts=[]
  try:
   if any(not isinstance(c.get(k,''),str) for k in ('stdin','stdout','stderr')):err('case streams must be text: '+name)
   if sum(len(a.encode('utf-8')) for a in args)>65536:err('case arguments too large: '+name)
   for k in ('stdin','stdout','stderr'):
    b=c.get(k,'').encode('utf-8')
    if len(b)>CASE_LIMIT:err('case stream too large: '+name)
    texts.append(b)
  except UnicodeError:err('invalid case Unicode: '+name)
  out.append((name,args,c['exit'],ms,*texts))
 return out
def run_case(root,exe,case,*,capture=False,env=None,pass_fds=()):
 # Linux-only scoped subreaper for trusted case descendants. Restore the
 # prior flag, and never wait for an unrelated process group.
 libc=ctypes.CDLL(None,use_errno=True);previous=ctypes.c_int()
 if libc.prctl(37,ctypes.byref(previous),0,0,0) or libc.prctl(36,1,0,0,0):
  err('case supervisor could not establish Linux child reaper')
 try:return run_case_supervised(root,exe,case,capture=capture,env=env,pass_fds=pass_fds)
 finally:
  if libc.prctl(36,previous.value,0,0,0):err('case supervisor could not restore child reaper')
def run_case_supervised(root,exe,case,*,capture=False,env=None,pass_fds=()):
 name,args,expected,ms,stdin,want_out,want_err=case
 with tempfile.TemporaryFile() as inp:
  inp.write(stdin);inp.seek(0)
  p=subprocess.Popen([str(exe),*args],cwd=root,stdin=inp,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True,env=env,pass_fds=pass_fds)
  streams=[bytearray(),bytearray()];deadline=time.monotonic()+ms/1000;problem=None;leader_owned=True
  try:
   with selectors.DefaultSelector() as sel:
    sel.register(p.stdout,selectors.EVENT_READ,0);sel.register(p.stderr,selectors.EVENT_READ,1)
    while sel.get_map():
     remaining=deadline-time.monotonic()
     if remaining<=0:problem='timeout';break
     ready=sel.select(remaining)
     if not ready:problem='timeout';break
     for k,_ in ready:
      data=os.read(k.fd,65536)
      if not data:sel.unregister(k.fileobj);continue
      b=streams[k.data];b.extend(data)
      if len(b)>CASE_LIMIT:problem='output limit';break
     if problem:break
   # Observe the exit without reaping the leader; its reserved PID also
   # reserves the process-group identity until group cleanup completes.
   if not problem:
    while True:
     try:status=os.waitid(os.P_PID,p.pid,os.WEXITED|os.WNOHANG|os.WNOWAIT)
     except ChildProcessError:
      leader_owned=False;problem='case leader ownership lost';break
     if status is not None:break
     remaining=deadline-time.monotonic()
     if remaining<=0:problem='timeout';break
     time.sleep(min(0.005,remaining))
  finally:
   if leader_owned:
    # Keeping the leader unreaped avoids PID/group reuse before killpg.
    try:os.killpg(p.pid,signal.SIGKILL)
    except ProcessLookupError:pass
    try:p.wait(timeout=2)
    except subprocess.TimeoutExpired:problem='case cleanup timeout'
    else:
     # Any same-group descendants orphaned by the killed leader (or
     # fellow killed descendants) are now adopted by this subreaper.
     # No signal after leader reap; reap only children with this PGID.
     end=time.monotonic()+2
     while True:
      try:child,_=os.waitpid(-p.pid,os.WNOHANG)
      except ChildProcessError:break
      if child:continue
      if time.monotonic()>=end:problem='case descendant cleanup timeout';break
      time.sleep(0.005)
   p.stdout.close();p.stderr.close()
 if capture:return {'problem':problem,'exit':p.returncode,'stdout':bytes(streams[0]),'stderr':bytes(streams[1])}
 if problem:return problem
 if p.returncode!=expected:return f'exit: expected {expected}, got {p.returncode}'
 for label,got,want in [('stdout',streams[0],want_out),('stderr',streams[1],want_err)]:
  if got!=want:return f'{label}: expected {len(want)} bytes {want[:80]!r}, got {len(got)} bytes {bytes(got[:80])!r}'
 return None
def capture_fixtures(root, names):
    """Explicit regular data files; keep path and bytes bound to the preview."""
    if len(names) > 256:
        err('at most 256 fixture files')
    captured = {}
    remaining = 64 * 1024 * 1024
    for name in names:
        relative = pathlib.Path(name)
        if relative.is_absolute() or not relative.parts or '..' in relative.parts or relative.parts[0].startswith('.'):
            err('fixture requires a relative project data path: '+name)
        # Reject symlink aliases, including symlinked ancestor directories.
        path = root / relative
        if path.resolve() != path or not path.is_file():
            err('fixture must be a regular file without symlinks: '+name)
        key = relative.as_posix()
        if key in captured:
            err('duplicate fixture: '+key)
        if path.stat().st_size > remaining:
            err('fixtures exceed 64 MiB')
        with path.open('rb') as stream:
            body = stream.read(remaining + 1)
        remaining -= len(body)
        if remaining < 0:
            err('fixtures exceed 64 MiB')
        captured[key] = body
    return captured


def fixture_workspace(work, fixtures):
    for key, body in fixtures.items():
        path = work / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)


def run_fixture_case(root,exe,case,fixtures,*,temp_parent=None):
 if fixtures is None:return run_case(root,exe,case)
 with tempfile.TemporaryDirectory(prefix='entry-case-',dir=temp_parent) as folder:
  work=pathlib.Path(folder)
  fixture_workspace(work,fixtures)
  return run_case(work,exe,case)

def cli(argv=None,*,isolated=None,before_keep=None,pipeline=None):
 p=argparse.ArgumentParser(prog='portal',description=__doc__)
 p.add_argument('--graph',action='store_true',help=argparse.SUPPRESS)
 p.add_argument('--project',type=pathlib.Path,default=pathlib.Path.cwd())
 sub=p.add_subparsers(dest='command',required=True)
 for cmd in ('check','build','test','run','effects'):
  q=sub.add_parser(cmd)
  q.add_argument('--native-manifest',type=pathlib.Path,help='trusted native ABI manifest relative to project root or absolute within it')
  if (argv if argv is not None else sys.argv[1:])[:1]==['--graph']:
   if cmd=='check':q.add_argument('--diagnostics',choices=('grouped','json'),help='check all graph roots in isolated workers and group exact source causes')
   if cmd=='test':q.add_argument('--keep-build',action='store_true',help='atomically retain the graph-v1 entry only after all tests and --cases pass')
   if cmd=='build':q.add_argument('--preview',action='store_true',help='write .portal/preview/NAME and leave .portal/bin unchanged')
   if cmd=='build':q.add_argument('--jobs',type=int,choices=range(1,9),help='single-process graph driver and up to N concurrent incremental C compilations')
   q.add_argument('--native-receipt',help='explicit trusted static preparation receipt relative to the graph project')
  q.add_argument('--allow-effects')
  if cmd in ('check','build','test','run'):q.add_argument('--cc',help='explicit trusted C driver executable (default gcc)')
  if cmd in ('build','test','run'):q.add_argument('--opt',choices=('O0','O1','O2','O3','Os'))
  if cmd in ('build','run','test') and (argv if argv is not None else sys.argv[1:])[:1]==['--graph']:q.add_argument('--incremental',action='store_true',help='reuse compatible module objects in .portal/graph-incremental')
  if cmd=='run':q.add_argument('args',nargs=argparse.REMAINDER)
  if cmd=='test':
   q.add_argument('--cases',help='explicit project-relative JSON entry-process cases')
   q.add_argument('--fixture',action='append',default=[],help='relative data file; fresh copy per entry case (repeatable)')
   q.add_argument('--named',help='explicit project-relative named native test manifest')
   q.add_argument('--filter',action='append',default=[],help='named qualified ID glob, repeat to OR')
   q.add_argument('--list-named',action='store_true')
   q.add_argument('--test-timeout-ms',type=int,help='named test timeout per process')
   q.add_argument('--seeds',help='named seeded tests: COUNT or START:COUNT')
   q.add_argument('--replay',help='re-run one exact revision-bound seeded test')
 q=sub.add_parser('add');q.add_argument('path',type=pathlib.Path);q.add_argument('--alias')
 q=sub.add_parser('update');q.add_argument('alias');q.add_argument('path',type=pathlib.Path)
 sub.add_parser('package-check')
 q=sub.add_parser('semantic',help='inspect or verify/apply a reviewed function body');q.add_argument('semantic_args',nargs=argparse.REMAINDER)
 a=p.parse_args(argv)
 a.isolated=isolated
 try:
  if pipeline is not None:pipeline.configure(a)
  if getattr(a,'jobs',None) is not None and not a.incremental:err('--jobs requires graph-v1 build --incremental')
  a.cc=portal_workspace.select_cc(getattr(a,'cc',None))
  root=portal_workspace.locate(a.project)
  if getattr(a,'incremental',False) and not a.graph:err('typed callable incremental builds are not qualified; use a full build')
  if a.graph and a.command=='semantic':err('graph-v1 supports check, test, build, run, effects and local packages only; semantic mode not qualified')
  if a.command=='semantic':
   return subprocess.run([sys.executable,'-B',str(ROOT/'portal_semantic.py'),'--project',str(root),*a.semantic_args]).returncode
  fixture_data=None
  if getattr(a,'fixture',[]):
   if not a.cases or a.named is not None:err('--fixture requires --cases, separate from named tests')
   fixture_data=capture_fixtures(root,a.fixture)
  a.fixture_data=fixture_data
  pending=None
  if getattr(a,'keep_build',False):
   from portal_keep import Candidate
   pending=Candidate(root,a)
  reporting=bool(getattr(a,'diagnostics',None))
  if a.command=='check' and pipeline is not None and pipeline.roots is not None:
   a.check_source_snapshot=pipeline.check_snapshot(root)
  name,entry,tests,native=portal_workspace.read_manifest(root,with_native=True,graph=a.graph,allow_missing=reporting)
  if pending:pending.target(name)
  if native is not None:err('canonical project-native source config is distinct; use explicit --native-manifest or ordinary project mode')
  if a.command in ('add','update','package-check'):
   cmd='package-'+a.command if a.command!='package-check' else a.command
   args=[sys.executable,'-B',str(ROOT/'portal.py'),*(['--edition','graph-v1'] if a.graph else ['--callables']),cmd,str(root)]
   if a.command!='package-check':
    args.append(str(a.path.resolve()))
    if a.alias:args+=['--alias',a.alias]
   return subprocess.run(args,cwd=root).returncode
  if a.command=='check':
   sources=[entry,*tests]
   results=(pipeline.check_results(root,a,sources,compile_source,reporting=reporting)
            if pipeline is not None and pipeline.roots is not None else None)
   if reporting:
    from portal_check_report import check
    return check(root,sources,a,compile_source,results)
   fails=0
   if results is None:results=(compile_source(root,source,'check',a) for source in sources)
   for source,r in zip(sources,results,strict=True):
    if r is None:err('project source missing during check: '+str(source.relative_to(root)))
    fails+=bool(r.returncode)
    print(('FAIL' if r.returncode else 'OK')+' check '+str(source.relative_to(root)),flush=True)
   return int(bool(fails))
  if a.command=='effects':
   reports={}
   for source in [entry,*tests]:
    r=compile_source(root,source,'effects',a,capture=True)
    if r.returncode:print(r.stderr,end='',file=sys.stderr);return 1
    reports[source.relative_to(root).as_posix()]=json.loads(r.stdout)
   print(json.dumps({'version':1,'project':name,'entries':reports},sort_keys=True));return 0
  if a.command in ('build','run'):
   out=build(root,name,entry,a)
   if out is None:return 1
   if a.command=='build':print('Built '+str(out.relative_to(root)));return 0
   args=a.args[1:] if a.args and a.args[0]=='--' else a.args
   return subprocess.run([str(out),*args],cwd=root).returncode
  if a.command=='test':
   if a.named is not None:
    if a.graph:err('named tests are not qualified in graph-v1; use ordinary manifest tests or --cases')
    if a.cases is not None or a.native_manifest is not None or a.allow_effects is not None:err('named test mode is separate from entry cases/native/effect options')
    args=[sys.executable,'-B',str(ROOT/'portal_named_test.py'),'--project',str(root),'--manifest',a.named]
    if a.opt is not None:args+=['--opt',a.opt]
    if a.cc is not None:args+=['--cc',a.cc]
    if a.list_named:args+=['--list']
    if a.test_timeout_ms is not None:args+=['--timeout-ms',str(a.test_timeout_ms)]
    if a.seeds is not None:args+=['--seeds',a.seeds]
    if a.replay is not None:args+=['--replay',a.replay]
    for pattern in a.filter:args+=['--filter',pattern]
    return subprocess.run(args,cwd=root).returncode
   if a.filter or a.list_named or a.test_timeout_ms is not None or a.seeds is not None or a.replay is not None:err('named test options require --named')
   cases=read_cases(root,a.cases) if a.cases is not None else []
   if not tests and not cases:err('manifest has no tests')
   passes=0
   from contextlib import nullcontext
   with tempfile.TemporaryDirectory(prefix='portal-native-test-',dir=pending.out.parent if pending else None) as tmp, (
       pipeline.prepare(root,a,tests,entry,name,pathlib.Path(tmp),compile_source)
       if pipeline and pipeline.roots and (pipeline.roots>1 or getattr(pipeline,"stage_single",False)) else nullcontext()):
    for i,source in enumerate(tests):
     exe=pathlib.Path(tmp)/str(i)
     r=compile_source(root,source,'build',a,exe)
     if r.returncode:print('FAIL '+str(source.relative_to(root))+' (compile)',flush=True);continue
     try:status=subprocess.run([str(exe)],cwd=root,timeout=10).returncode
     except subprocess.TimeoutExpired:print('FAIL '+str(source.relative_to(root))+' (timeout)',flush=True);continue
     if status==0:passes+=1
     print(('PASS' if status==0 else 'FAIL')+' '+str(source.relative_to(root)),flush=True)
    if cases:
     entry_exe=pathlib.Path(tmp)/(name if pending else 'entry')
     if compile_source(root,entry,'build',a,entry_exe).returncode:
      print('FAIL entry cases (compile)',flush=True)
     else:
      if pending:pending.seal(entry_exe)
      for case in cases:
       failure=run_fixture_case(root,entry_exe,case,fixture_data,temp_parent=tmp)
       if failure:print('FAIL case '+case[0]+' ('+failure+')',flush=True)
       else:passes+=1;print('PASS case '+case[0],flush=True)
    if fixture_data is not None and capture_fixtures(root,a.fixture)!=fixture_data:
     err('fixtures changed during tests; discard results')
    total=len(tests)+len(cases)
    print(f'{passes}/{total} native tests passed')
    if pending and passes==total:
     if before_keep:before_keep(pending)
     pending.commit()
    return int(passes!=total)
 except (OSError,ValueError,portal_workspace.ProjectError) as exc:
  print('portal project: '+str(exc),file=sys.stderr);return 1
if __name__=='__main__':sys.exit(cli())
