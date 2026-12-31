#!/usr/bin/env python3
"""Explicit named native tests on exact Portal p14, no compiler changes."""
import portal_layout as layout_names
import argparse, fnmatch, json, pathlib, sys, tempfile, os, hashlib
import portal_workspace, portal_compiler, portal_core, portal_project as pp
from portal_frontend import CallableParser
class Rejected(Exception):pass
def reject(s):raise Rejected(s)
def digest(b):return hashlib.sha256(b).hexdigest()
def snapshot(root):
 out={}
 for base,dirs,files in os.walk(root):
  d=pathlib.Path(base)
  dirs[:]=sorted(x for x in dirs if x not in ('.git',*layout_names.CACHES,'__pycache__'))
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
def discover(root,path):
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
   if n=='test_' or '<' in n or args or r!='i64' or n not in parser.exports:reject(rel+'::'+n+' requires public non-generic fn test_NAME()->i64')
   if n in tests:reject('duplicate test '+rel+'::'+n)
   tests.append(n)
  if not tests:reject('no named tests in '+rel)
  result[rel]=tests
 return result
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--project',type=pathlib.Path,required=True);p.add_argument('--manifest',default='named-tests.json')
 p.add_argument('--filter',action='append',default=[],help='qualified test ID glob, repeat to OR')
 p.add_argument('--list',action='store_true');p.add_argument('--opt',choices=('O0','O1','O2','O3','Os'),default='O2')
 p.add_argument('--cc',help='explicit trusted C driver executable (default gcc)')
 p.add_argument('--timeout-ms',type=int,default=10000);a=p.parse_args();a.cc=portal_workspace.select_cc(a.cc)
 if not 1<=a.timeout_ms<=30000:reject('timeout must be 1..30000 ms')
 root=portal_workspace.locate(a.project);files=snapshot(root)
 with tempfile.TemporaryDirectory(prefix='portal-named-test-') as tmp:
  stage=pathlib.Path(tmp)
  for k,v in files.items():
   path=stage/k;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(v)
  _,_,_,native=portal_workspace.read_manifest(stage,with_native=True)
  if native:reject('native config not supported by this named-test pilot')
  mods=discover(stage,a.manifest)
  chosen={m:[n for n in names if not a.filter or any(fnmatch.fnmatchcase(m+'::'+n,f) for f in a.filter)] for m,names in mods.items()}
  chosen={m:n for m,n in chosen.items() if n}
  if not chosen:reject('no named tests match filter')
  if a.list:
   for m,names in chosen.items():
    for n in names:print(m+'::'+n)
   return 0
  passed=0;count=sum(map(len,chosen.values()))
  for i,(m,names) in enumerate(chosen.items()):
   # synthetic root is inside staged project, but never overwrites its files
   work=pathlib.Path(tempfile.mkdtemp(prefix='portal-named-launch-',dir=stage))
   source=work/'runner.portal';exe=work/'runner'
   imports=os.path.relpath(stage/m,work)
   source.write_text('use '+json.dumps(imports)+' as cases;\nfn main()->i64 {\n'+''.join('if eq(arg(1),'+json.dumps(n)+') {return cases::'+n+'();}\n' for n in names)+'return 125;\n}\n')
   r=pp.compile_source(stage,source,'build',a,exe,capture=True)
   if r.returncode:
    print(r.stderr,end='',file=sys.stderr)
    for n in names:print('FAIL '+m+'::'+n+' (compile)')
    continue
   for n in names:
    name=m+'::'+n
    failure=pp.run_case(stage,exe,(name,[n],0,a.timeout_ms,b'',b'',b''))
    if failure:print('FAIL '+name+' ('+failure+')')
    else:print('PASS '+name);passed+=1
  print(f'{passed}/{count} named native tests passed')
  if revision(snapshot(root))!=revision(files):reject('project changed during named test run')
  return int(passed!=count)
if __name__=='__main__':
 try:sys.exit(main())
 except (Rejected,portal_workspace.ProjectError,portal_core.Error,portal_compiler.Error,OSError,ValueError,KeyError) as e:
  print('portal named test: '+str(e),file=sys.stderr);sys.exit(1)
