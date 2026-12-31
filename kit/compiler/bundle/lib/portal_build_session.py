"""Trusted Linux local build-session prototype. Only explicit --keep-build sessions execute tests."""
import portal_layout as layout_names
import argparse, hashlib, json, os, pathlib, subprocess, sys, tempfile, threading
from types import SimpleNamespace
P=pathlib.Path

def parse_inventory(sdk,content):
  files={}
  for row in content.decode('utf8').splitlines():
   digest,rel=row.split('  ',1); r=P(rel); p=sdk/r
   if len(digest)!=64 or any(c not in '0123456789abcdef' for c in digest) or r.is_absolute() or '..' in r.parts or r.as_posix()!=rel or p in files or rel=='SHA256SUMS':
    raise ValueError('malformed SDK manifest')
   files[p]=digest
  return files

def manifest_files(sdk):
  files=parse_inventory(sdk,(sdk/'SHA256SUMS').read_bytes())
  for p,digest in files.items():
    if p.is_symlink() or hashlib.sha256(p.read_bytes()).hexdigest()!=digest:
      raise ValueError('SDK checksum mismatch '+str(p))
  return files

def verify_coverage(sdk,expected):
  files=set()
  for p in sdk.rglob('*'):
   if p.is_symlink():raise ValueError('symlink in SDK: '+str(p))
   if p.is_file():files.add(p)
   elif not p.is_dir():raise ValueError('non-regular SDK entry: '+str(p))
  if files!=set(expected)|{sdk/'SHA256SUMS'}:raise ValueError('SDK file coverage changed; restart')

def verified_inventory(sdk, expected, manifest_digest, stamp=None):
  """Check content and coverage in one walk, including the SDK file list."""
  remaining = {str(p): v for p,v in expected.items()}
  remaining[str(sdk/'SHA256SUMS')] = manifest_digest
  watched = {str(sdk): stamp(sdk.stat())} if stamp else {}
  def walk(folder):
    with os.scandir(folder) as entries:
      for item in entries:
        if item.is_symlink():
          raise ValueError('symlink in SDK: '+item.path)
        if stamp:
          watched[item.path] = stamp(item.stat(follow_symlinks=False))
        if item.is_dir(follow_symlinks=False):
          walk(item.path)
          continue
        if not item.is_file(follow_symlinks=False):
          raise ValueError('non-regular SDK entry: '+item.path)
        wanted = remaining.pop(item.path,None)
        if wanted is None:
          raise ValueError('SDK file coverage changed; restart')
        with open(item.path,'rb') as f:
          actual = hashlib.sha256(f.read()).hexdigest()
        if wanted != actual:
          raise ValueError('SDK checksum mismatch: '+item.path)
  walk(sdk)
  if remaining:
    raise ValueError('SDK file coverage changed; restart')
  return watched

class BuildSession:
 def __init__(self,sdk,workspace,*,preview=False,preload=False,graph=False):
  self.sdk=P(sdk).resolve(strict=True);self.workspace=P(workspace).resolve(strict=True)
  if threading.active_count()!=1 or not hasattr(os,'fork') or not sys.platform.startswith('linux'):
   raise ValueError('build session requires single-thread Linux fork')
  if self.workspace.is_relative_to(self.sdk) or self.sdk.is_relative_to(self.workspace):
   raise ValueError('SDK installation and workspace must be disjoint')
  manifest=self.sdk/'SHA256SUMS'
  if manifest.is_symlink() or not manifest.is_file():raise ValueError('invalid SDK manifest')
  content=manifest.read_bytes()
  self.files=parse_inventory(self.sdk,content)
  self.manifest_hash=hashlib.sha256(content).hexdigest()
  self.verify_sdk()
  sys.dont_write_bytecode=True;os.environ['PYTHONDONTWRITEBYTECODE']='1'
  sys.path.insert(0,str(self.sdk/'lib'))
  if preload or (self.sdk/'FRONTEND.bin').exists():
   from portal_image import activate
   activate()
  import portal,portal_project,portal_frontend,portal_native,portal_shared
  if graph:import portal_core as portal_compiler
  else:import portal_compiler
  for mod in (portal,portal_project,portal_frontend,portal_compiler,portal_native,portal_shared):
   if P(mod.__file__).resolve().parent != self.sdk/'lib':raise ValueError('SDK module provenance mismatch '+mod.__name__)
  self.portal=portal;self.project=portal_project
  self.preview=preview
  self.output_dir=portal_project.output_dir(preview)
  # No user source, package or native manifest loaded in parent.
 def verify_sdk(self,stamp=None):
  return verified_inventory(self.sdk,self.files,self.manifest_hash,stamp)
 def _inside(self,path,root=None):
  p=P(path).resolve()
  if not p.is_relative_to(root or self.workspace):raise ValueError('outside trusted workspace')
  return p
 def build(self,project,opt='O2',manifest=None,graph=None):
  if graph is None:self.verify_sdk()
  root=self._inside(self.workspace/P(project))
  descriptor=self._inside(root/layout_names.project(root),root)
  if not descriptor.is_file():raise ValueError('project manifest must exist directly in project root')
  if opt not in ('O0','O1','O2','O3','Os'):raise ValueError('invalid opt')
  if manifest is not None:manifest=self._inside(root/manifest,root)
  if threading.active_count()!=1:raise ValueError('fork session requires single thread')
  with tempfile.TemporaryFile() as stdout,tempfile.TemporaryFile() as stderr:
   sys.stdout.flush();sys.stderr.flush()
   pid=os.fork()
   if pid==0:
    try:
     os.dup2(stdout.fileno(),1);os.dup2(stderr.fileno(),2)
     with open(os.devnull,'rb') as null:os.dup2(null.fileno(),0)
     os.chdir(root)
     def compile_source(r,source,cmd,opts,output=None,capture=False):
      if cmd!='build' or capture:raise ValueError('build only')
      if graph is not None:
       return graph.compile(self.portal,r,source,opts,output)
      args=['--callables','build',str(source),'--source-root',str(r),'-o',str(output),'--opt',opts.opt]
      if opts.allow_effects is not None:args+=['--allow-effects',opts.allow_effects]
      if opts.native_manifest is not None:args+=['--native-manifest',str(opts.native_manifest)]
      sys.argv=[str(self.sdk/'lib/portal.py'),*args]
      try: status=self.portal.cli() or 0
      except SystemExit as exc:status=exc.code or 0
      return SimpleNamespace(returncode=status)
     # Use canonical project's own build and atomic output transaction.
     self.project.compile_source=compile_source
     args=['--project',str(root),'build','--opt',opt]
     if graph is not None:
      args=['--graph',*args,'--cc',graph.cc]
      if self.preview:args.append('--preview')
      if not getattr(graph,'monolithic',False):args.append('--incremental')
     if hasattr(graph,'cases'):
      args[args.index('build')]='test'
      args+=['--keep-build','--cases='+graph.cases]
      status=self.project.cli(args,before_keep=graph.check,pipeline=graph.pipeline) or 0
     elif manifest is not None:args+=['--native-manifest',str(manifest)]
     if not hasattr(graph,'cases'):status=self.project.cli(args) or 0
    except BaseException:
     import traceback;traceback.print_exc();status=1
    sys.stdout.flush();sys.stderr.flush()
    os._exit(status)
   _,status=os.waitpid(pid,0)
   stdout.seek(0);stderr.seek(0)
   return subprocess.CompletedProcess(['local-fork-build',str(root)],os.waitstatus_to_exitcode(status),stdout.read(),stderr.read())

MAX_LINE=65536
def protocol(argv=None):
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--sdk',required=True,type=P)
 p.add_argument('--workspace',required=True,type=P)
 p.add_argument('--keep-build',action='store_true',help='explicitly execute trusted graph tests and entry cases before retaining')
 p.add_argument('--preview',action='store_true',help='direct graph session builds and reuse to .portal/preview/NAME')
 p.add_argument('--graph-full',action='store_true',help='resident graph-v1 monolithic builds with validated reuse')
 p.add_argument('--events',action='store_true',help='opt in to Linux local change notifications for --graph-full')
 p.add_argument('--graph-incremental',action='store_true',help='graph-v1 projects only, reuse verified project and profile builds')
 p.add_argument('--roots',type=int,choices=range(1,5),help='stage --keep-build roots before tests with 1..4 isolated compiler workers')
 p.add_argument('--jobs',type=int,choices=range(1,9),help='parallel graph compiler limit, default 1')
 p.add_argument('--cc',help='fixed local C compiler for graph sessions')
 p.add_argument('--revalidate',action='store_true',help='always scan headers and relink a graph build')
 p.add_argument('--cache-entries',type=int,help='graph results to keep, 1..128 (default 16)')
 p.add_argument('--cache-kib',type=int,help='graph result payload budget in KiB, 1..262144 (default 8192)')
 p.add_argument('--object-dir',type=P,help='private absolute directory for cooperating local graph builders')
 p.add_argument('--object-kib',type=int,help='fixed shared native object capacity in KiB (default 65536)')
 p.add_argument('--test-history',action='store_true',help='reuse bounded tested revisions and unchanged import graphs with --keep-build')
 a=p.parse_args(argv)
 if a.roots and (not a.keep_build or a.jobs):p.error('--roots requires --keep-build without --jobs')
 if a.test_history and (not a.keep_build or a.revalidate):
  p.error('--test-history requires --keep-build without --revalidate')
 if a.keep_build and (a.preview or a.events or a.object_dir is not None or not (a.graph_full or a.graph_incremental)):
  p.error('--keep-build needs a graph backend without --events, --preview or --object-dir')
 if a.preview and not (a.graph_full or a.graph_incremental):p.error('--preview requires --graph-full or --graph-incremental')
 if a.graph_full and a.graph_incremental:p.error('choose one graph backend')
 if a.events and (not a.graph_full or a.revalidate):p.error('--events needs --graph-full without --revalidate')
 if a.jobs is not None and not a.graph_incremental:p.error('--jobs requires --graph-incremental')
 if a.object_dir is not None and (not a.graph_incremental or a.revalidate):
  p.error('object-dir requires --graph-incremental without --revalidate')
 if a.object_kib is not None and a.object_dir is None:p.error('object-kib requires --object-dir')
 if (a.cache_entries is not None or a.cache_kib is not None) and (not (a.graph_incremental or a.graph_full) or a.revalidate):
  p.error('cache limits require a graph session without --revalidate')
 if not (a.graph_incremental or a.graph_full) and (a.cc or a.revalidate):p.error('--cc and --revalidate require a graph session')
 try:
  session=BuildSession(a.sdk,a.workspace,preview=a.preview,preload=a.test_history,graph=a.graph_full or a.graph_incremental)
  if a.graph_full:
   from portal_full import FullSession
   session=FullSession(session,a.cc or 'gcc',a.revalidate,
                       16 if a.cache_entries is None else a.cache_entries,
                       8192 if a.cache_kib is None else a.cache_kib,a.events)
  if a.graph_incremental:
   from portal_warm import GraphSession
   session=GraphSession(session,a.cc or 'gcc',a.revalidate,
                        16 if a.cache_entries is None else a.cache_entries,
                        8192 if a.cache_kib is None else a.cache_kib)
   session.jobs=a.jobs or 1
   if a.object_dir is not None:
    from portal_objects import ObjectStore
    session.store=ObjectStore(a.object_dir,65536 if a.object_kib is None else a.object_kib,session.base)
 except (ValueError,OSError) as e:
  print('portal build-session: '+str(e),file=sys.stderr);return 1
 def send(x):print(json.dumps(x,ensure_ascii=True,separators=(',',':')),flush=True)
 while True:
  line=sys.stdin.buffer.readline(MAX_LINE+1)
  if not line:return 0
  if len(line)>MAX_LINE:
   send({'id':None,'status':'invalid_request','error':'request exceeds line limit'});return 1
  request_id=None
  try:
   def unique(pairs):
    d={}
    for k,v in pairs:
     if k in d:raise ValueError('duplicate request key')
     d[k]=v
    return d
   def invalid_constant(s):raise ValueError('invalid JSON constant')
   req=json.loads(line,object_pairs_hook=unique,parse_constant=invalid_constant)
   if req=={'quit':True} and type(req['quit']) is bool:
    send({'status':'bye'});return 0
   export=False
   if a.object_dir is not None and type(req) is dict:
    export=req.pop('export',False)
    if type(export) is not bool:raise ValueError('export must be boolean')
   receipt=None
   if type(req) is dict and 'native_receipt' in req:
    if not a.graph_incremental or a.object_dir is not None:
     raise ValueError('native_receipt needs --graph-incremental without --object-dir')
    receipt=req.pop('native_receipt')
    if type(receipt) is not str or not receipt:raise ValueError('native_receipt must be a nonempty relative path')
   if a.keep_build and type(req) is dict:
    cases=req.pop('cases',None)
    if type(cases) is not str or not cases or P(cases).is_absolute() or '..' in P(cases).parts or chr(0) in cases:
     raise ValueError('keep-build requires a project-relative cases path')
    if receipt is not None or 'native_manifest' in req:
     raise ValueError('keep-build session does not support native bindings')
   if type(req) is not dict or set(req)-{'id','project','opt','native_manifest'} or not {'id','project'}<=set(req):raise ValueError('invalid build request fields')
   if type(req['id']) not in (int,str):raise ValueError('id must be integer or string')
   request_id=req['id']
   if type(req['project']) is not str or not req['project']:raise ValueError('project must be nonempty path')
   if type(req.get('opt','O2')) is not str:raise ValueError('opt must be string')
   manifest=req.get('native_manifest')
   if manifest is not None and (type(manifest) is not str or not manifest):raise ValueError('native_manifest must be path or null')
   if a.keep_build:
    from portal_test_session import Tested
    result=Tested(session,cases,history=a.test_history,roots=a.roots).run(req['project'],req.get('opt','O2'))
   elif receipt is not None:result=session.build(req['project'],req.get('opt','O2'),manifest,receipt)
   elif a.object_dir is None:result=session.build(req['project'],req.get('opt','O2'),manifest)
   else:result=session.managed(req['project'],req.get('opt','O2'),manifest,export)
   send({**({'retained':result.retained} if hasattr(result,'retained') else {}),**({'artifact':result.artifact} if hasattr(result,'artifact') else {}),**({'cache':session.results.info()} if a.graph_incremental else {}),**({'cache':session.info()} if a.graph_full and not a.keep_build else {}),**({'cache':session.results.info()} if a.keep_build and a.graph_full else {}),'id':request_id,'status':'ok' if result.returncode==0 else 'build_failed','returncode':result.returncode,'stdout':result.stdout.decode('utf8','replace'),'stderr':result.stderr.decode('utf8','replace')})
  except (ValueError,OSError) as e:
   send({'id':request_id,'status':'invalid_request','error':str(e)})
if __name__=='__main__':sys.exit(protocol())
