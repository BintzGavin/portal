#!/usr/bin/env python3
"""Opt-in preparation of trusted local Portal C ABI objects (Linux GNU only).
No discovery of arbitrary code, dependency fetching, shell expansion, or native execution.
The compiler remains the authority for semantic/typed ABI validation.
"""
from __future__ import annotations
import portal_layout as layout_names
import argparse, ctypes, errno, hashlib, json, os, pathlib, re, shlex, shutil, stat, subprocess, sys, tempfile
P=pathlib.Path
IDENT=re.compile(r'[A-Za-z_][A-Za-z0-9_]*\Z')
PACKAGE=re.compile(r'[A-Za-z0-9][A-Za-z0-9_.+-]*\Z')
SCOPE=re.compile(r'(?:project|pkg:[A-Za-z_][A-Za-z0-9_-]*)\Z')
HEX=re.compile(r'[0-9a-f]{64}\Z')
DEFINE=re.compile(r'[A-Za-z_][A-Za-z0-9_]*(?:=[A-Za-z0-9_.+-]+)?\Z')
SAFE_COMPONENT=re.compile(r'[A-Za-z0-9_.+-]+\Z')
SYSTEM=(P('/usr'),P('/lib'),P('/lib64'))
MAX_SIZE=64*1024*1024
MIN_FREE=3*1024**3
GCC=P('/usr/bin/gcc')
PKG=P('/usr/bin/pkg-config')

def fail(msg):raise ValueError(msg)
def sha(data):return hashlib.sha256(data).hexdigest()
def unique_json(pairs):
 result={}
 for k,v in pairs:
  if k in result:fail('duplicate JSON field '+k)
  result[k]=v
 return result

def read(p,limit=MAX_SIZE):
 with p.open('rb') as f:
  s=os.fstat(f.fileno());
  if not stat.S_ISREG(s.st_mode) or s.st_size>limit:fail('not a bounded regular file: '+str(p))
  data=f.read(limit+1);t=os.fstat(f.fileno())
  if len(data)>limit or (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)!=(t.st_dev,t.st_ino,t.st_size,t.st_mtime_ns,t.st_ctime_ns):fail('file changed during read: '+str(p))
  return data

def json_file(p):return json.loads(read(p,1024*1024),object_pairs_hook=unique_json)
def json_bytes(x):return (json.dumps(x,sort_keys=True,indent=2)+'\n').encode()
def keys(x,required,optional=()):
 if not isinstance(x,dict) or not set(required)<=x.keys() or set(x)-set(required)-set(optional):fail('invalid fields: expected '+str(sorted(required))+' optional '+str(sorted(optional)))
def as_list(a,label,limit=32):
 if not isinstance(a,list) or len(a)>limit:fail('invalid '+label)
 return a

def safe_rel(s,suffix=None):
 if not isinstance(s,str) or not s or any(not SAFE_COMPONENT.fullmatch(c) or c in ('.','..') for c in s.split('/')):fail('unsafe project-relative path: '+str(s))
 q=P(s)
 if q.is_absolute() or q.as_posix()!=s or (suffix and q.suffix!=suffix):fail('invalid path '+s)
 return q

def project_path(root,s,suffix=None,exist=True):
 q=safe_rel(s,suffix);p=root
 for c in q.parts:
  p=p/c
  if p.is_symlink():fail('project symlink not allowed: '+str(p))
 if exist and not p.is_file():fail('missing project file: '+s)
 if not p.resolve().is_relative_to(root):fail('project path escaped: '+s)
 return p

def root_path(s):
 p=P(s).absolute()
 if any(not SAFE_COMPONENT.fullmatch(c) for c in p.parts[1:]):fail('project path cannot contain spaces or shell syntax')
 if p!=p.resolve() or not p.is_dir():fail('project root must be existing canonical directory')
 return p

def system_path(p,kind='file'):
 p=P(p)
 if not p.is_absolute() or p!=p.absolute() or any(c in ('.','..') for c in p.parts) or not any(p.is_relative_to(q) for q in SYSTEM):fail('unsafe installed path: '+str(p))
 r=p.resolve()
 if not any(r.is_relative_to(q) for q in SYSTEM) or not (r.is_file() if kind=='file' else r.is_dir()):fail('missing/unsafe installed '+kind+': '+str(p))
 return r

def snap(root,p):
 if p.is_relative_to(root):return {'scope':'project','path':p.relative_to(root).as_posix(),'sha256':sha(read(project_path(root,p.relative_to(root).as_posix())))}
 resolved=system_path(p);return {'scope':'system','path':p.as_posix(),'resolved':resolved.as_posix(),'sha256':sha(read(resolved))}

def assert_snaps(root,records):
 for r in records:
  keys(r,{'scope','path','sha256'},{'resolved'})
  if r['scope']=='project':p=project_path(root,r['path'])
  elif r['scope']=='system':
   p=system_path(r['path'])
   if r.get('resolved')!=p.as_posix():fail('dependency resolution drift: '+r['path'])
  else:fail('invalid receipt origin')
  if not isinstance(r['sha256'],str) or not HEX.fullmatch(r['sha256']) or sha(read(p))!=r['sha256']:fail('dependency drift: '+r['path'])

def run(argv,cwd,env):
 p=subprocess.run([str(a) for a in argv],cwd=cwd,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=60)
 if p.returncode:fail(f'local tool failed ({p.returncode}): {argv[0]}: {p.stderr.decode(errors="replace")[:4000]}')
 return p.stdout.decode('utf-8')

def parse_flags(s):
 try:return shlex.split(s,posix=True)
 except ValueError as e:fail('ambiguous pkg-config flags: '+str(e))

def cfg_cflags(tokens):
 out=[];i=0
 while i<len(tokens):
  t=tokens[i];i+=1
  if t in ('-I','-isystem'):
   if i==len(tokens):fail('missing pkg-config include directory')
   out.append(t+str(system_path(tokens[i],'dir')));i+=1
  elif t.startswith('-isystem') and len(t)>8:out.append('-isystem'+str(system_path(t[8:],'dir')))
  elif t.startswith('-I') and len(t)>2:out.append('-I'+str(system_path(t[2:],'dir')))
  elif t.startswith('-D') and DEFINE.fullmatch(t[2:]):out.append(t)
  elif t=='-pthread':out.append(t)
  else:fail('unsupported pkg-config compile option: '+t)
 return out

def static_archives(tokens,search,gcc,root,env):
 libs=[];dirs=list(search)
 for t in tokens:
  if t.startswith('-L') and len(t)>2:dirs.append(system_path(t[2:],'dir'))
  elif t.startswith('-l') and PACKAGE.fullmatch(t[2:]):libs.append(t[2:])
  else:fail('unsupported pkg-config link option: '+t)
 # Resolve exact archives. No arbitrary linker scripts or options from .pc files.
 # GNU glibc's installed libm.a can be a static GROUP script; parse a narrow
 # absolute-file-only GROUP declaration and pin the script plus its archives.
 ordered=[];obs=[]
 def resolve(p):
  p=system_path(p);data=read(p);obs.append(p)
  if data.startswith(b'!<arch>\n'):ordered.append(p);return
  try:s=data.decode('ascii')
  except UnicodeError:fail('unsupported non-archive dependency '+str(p))
  s=re.sub(r'/\*[^*]*\*+(?:[^/*][^*]*\*+)*/','',s,flags=re.S).strip()
  m=re.fullmatch(r'(?:OUTPUT_FORMAT\([A-Za-z0-9_.+-]+\)\s*)?GROUP\s*\(\s*([^()]+)\s*\)',s,re.S)
  if not m:fail('unsupported static linker script '+str(p))
  members=m[1].split()
  if not members or len(members)>16:fail('unsupported static GROUP')
  for member in members:
   if not member.startswith('/') or not member.endswith('.a'):fail('non-archive static GROUP member')
   q=system_path(member);b=read(q)
   if not b.startswith(b'!<arch>\n'):fail('nested or non-archive static GROUP member')
   obs.append(q);ordered.append(q)
 for name in libs:
  filename='lib'+name+'.a';candidates=[]
  for d in dirs:
   p=d/filename
   if p.is_file():
    q=system_path(p)
    if q not in candidates:candidates.append(q)
  # Explicit pkg-config locations win only if uniquely resolve. Otherwise ask GCC's documented host search.
  if len(candidates)>1:fail('ambiguous static archive '+filename)
  if candidates:p=candidates[0]
  else:
   actual=run([gcc,'-print-file-name='+filename],root,env).strip()
   if not P(actual).is_absolute():fail('static archive missing: '+filename)
   p=system_path(P(actual).resolve())
  resolve(p)
 return ordered,obs

def discover_shared(tokens,search,gcc,root,env):
 import portal_shared as sh
 sh.clean_env()
 libs=[];dirs=list(search)
 for t in tokens:
  if t.startswith('-L') and len(t)>2:dirs.append(system_path(t[2:],'dir'))
  elif t.startswith('-l') and PACKAGE.fullmatch(t[2:]) and not t[2:].startswith('-'):libs.append(t[2:])
  else:fail('unsupported shared pkg-config link option: '+t)
 if not libs:fail('shared binding requires a direct library')
 resolutions=sh.host_resolution(); direct=[];rows={};obs=[]
 def add(p):
  p=system_path(p);blob=sh.data_at(str(p));name,needed=sh.metadata(blob)
  if resolutions.get(name)!={str(p)}:fail('shared loader resolution differs or ambiguous: '+name)
  if name in rows:
   if rows[name]['path']!=str(p):fail('conflicting installed SONAME: '+name)
   return name
  if len(rows)>=64:fail('shared dependency graph exceeds bound')
  if sum(sizes.values())+len(blob)>64*1024*1024:fail('shared aggregate exceeds bound')
  sizes[name]=len(blob);rows[name]={'path':str(p),'sha256':sha(blob),'soname':name,'needed':needed,'link':False};obs.append(p)
  return name
 sizes={}
 for lib in dict.fromkeys(libs):
  filename='lib'+lib+'.so';candidates=[]
  for d in dirs:
   p=d/filename
   if p.is_file():
    p=system_path(p)
    if p not in [x[1] for x in candidates]:candidates.append((d/filename,p))
  if len(candidates)>1:fail('ambiguous shared library '+filename)
  if candidates:lexical,p=candidates[0]
  else:
   actual=run([gcc,'-print-file-name='+filename],root,env).strip()
   if not P(actual).is_absolute():fail('shared library missing: '+filename)
   lexical=P(os.path.abspath(actual));p=system_path(lexical)
  obs.append(lexical);name=add(p)
  if name not in direct:direct.append(name)
 pending=list(direct)
 while pending:
  name=pending.pop()
  for dep in rows[name]['needed']:
   if dep in rows:continue
   paths=resolutions.get(dep,set())
   if len(paths)!=1:fail('shared loader resolution missing/ambiguous: '+dep)
   resolved=add(P(next(iter(paths))))
   if resolved!=dep:fail('shared dependency SONAME mismatch '+dep)
   pending.append(dep)
 for name in direct:rows[name]['link']=True
 desc=[rows[n] for n in direct+sorted(set(rows)-set(direct))]
 sh.SharedSet(max_items=64,prepared=True).add_binding(desc)
 obs.extend(P(q) for q in ('/usr/bin/readelf','/usr/sbin/ldconfig'))
 return desc,list(dict.fromkeys(obs))

def observed_headers(gcc,root,env,source,flags,header):
 # GCC reports the full preprocessor header graph. No dependency code executed.
 args=[gcc,'-std=c11',*flags,'-M','-MT','portal_prepare_dep',str(source)]
 out=run(args,root,env).replace('\\\n',' ')
 if not out.startswith('portal_prepare_dep:'):fail('unexpected GCC dependency output')
 try:parts=shlex.split(out.split(':',1)[1])
 except ValueError:fail('unparseable dependency paths')
 records=[];seen=set()
 for item in parts:
  p=P(item);p=(root/p if not p.is_absolute() else p)
  if p.is_relative_to(root):
   p=project_path(root,p.relative_to(root).as_posix())
   if p not in (source,header):fail('project-relative nested header not supported by staged Portal ABI: '+str(p))
  else:system_path(p)
  if p not in seen:records.append(snap(root,p));seen.add(p)
 if header not in seen:fail('bridge source must include the declared header')
 return records

def transitive_pc(pkg,names,root,env):
 # Include every observed Requires/Requires.private .pc file, not only the
 # direct package; this guards metadata drift independently of object pins.
 result=[];queue=list(names);seen=set()
 while queue:
  name=queue.pop(0)
  if name in seen:continue
  if len(seen)>=64:fail('pkg-config dependency graph exceeds bounded scope')
  seen.add(name)
  pcdir=system_path(run([pkg,'--variable=pcfiledir',name],root,env).strip(),'dir');result.append(system_path(pcdir/(name+'.pc')))
  req=run([pkg,'--print-requires','--print-requires-private',name],root,env)
  for line in req.splitlines():
   parts=line.split()
   if not parts:continue
   if not PACKAGE.fullmatch(parts[0]) or parts[0].startswith('-') or len(parts) not in (1,3) or (len(parts)==3 and (parts[1] not in ('=','<','>','<=','>=','!=') or not PACKAGE.fullmatch(parts[2]))):fail('unsupported pkg-config dependency declaration')
   queue.append(parts[0])
 return result

def publish_absent(tmp,out):
 # Linux renameat2(RENAME_NOREPLACE): fail closed on unsupported hosts; no race-
 # prone replacement of a concurrent empty destination directory.
 libc=ctypes.CDLL(None,use_errno=True)
 if not hasattr(libc,'renameat2'):fail('atomic no-replace rename unavailable')
 f=libc.renameat2;f.argtypes=[ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint];f.restype=ctypes.c_int
 if f(-100,os.fsencode(tmp),-100,os.fsencode(out),1)!=0:
  e=ctypes.get_errno();raise OSError(e,os.strerror(e),str(out))

def elf_relocatable(data):
 return len(data)>=20 and data.startswith(b'\x7fELF') and data[5] in (1,2) and int.from_bytes(data[16:18],'little' if data[5]==1 else 'big')==1

def typed_manifest(b):
 # Shape only. The Portal compiler validates actual declarations and C signatures.
 symbols=b['symbols'];resources=b.get('resources',{})
 if not isinstance(symbols,dict) or not 1<=len(symbols)<=256 or not isinstance(resources,dict) or len(resources)>16:fail('invalid symbol/resource table')
 allowed={'i64','f64','bool','str'}|set(resources)
 for t,r in resources.items():
  if not re.fullmatch(r'Native[A-Z][A-Za-z0-9_]*',t):fail('invalid opaque resource name: '+t)
  keys(r,{'tag','drop'})
  if any(not isinstance(v,str) or not IDENT.fullmatch(v) for v in r.values()):fail('invalid resource fields')
 for n,s in symbols.items():
  if not IDENT.fullmatch(n):fail('invalid symbol name '+n)
  keys(s,{'parameters','result'});a=as_list(s['parameters'],'parameters',16)
  if any(not isinstance(t,str) or t not in allowed for t in a) or s['result'] not in {'result<'+t+'>' for t in allowed}:fail('unsupported declared type: '+n)
 return bool(resources)

def package_pin(root,scope,expected):
 if scope=='project':
  if expected is not None:fail('project scope package_sha256 must be null')
  return None
 p=project_path(root,layout_names.lock(root),'.json');lock=json_file(p);rec=lock.get('packages',{}).get(scope[4:]);got=rec.get('sha256') if isinstance(rec,dict) else None
 if not isinstance(expected,str) or not HEX.fullmatch(expected) or got!=expected:fail('package lock identity drift: '+scope)
 return snap(root,p)

def prepare(a):
 root=root_path(a.project);spec_path=project_path(root,a.spec,'.json');spec=json_file(spec_path);keys(spec,{'format','bindings'},{'linkage'})
 linkage=spec.get('linkage','static')
 if linkage not in ('static','shared'):fail('invalid native linkage')
 shared_mode=linkage=='shared'
 if type(spec['format']) is not int or spec['format']!=1:fail('invalid prepare spec format')
 bindings=as_list(spec['bindings'],'bindings',16)
 if not bindings:fail('at least one binding required')
 out=project_path(root,a.out,exist=False)
 if out.exists() or not out.parent.is_dir():fail('destination must be absent with existing parent')
 if shutil.disk_usage(out.parent).free<MIN_FREE:fail('less than 3 GiB free')
 gcc=system_path(GCC);pkg=system_path(PKG)
 # Fresh fixed environment; never inherit compiler/plugin overrides or custom pkg-config paths.
 env={'PATH':'/usr/bin:/bin','LC_ALL':'C','LANG':'C','SOURCE_DATE_EPOCH':'0'}
 target=run([gcc,'-dumpmachine'],root,env).strip()
 if not re.fullmatch(r'[A-Za-z0-9_.+-]+-linux-gnu',target):fail('only tested Linux GNU target supported')
 pcdirs=[P('/usr/lib')/target/'pkgconfig',P('/usr/lib/pkgconfig'),P('/usr/share/pkgconfig')]
 env['PKG_CONFIG_LIBDIR']=':'.join(str(d) for d in pcdirs if d.is_dir())
 receipt={'format':1,'project_spec':a.spec,'destination':a.out,'toolchain':{'target':target,'gcc_version':run([gcc,'--version'],root,env).splitlines()[0],'pkg_config_version':run([pkg,'--version'],root,env).strip()},'inputs':[snap(root,spec_path),snap(root,gcc),snap(root,pkg)],'bindings':[]}
 for n in ('cc1','collect2','as','ld'):
  name=run([gcc,'-print-prog-name='+n],root,env).strip(); q=P(name)
  if not q.is_absolute():q=P('/usr/bin')/name
  receipt['inputs'].append(snap(root,q))
 entries=[];format2=False;scopes=set();all_symbols=set();all_resources=set()
 with tempfile.TemporaryDirectory(prefix='.portal-native-prep-',dir=out.parent) as td:
  tmp=P(td);art=tmp/'artifacts';art.mkdir()
  for i,b in enumerate(bindings):
   keys(b,{'scope','package_sha256','source','header','pkg_config','objects','defines','symbols'}, {'resources','static_libraries'})
   scope=b['scope']
   if not isinstance(scope,str) or not SCOPE.fullmatch(scope) or scope in scopes:fail('invalid or duplicate scope')
   scopes.add(scope);format2=typed_manifest(b) or format2
   if set(b['symbols'])&all_symbols or set(b.get('resources',{}))&all_resources:fail('duplicate global declaration')
   all_symbols.update(b['symbols']);all_resources.update(b.get('resources',{}))
   pin=package_pin(root,scope,b['package_sha256']);source=project_path(root,b['source'],'.c');header=project_path(root,b['header'],'.h')
   flags=[];libs=[];obs=[];pkgs=[];search=[];names=[]
   for row in as_list(b['pkg_config'],'pkg_config',16):
    keys(row,{'name','version'});name=row['name'];version=row['version']
    if not isinstance(name,str) or not PACKAGE.fullmatch(name) or name.startswith('-') or name in names or not isinstance(version,str) or not PACKAGE.fullmatch(version):fail('invalid/duplicate pkg-config package or version')
    actual=run([pkg,'--modversion',name],root,env).strip()
    if actual!=version:fail('pkg-config version drift: '+name)
    pcdir=system_path(run([pkg,'--variable=pcfiledir',name],root,env).strip(),'dir');pc=system_path(pcdir/(name+'.pc'));obs.append(pc)
    libdir=system_path(run([pkg,'--variable=libdir',name],root,env).strip(),'dir');search.append(libdir);names.append(name);pkgs.append({'name':name,'version':actual})
   link_tokens=[];shared_desc=[]
   if shared_mode and (not names or b.get('static_libraries')):fail('shared preparation requires pkg-config only')
   if names:
    obs.extend(transitive_pc(pkg,names,root,env))
    flags=cfg_cflags(parse_flags(run([pkg,'--cflags',*([] if shared_mode else ['--static']),*names],root,env)))
    link_tokens=parse_flags(run([pkg,'--libs',*([] if shared_mode else ['--static']),*names],root,env))
   for lib in as_list(b.get('static_libraries',[]),'static_libraries',16):
    if not isinstance(lib,str) or not PACKAGE.fullmatch(lib) or lib.startswith('-') or '-l'+lib in link_tokens:fail('invalid/duplicate explicit static library: '+str(lib))
    link_tokens.append('-l'+lib)
   pthread='-pthread' in flags or '-pthread' in link_tokens
   link_flags=[]
   if pthread:
    libc=run(['/usr/bin/getconf','GNU_LIBC_VERSION'],root,env).strip();m=re.fullmatch(r'glibc (\d+)\.(\d+)(?:\.\d+)?',libc)
    if not m or tuple(map(int,m.groups()))<(2,34):fail('pthread final link requires merged glibc pthread >=2.34')
    if '-pthread' not in flags:flags.append('-pthread')
    link_tokens=[t for t in link_tokens if t!='-pthread'];link_flags=['-pthread'];obs.append(system_path('/usr/bin/getconf'))
    receipt['toolchain']['pthread_final_link']=libc+'; pthread symbols supplied by libc; final SDK link unchanged'
   if shared_mode:shared_desc,found=discover_shared(link_tokens,search,gcc,root,env);obs.extend(found)
   elif link_tokens:libs,found=static_archives(link_tokens,search,gcc,root,env);obs.extend(found)
   for define in as_list(b['defines'],'defines',32):
    if not isinstance(define,str) or not DEFINE.fullmatch(define):fail('unsupported define: '+str(define))
    flags.append('-D'+define)
   if len(set(flags))!=len(flags):fail('duplicate compile options')
   objects=[]
   for value in as_list(b['objects'],'objects',32):
    q=project_path(root,value,'.o');data=read(q)
    if not elf_relocatable(data):fail('local object is not relocatable ELF: '+value)
    objects.append(q)
   if len(set(objects))!=len(objects):fail('duplicate objects')
   snap_records=observed_headers(gcc,root,env,source,flags,header)+[snap(root,q) for q in [*obs,*objects]]+([pin] if pin else [])
   assert_snaps(root,snap_records)
   stem='binding-'+str(i);compiled=tmp/(stem+'-bridge.o');linked=art/(stem+'.o');header_out=art/(stem+'.h')
   run([gcc,'-std=c11','-Wall','-Wextra','-Werror','-O2',*flags,'-c',source,'-o',compiled],root,env)
   # Explicit static archive paths, no shell or user-controlled linker argument positions.
   run([gcc,'-r',*link_flags,compiled,*objects,*libs,'-o',linked],root,env)
   data=read(linked,16*1024*1024)
   if not elf_relocatable(data):fail('compiler returned non-relocatable ELF object')
   assert_snaps(root,snap_records);header_bytes=read(header,256*1024);header_bytes.decode('utf-8');header_out.write_bytes(header_bytes)
   def artifact(p):return {'path':(out.relative_to(root)/'artifacts'/p.name).as_posix(),'sha256':sha(read(p))}
   entry={'scope':scope,'package_sha256':b['package_sha256'],'header':artifact(header_out),'object':artifact(linked),'symbols':b['symbols'],'resources':b.get('resources',{})}
   if shared_mode:entry['shared']=shared_desc
   entries.append(entry)
   receipt['bindings'].append({'scope':scope,'pkg_config':pkgs,'compile_flags':flags,'link_flags':link_flags,'static_archives':[str(p) for p in libs],'input_files':snap_records,'header':entry['header'],'object':entry['object']})
   if shared_mode:receipt['bindings'][-1]['shared']=shared_desc
  if not format2 and not shared_mode:
   for e in entries:e.pop('resources')
  native=json_bytes({'format':3 if shared_mode else (2 if format2 else 1),'bindings':entries});(tmp/'native-lock.json').write_bytes(native);receipt['native_lock']={'path':(out.relative_to(root)/'native-lock.json').as_posix(),'sha256':sha(native)}
  assert_snaps(root,receipt['inputs'])
  if shared_mode:
   from portal_shared import SharedSet
   verified_shared=SharedSet(max_items=64,prepared=True)
  for rec in receipt['bindings']:
   assert_snaps(root,rec['input_files'])
   if shared_mode:verified_shared.add_binding(rec['shared'])
  (tmp/'receipt.json').write_bytes(json_bytes(receipt))
  # Drop intermediate bridge object(s), then atomically publish a new directory. Never overwrite.
  for i in range(len(bindings)):(tmp/('binding-'+str(i)+'-bridge.o')).unlink()
  if out.exists() or out.is_symlink():fail('destination appeared during preparation')
  publish_absent(tmp,out)
 print(json.dumps({'manifest':receipt['native_lock']['path'],'receipt':(out.relative_to(root)/'receipt.json').as_posix(),'bindings':len(entries)},sort_keys=True))

def verified_receipt(root,rp):
 r=json_file(rp)
 keys(r,{'format','project_spec','destination','toolchain','inputs','bindings','native_lock'})
 if r['format']!=1 or rp.parent!=project_path(root,r['destination'],exist=False):fail('invalid receipt binding')
 assert_snaps(root,r['inputs'])
 for b in as_list(r['bindings'],'receipt bindings',16):
  assert_snaps(root,b['input_files'])
  for item in (b['header'],b['object']):assert_snaps(root,[{'scope':'project',**item}])
 assert_snaps(root,[{'scope':'project',**r['native_lock']}])
 return r

def verify(a):
 root=root_path(a.project);rp=project_path(root,a.receipt,'.json')
 r=verified_receipt(root,rp)
 meta=json_file(project_path(root,r['native_lock']['path'],'.json'))
 if meta['format']==3:
  from portal_shared import SharedSet
  shared=SharedSet(max_items=64,prepared=True)
  if len(meta['bindings'])!=len(r['bindings']):fail('shared binding count differs from receipt')
  for binding,record in zip(meta['bindings'],r['bindings']):
   if binding['shared']!=record['shared']:fail('shared descriptor differs from receipt')
   shared.add_binding(binding['shared'])
 print(json.dumps({'verified':True,'bindings':len(r['bindings'])}))

def main(argv=None):
 parser=argparse.ArgumentParser(prog='portal native',description=__doc__);sub=parser.add_subparsers(dest='command',required=True)
 p=sub.add_parser('prepare');p.add_argument('--project',required=True);p.add_argument('--spec',required=True);p.add_argument('--out',required=True);p.set_defaults(fn=prepare)
 p=sub.add_parser('verify');p.add_argument('--project',required=True);p.add_argument('--receipt',required=True);p.set_defaults(fn=verify)
 args=parser.parse_args(argv)
 try:args.fn(args);return 0
 except (ValueError,OSError,TypeError,KeyError,subprocess.SubprocessError) as e:print('portal native:',e,file=sys.stderr);return 1
if __name__=='__main__':raise SystemExit(main())
