#!/usr/bin/env python3
"""Offline exact package DAG closure builder. No compiler, runtime or package-manager modifications."""
import portal_layout as layout_names
from pathlib import Path,PurePosixPath
import argparse,hashlib,json,os,posixpath,re,shutil,sys,tempfile
sys.dont_write_bytecode=True
def fail(message):raise ValueError(message)
def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':')).encode()
def framed_hash(meta,contents):
 h=hashlib.sha256()
 for x in [layout_names.domain(meta,graph=True),canonical(meta),*[x for n in sorted(contents) for x in (n.encode(),contents[n])]]:
  h.update(len(x).to_bytes(8,'big'));h.update(x)
 return h.hexdigest()
def unique(pairs):
 o={}
 for k,v in pairs:
  if k in o:fail('duplicate manifest key '+k)
  o[k]=v
 return o
class Graph:
 def __init__(self,sdk,registry):
  self.root=registry.resolve();sys.path.insert(0,str(sdk.resolve()/'lib'))
  import packages
  self.engine=packages;self.nodes={};self.visiting=set();self.versions={}
 def path(self,relative):
  if not isinstance(relative,str) or not re.fullmatch(r'[a-z0-9][a-z0-9_.-]{0,80}',relative) or relative in ('.','..'):fail('registry entry must be a single canonical local name')
  p=self.root/relative
  if p.is_symlink() or not p.is_dir():fail('registry package missing or symlink: '+relative)
  return p
 def read(self,relative):
  p=self.path(relative);manifest=p/layout_names.package(p)
  if manifest.is_symlink() or not manifest.is_file():fail('missing regular manifest')
  meta=json.loads(manifest.read_text(),object_pairs_hook=unique)
  if not isinstance(meta,dict) or set(meta)-{'name','version','entry','files','dependencies'}:fail('invalid package manifest')
  deps=meta.get('dependencies',{})
  core=self.engine.shape({k:v for k,v in meta.items() if k!='dependencies'})
  if not isinstance(deps,dict):fail('invalid deps')
  for f in core['files']:
   if f.split('/')[0]=='vendor':fail('vendor prefix reserved')
  for alias,spec in deps.items():
   self.engine.name(alias,'dependency alias')
   if not isinstance(spec,dict) or set(spec)!={'registry','name','version','sha256'} or not isinstance(spec['sha256'],str) or not re.fullmatch('[a-f0-9]{64}',spec['sha256']):fail('dependency must pin registry entry, name, version and SHA256')
   self.engine.name(spec['name'],'dependency package name');self.engine.version(spec['version']);self.path(spec['registry'])
  contents={f:self.engine.safe_file(p,f).read_bytes() for f in core['files']}
  normalized={**core,'dependencies':deps};identity=framed_hash(normalized,contents)
  return normalized,contents,identity
 def resolve(self,relative,expected=None):
  if relative in self.visiting:fail('cyclic dependency: '+relative)
  meta,files,identity=self.read(relative)
  if expected and (meta['name'],meta['version'])!=(expected['name'],expected['version']):fail('dependency name/version mismatch: '+relative)
  if expected and identity!=expected['sha256']:fail('dependency pin mismatch: '+relative)
  nv=(meta['name'],meta['version']);prior=self.versions.setdefault(nv,identity)
  if prior!=identity:fail('conflicting content for same package name/version: '+str(nv))
  if identity in self.nodes:return identity
  self.visiting.add(relative)
  deps={alias:self.resolve(v['registry'],v) for alias,v in meta['dependencies'].items()}
  self.visiting.remove(relative);self.nodes[identity]=(meta,files,deps);return identity
 def pack(self,root,destination):
  root_id=self.resolve(root);root_meta=self.nodes[root_id][0]
  if destination.exists() or destination.is_symlink():fail('destination exists')
  if not destination.parent.is_dir():fail('destination parent missing')
  paths={key:'' if key==root_id else 'vendor/'+n[0]['name']+'-'+n[0]['version']+'-'+key for key,n in self.nodes.items()}
  files={};edges=[];transforms=[]
  for identity,(meta,contents,deps) in self.nodes.items():
   used=set()
   for path,body in contents.items():
    dest=posixpath.join(paths[identity],path)
    declared=self.engine.parse_imports(body,path);source=body.decode('utf-8')
    for imp in declared:
     if not isinstance(imp,tuple):fail('all package imports require explicit alias')
     imported,localname=imp
     if not imported.startswith('dep:'):
      target=posixpath.normpath(posixpath.join(posixpath.dirname(path),imported))
      if target not in contents:fail('own import outside declared package: '+imported)
      continue
     alias=imported.removeprefix('dep:')
     if alias not in deps:fail('undeclared dependency: '+alias)
     target_id=deps[alias];target=posixpath.join(paths[target_id],self.nodes[target_id][0]['entry'])
     rel=posixpath.relpath(target,posixpath.dirname(dest));old=f'use "{imported}" as {localname};';new=f'use "{rel}" as {localname};'
     if source.count(old)!=1:fail('dep imports must be one canonical declaration: '+old)
     # Require own line, not text replacement of comments/literals.
     pat=r'^'+re.escape(old)+r'$';source,count=re.subn(pat,lambda m:new,source,flags=re.M)
     if count!=1:fail('dependency declaration must occupy its own line')
     used.add(alias);edges.append({'from':identity,'alias':alias,'to':target_id});transforms.append({'file':dest,'from':old,'to':new})
    if dest in files:fail('generated file collision')
    files[dest]=source.encode()
   if used!=set(deps):fail('unused direct dependencies: '+str(set(deps)-used))
  package={k:root_meta[k] for k in ('name','version','entry')};package['files']=sorted(files)
  with tempfile.TemporaryDirectory(dir=destination.parent,prefix='.graphpack-') as tmp:
   stage=Path(tmp)/'package';stage.mkdir()
   for k,v in files.items():
    p=stage/k;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(v)
   (stage/layout_names.package(stage)).write_bytes(canonical(package)+b'\n')
   rec,_=self.engine.load_package(stage) # existing compiler/package validation, all files reachable
   if destination.exists():fail('destination appeared')
   os.rename(stage,destination)
  return {'root_identity':root_id,'nodes':[{'name':n[0]['name'],'version':n[0]['version'],'identity':key,'source_files_sha256':{f:hashlib.sha256(b).hexdigest() for f,b in n[1].items()},'bundled_prefix':paths[key]} for key,n in sorted(self.nodes.items())],'edges':edges,'transforms':transforms,'closure_package':rec}
def main():
 p=argparse.ArgumentParser();p.add_argument('--sdk',type=Path,required=True);p.add_argument('--registry',type=Path,required=True);sub=p.add_subparsers(dest='action',required=True)
 q=sub.add_parser('identity');q.add_argument('name');q=sub.add_parser('pack');q.add_argument('name');q.add_argument('destination',type=Path)
 a=p.parse_args();g=Graph(a.sdk,a.registry)
 try:
  if a.action=='identity':print(g.read(a.name)[2])
  else:print(json.dumps(g.pack(a.name,a.destination),indent=2))
 except (ValueError,OSError,g.engine.PackageError) as e:print('graphpack:',e,file=sys.stderr);return 1
 return 0
if __name__=='__main__':sys.exit(main())
