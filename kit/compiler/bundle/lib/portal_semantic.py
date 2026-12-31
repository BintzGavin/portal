#!/usr/bin/env python3
"""Portal p14 local source semantic workflow. Reviewed single-file apply; no production binary writes."""
import portal_layout as layout_names
import argparse, hashlib, json, pathlib, shutil, subprocess, sys, tempfile, difflib, os
import portal_workspace, portal_project as pp, portal_compiler, portal_core, portal_named_test as named_tests
from glob import escape
from portal_frontend import CallableParser
import portal_test_impact as impact

class Reject(Exception): pass
def digest(b):return hashlib.sha256(b).hexdigest()
def fail(s):raise Reject(s)
class Parsed(CallableParser):
 def __init__(self,source,path):
  super().__init__(source,path); self.depth=0;self.blocks=[];self.offsets=[0]
  for x in source.split('\n')[:-1]:self.offsets.append(self.offsets[-1]+len(x)+1)
 def offset(self,t):return self.offsets[t.line-1]+t.column-1
 def block(self):
  start=self.offset(self.tok());self.depth+=1
  try:r=super().block()
  finally:self.depth-=1
  if self.depth==0:self.blocks.append((start,self.offset(self.t[self.i-1])+1))
  return r
def snapshot(root):
 out={}
 for base,dirs,files in os.walk(root):
  d=pathlib.Path(base)
  dirs[:]=sorted(x for x in dirs if x not in ('.git',*layout_names.CACHES,'__pycache__'))
  for x in dirs+files:
   p=d/x
   if p.is_symlink():fail('symlink unsupported: '+str(p.relative_to(root)))
   if p.is_dir():continue
   if not p.is_file():fail('nonregular file unsupported')
   out[p.relative_to(root).as_posix()]=p.read_bytes()
 if len(out)>10000 or sum(map(len,out.values()))>64*1024*1024:fail('snapshot size limit')
 return out
def revision(files):
 return digest(json.dumps([(k,digest(v)) for k,v in sorted(files.items())],separators=(',',':')).encode())
def graph(root,files,named=None):
 if any(name in files for name in layout_names.LOCKS) or any(k.startswith('.vendor/') for k in files):fail('pilot supports local modules only, no pinned packages')
 name,entry,tests,native=portal_workspace.read_manifest(root,with_native=True)
 if native:fail('native config unsupported in semantic pilot')
 mods={}; symbols={}
 def visit(rel,stack=()):
  if rel in stack:fail('cyclic imports')
  if rel in mods:return
  src=files[rel].decode('utf-8');p=Parsed(src,root/rel)
  uses,_,fs=p.program()
  if len(fs)!=len(p.blocks):fail('parser body-span disagreement')
  deps=[]
  for spec,alias in uses:
   if spec.startswith('pkg:'):fail('package import unsupported')
   target=(root/rel).parent/spec;target=target.resolve()
   if not target.is_relative_to(root):fail('import outside project')
   dep=target.relative_to(root).as_posix();deps.append(dep)
   if dep not in files:fail('missing module '+dep)
   visit(dep,stack+(rel,))
  mods[rel]=deps
  for f,(lo,hi) in zip(fs,p.blocks):
   n,_,_,_=f
   sid=rel+'::'+n
   if sid in symbols:fail('duplicate symbol '+sid)
   start=p.offsets[f.line-1]+f.column-1
   symbols[sid]={'module':rel,'signature':src[start:lo].strip(),'body':src[lo:hi],'body_span':[lo,hi]}
 for q in [entry,*tests]:visit(q.relative_to(root).as_posix())
 named_modules=named_tests.discover(root,named) if named is not None else {}
 for module in named_modules:visit(module)
 return {'version':1,'revision':revision(files),'entry':entry.relative_to(root).as_posix(),'tests':[t.relative_to(root).as_posix() for t in tests],'module_imports':mods,'symbols':symbols,'named_tests':named_modules}
def run(stage,args):
 r=subprocess.run([sys.executable,'-B',str(pp.ROOT/'portal_project.py'),'--project',str(stage),*args],cwd=stage,text=True,capture_output=True)
 return {'args':args,'exit':r.returncode,'stdout':r.stdout,'stderr':r.stderr}
def main():
 a=argparse.ArgumentParser(description=__doc__);a.add_argument('--project',required=True,type=pathlib.Path);sub=a.add_subparsers(dest='cmd',required=True);q=sub.add_parser('inspect');q.add_argument('--named',help='include explicit named native test manifest')
 p=sub.add_parser('verify');p.add_argument('--revision',required=True);p.add_argument('--symbol',required=True);p.add_argument('--body',required=True,type=pathlib.Path);p.add_argument('--cases');p.add_argument('--named',help='include explicit named native test manifest');p.add_argument('--all-tests',action='store_true');p.add_argument('--affected-definitions',action='store_true',help='opt-in static pure named-test pruning; unknown dependencies retain module coverage');p.add_argument('--apply',action='store_true');p.add_argument('--expect-candidate')
 o=a.parse_args();root=portal_workspace.locate(o.project);files=snapshot(root)
 if o.cmd=='verify' and bool(o.apply)!=bool(o.expect_candidate):fail('--apply requires reviewed --expect-candidate, and vice versa')
 if o.cmd=='verify' and o.apply and o.affected_definitions and not o.all_tests:fail('definition-level preview cannot apply without --all-tests; use full verification for adoption')
 with tempfile.TemporaryDirectory(prefix='portal-semantic-') as tmp:
  stage=pathlib.Path(tmp)
  for k,b in files.items():
   path=stage/k;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b)
  g=graph(stage,files,o.named)
  if o.cmd=='inspect':
   # compiler validation is part of graph publication, not guessed token graph
   checked=run(stage,['check'])
   if checked['exit']:fail(checked['stderr']+checked['stdout'])
   print(json.dumps(g,indent=2));return 0
  if o.revision!=g['revision']:fail('stale project revision')
  if o.symbol not in g['symbols']:fail('unknown symbol '+o.symbol)
  s=g['symbols'][o.symbol];rel=s['module'];src=files[rel].decode();lo,hi=s['body_span']
  body=o.body.read_text(encoding='utf-8')
  # Parse replacement as exactly one block, not declarations or signatures.
  p=Parsed(body,stage/rel);p.block()
  if p.tok().kind!='eof':fail('replacement must be exactly one function block')
  candidate=src[:lo]+body+src[hi:]
  (stage/rel).write_text(candidate,encoding='utf-8')
  revised=dict(files);revised[rel]=candidate.encode()
  new=graph(stage,revised,o.named)
  if set(new['symbols'])!=set(g['symbols']) or new['module_imports']!=g['module_imports'] or new['named_tests']!=g['named_tests']:fail('replacement changed declaration graph')
  for key,old in g['symbols'].items():
   if new['symbols'][key]['signature']!=old['signature'] or (key!=o.symbol and new['symbols'][key]['body']!=old['body']):fail('replacement changed unrelated symbol')
  affected={rel}
  while True:
   expanded=affected|{m for m,deps in g['module_imports'].items() if any(d in affected for d in deps)}
   if expanded==affected:break
   affected=expanded
  chosen=[x for x in g['tests'] if o.all_tests or x in affected]
  selected_named=[m for m in g['named_tests'] if o.all_tests or m in affected]
  selected_named_defs={m:list(g['named_tests'][m]) for m in selected_named}
  selection_reason='module-level selection (default)'
  if o.affected_definitions:
   selected_named_defs,selection_reason=impact.select(stage,files,revised,g,new,selected_named,o.symbol,legacy=bool(chosen or o.cases),all_tests=o.all_tests)
  manifest=json.loads(files[layout_names.project(stage)]);manifest['tests']=chosen
  (stage/layout_names.project(stage)).write_text(json.dumps(manifest))
  build=run(stage,['build'])
  checks=[build]
  if not build['exit'] and (chosen or o.cases):
   checks.append(run(stage,['test']+(['--cases',o.cases] if o.cases else [])))
  if not build['exit'] and selected_named:
   args=['test','--named',o.named]
   for m in selected_named:
    if selected_named_defs[m]==g['named_tests'][m]:args+=['--filter',escape(m)+'::*']
    else:
     for n in selected_named_defs[m]:args+=['--filter',escape(m+'::'+n)]
   checks.append(run(stage,args))
  # Keep successful candidate unadopted; callers receive standard reviewable diff.
  passed=not any(c['exit'] for c in checks)
  unchanged=revision(snapshot(root))==g['revision']
  report={'status':'verified' if passed and unchanged else 'rejected','revision':g['revision'],'candidate_revision':new['revision'],'symbol':o.symbol,'affected_modules':sorted(affected),'selected_tests':chosen,'skipped_tests':[x for x in g['tests'] if x not in chosen],'entry_cases':o.cases,'named_manifest':o.named,'selected_named_tests':[m+'::'+n for m in selected_named for n in selected_named_defs[m]],'skipped_named_tests':[m+'::'+n for m in g['named_tests'] for n in g['named_tests'][m] if n not in selected_named_defs.get(m,[]) ],'commands':checks,'source_revision_unchanged':unchanged,'adopted':False,'diff':''.join(difflib.unified_diff(src.splitlines(True),candidate.splitlines(True),fromfile='a/'+rel,tofile='b/'+rel))}
  if o.affected_definitions:report['named_selection_reason']=selection_reason
  if o.apply and passed and unchanged:
   if o.expect_candidate!=new['revision']:fail('reviewed candidate revision mismatch')
   if not (chosen or o.cases or selected_named):fail('apply requires at least one selected behavioral test')
   target=root/rel
   mode=target.stat().st_mode & 0o777
   # In a trusted single-writer project, replace only the reviewed file.
   # No production build occurs in this operation.
   fd,temp=tempfile.mkstemp(prefix='.portal-edit-',dir=target.parent)
   try:
    with os.fdopen(fd,'wb') as f:
     f.write(candidate.encode());f.flush();os.fsync(f.fileno())
    os.chmod(temp,mode)
    current=snapshot(root);current.pop(pathlib.Path(temp).relative_to(root).as_posix(),None)
    if revision(current)!=g['revision']:fail('project changed before apply')
    os.replace(temp,target);report['adopted']=True
    report['status']='applied';report['source_revision_unchanged']=False
    report['applied_revision']=revision(snapshot(root))
   finally:
    if os.path.exists(temp):os.unlink(temp)
  print(json.dumps(report,indent=2));return int(not(passed and unchanged))
if __name__=='__main__':
 try:sys.exit(main())
 except (Reject,named_tests.Rejected,portal_workspace.ProjectError,portal_compiler.Error,portal_core.Error,ValueError,OSError,KeyError) as e:print(json.dumps({'status':'rejected','error':str(e),'adopted':False}));sys.exit(1)
