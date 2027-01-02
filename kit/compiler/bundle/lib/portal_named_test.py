#!/usr/bin/env python3
"""Explicit named native tests with optional bounded seed ranges and replay."""
import portal_layout as layout_names
import argparse, fnmatch, json, pathlib, sys, tempfile, os, hashlib, base64, re
import portal_workspace, portal_compiler, portal_core, portal_project as pp
from portal_frontend import CallableParser
class Rejected(Exception):pass
def reject(s):raise Rejected(s)
def digest(b):return hashlib.sha256(b).hexdigest()
def snapshot(root,omit=None):
 out={}
 for base,dirs,files in os.walk(root):
  d=pathlib.Path(base)
  dirs[:]=sorted(x for x in dirs if x not in ('.git',*layout_names.CACHES,'__pycache__') and d/x!=omit)
  for x in dirs+files:
   p=d/x
   if p.is_symlink():reject('symlink unsupported: '+str(p.relative_to(root)))
   if p.is_dir():continue
   if not p.is_file():reject('nonregular file unsupported')
   out[p.relative_to(root).as_posix()]=p.read_bytes()
 if len(out)>10000 or sum(map(len,out.values()))>64*1024*1024:reject('snapshot size limit')
 return out
def revision(files):
 return digest(json.dumps([(k,digest(v)) for k,v in sorted(files.items())],separators=(',',':')).encode())

def unique(pairs):
 d={}
 for k,v in pairs:
  if k in d:reject('duplicate manifest key '+k)
  d[k]=v
 return d
def discover(root,path,*,seeded=False):
 p=portal_workspace.contained(root,path,'named test manifest','.json',True)
 d=json.loads(p.read_text(),object_pairs_hook=unique)
 if not isinstance(d,dict) or set(d)!={'version','modules'} or type(d['version']) is not int or d['version']!=1 or not isinstance(d['modules'],list) or not 1<=len(d['modules'])<=256:reject('expected version 1 and 1..256 test modules')
 result={}
 for rel in d['modules']:
  p=portal_workspace.contained(root,rel,'named module','.portal',True)
  rel=p.relative_to(root).as_posix()
  if rel in result:reject('duplicate named module '+rel)
  parser=CallableParser(p.read_text(),p)
  _,_,fs=parser.program()
  tests=[]
  for n,args,r,_ in fs:
   if not n.startswith('test_'):continue
   is_seeded=seeded and len(args)==1 and args[0][1]=='i64'
   if n=='test_' or '<' in n or (args and not is_seeded) or r!='i64' or n not in parser.exports:
    reject(rel+'::'+n+' requires public non-generic fn test_NAME()->i64'+(' or fn test_NAME(seed:i64)->i64' if seeded else ''))
   if any(n==x[0] for x in tests):reject('duplicate test '+rel+'::'+n)
   tests.append((n,is_seeded))
  if not tests:reject('no named tests in '+rel)
  result[rel]=tests if seeded else [n for n,_ in tests]
 return result
MAX_SEED=(1<<63)-1
MAX_RUNS=4096
def seed_range(text):
 if len(text)>42 or not re.fullmatch(r'[0-9]+(?::[0-9]+)?',text):reject('seeds must be COUNT or START:COUNT')
 parts=[int(x) for x in text.split(':')]
 start,count=parts if len(parts)==2 else (0,parts[0])
 if not 1<=count<=MAX_RUNS or start>MAX_SEED or count-1>MAX_SEED-start:reject('seed range outside bounds')
 return range(start,start+count)
def replay_token(rev,name,seed):
 raw=json.dumps([rev,name,seed],ensure_ascii=True,separators=(',',':')).encode()
 token='pt1_'+base64.urlsafe_b64encode(raw).decode().rstrip('=')
 if len(token)>4096:reject('replay token exceeds 4096 bytes')
 return token
def parse_replay(token,rev):
 if len(token)>4096 or not re.fullmatch(r'pt1_[A-Za-z0-9_-]+',token):reject('invalid replay token')
 try:
  raw=base64.urlsafe_b64decode(token[4:]+'='*(-len(token[4:])%4))
  value=json.loads(raw)
  if (not isinstance(value,list) or len(value)!=3 or not isinstance(value[0],str)
      or not isinstance(value[1],str) or type(value[2]) is not int or not 0<=value[2]<=MAX_SEED
      or replay_token(*value)!=token):reject('invalid replay token')
 except (ValueError,UnicodeError,TypeError):reject('invalid replay token')
 if value[0]!=rev:reject('replay source revision differs; use --seeds SEED:1 on the changed source')
 return value[1],value[2]
def write_snapshot(stage,files):
 for k,v in files.items():
  path=stage/k;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(v)
def build_named_module(stage,m,names,a,files=None):
 # Legacy uses the existing shared stage; seeded mode has a separate exact
 # compile snapshot per module, discarded after retaining its native runner.
 work=pathlib.Path(tempfile.mkdtemp(prefix='portal-named-launch-',dir=stage))
 source=work/'runner.portal';exe=work/'runner'
 imports=os.path.relpath(stage/m,work)
 text='use '+json.dumps(imports)+' as cases;\nfn main()->i64 {\n'+''.join('if eq(arg(1),'+json.dumps(n)+') {return cases::'+n+('(value(parse_i64(arg(2))))' if prop else '()')+';}\n' for n,prop in names)+'return 125;\n}\n'
 source.write_text(text)
 if files is not None and snapshot(stage,omit=work)!=files:reject('seeded compile snapshot differs')
 r=pp.compile_source(stage,source,'build',a,exe,capture=True)
 if files is not None and (snapshot(stage,omit=work)!=files or source.read_text()!=text):reject('seeded compile inputs changed')
 if r.returncode:
  print(r.stderr,end='',file=sys.stderr)
  for n,_ in names:print('FAIL '+m+'::'+n+' (compile)')
  return None
 return exe
def run_named_module(stage,m,names,exe,a,seeds,rev,expected_digest=None):
 passed=0
 for n,prop in names:
  name=m+'::'+n
  for seed in seeds if prop else (None,):
   if expected_digest is not None and (exe.is_symlink() or not exe.is_file() or digest(exe.read_bytes())!=expected_digest):
    reject('compiled seeded runner changed before execution')
   args=[n] if seed is None else [n,str(seed)]
   label=name if seed is None else name+' seed='+str(seed)
   case=(label,args,0,a.timeout_ms,b'',b'',b'')
   if prop:
    with tempfile.TemporaryDirectory(prefix='portal-seeded-case-') as cwd:
     failure=pp.run_case(pathlib.Path(cwd),exe,case)
   else:failure=pp.run_case(stage,exe,case)
   if failure:
    print('FAIL '+label+' ('+failure+')')
    if prop:print('REPLAY '+replay_token(rev,name,seed))
   else:print('PASS '+label);passed+=1
 return passed
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--project',type=pathlib.Path,required=True);p.add_argument('--manifest',default='named-tests.json')
 p.add_argument('--filter',action='append',default=[],help='qualified test ID glob, repeat to OR')
 p.add_argument('--list',action='store_true');p.add_argument('--opt',choices=('O0','O1','O2','O3','Os'),default='O2')
 p.add_argument('--cc',help='explicit trusted C driver executable (default gcc)')
 p.add_argument('--timeout-ms',type=int,default=10000)
 group=p.add_mutually_exclusive_group();group.add_argument('--seeds');group.add_argument('--replay')
 a=p.parse_args();a.cc=portal_workspace.select_cc(a.cc);a.graph=False
 seeded=a.seeds is not None or a.replay is not None
 if a.replay is not None and (a.filter or a.list):reject('--replay selects exactly one test; omit filter/list')
 seeds=seed_range(a.seeds) if a.seeds is not None else ()
 if not 1<=a.timeout_ms<=30000:reject('timeout must be 1..30000 ms')
 root=portal_workspace.locate(a.project);files=snapshot(root)
 with tempfile.TemporaryDirectory(prefix='portal-named-test-') as tmp:
  stage=pathlib.Path(tmp)
  write_snapshot(stage,files)
  _,_,_,native=portal_workspace.read_manifest(stage,with_native=True)
  if native:reject('native config not supported by this named-test pilot')
  rev=revision(files)
  if a.replay is not None:
   target,seed=parse_replay(a.replay,rev);seeds=(seed,)
  else:target=None
  mods=discover(stage,a.manifest,seeded=seeded)
  if not seeded:mods={m:[(n,False) for n in names] for m,names in mods.items()}
  chosen={m:[(n,prop) for n,prop in names if (target==m+'::'+n and prop if target is not None else not a.filter or any(fnmatch.fnmatchcase(m+'::'+n,f) for f in a.filter))] for m,names in mods.items()}
  chosen={m:n for m,n in chosen.items() if n}
  if not chosen:reject('no named tests match filter')
  if a.list:
   for m,names in chosen.items():
    for n,prop in names:print(m+'::'+n+(' (seeded)' if prop else ''))
   return 0
  passed=0;count=sum(len(seeds) if prop else 1 for names in chosen.values() for _,prop in names)
  if seeded and not any(prop for names in chosen.values() for _,prop in names):reject('no seeded tests match')
  if seeded and count>MAX_RUNS:reject('seeded run exceeds 4096 test processes')
  if seeded:
   for m,names in chosen.items():
    for n,prop in names:
     if prop:replay_token(rev,m+'::'+n,seeds[-1])
  if seeded:
   # Compile the entire selected cohort from independently restored source
   # snapshots before executing ANY tests. No legacy side effect can modify
   # the source used by a later seeded test. Hold binaries outside the cwd.
   with tempfile.TemporaryDirectory(prefix='portal-seeded-runners-') as artifacts:
    compiled=[]
    for i,(m,names) in enumerate(chosen.items()):
     with tempfile.TemporaryDirectory(prefix='portal-seeded-compile-',dir=artifacts) as tmp_build:
      build_stage=pathlib.Path(tmp_build);write_snapshot(build_stage,files)
      exe=build_named_module(build_stage,m,names,a,files)
      if exe is None:continue
      retained=pathlib.Path(artifacts)/str(i)
      os.replace(exe,retained)
      compiled.append((m,names,retained,digest(retained.read_bytes())))
    for m,names,exe,expected_digest in compiled:
     passed+=run_named_module(stage,m,names,exe,a,seeds,rev,expected_digest)
  else:
   for m,names in chosen.items():
    exe=build_named_module(stage,m,names,a)
    if exe is not None:passed+=run_named_module(stage,m,names,exe,a,seeds,rev)
  print(f'{passed}/{count} named native tests passed')
  if revision(snapshot(root))!=revision(files):reject('project changed during named test run')
  return int(passed!=count)
if __name__=='__main__':
 try:sys.exit(main())
 except (Rejected,portal_workspace.ProjectError,portal_core.Error,portal_compiler.Error,OSError,ValueError,KeyError) as e:
  print('portal named test: '+str(e),file=sys.stderr);sys.exit(1)
