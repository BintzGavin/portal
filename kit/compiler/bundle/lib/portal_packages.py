"""Offline local Portal packages. No registry, network or compiler changes."""
import portal_layout as layout_names
import hashlib,json,os,pathlib,posixpath,re,shutil,tempfile

LOCK='portal.lock.json'
VENDOR='.portal-vendor'
PACKAGE='portal-package.json'
NAME=re.compile(r'[a-z][a-z0-9_-]{0,63}\Z')
VERSION=re.compile(r'(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\Z')
HEX=re.compile(r'[a-f0-9]{64}\Z')
class PackageError(Exception):pass

def name(value,label):
    if not isinstance(value,str) or not NAME.fullmatch(value):raise PackageError(f'invalid {label}: expected lowercase identifier')
    return value
def version(value):
    if not isinstance(value,str) or not VERSION.fullmatch(value):raise PackageError('package version must be numeric MAJOR.MINOR.PATCH')
    return value
def relpath(value):
    if not isinstance(value,str) or not value or '\\' in value or '\x00' in value:raise PackageError('expected canonical relative .portal path')
    p=pathlib.PurePosixPath(value)
    if p.is_absolute() or '..' in p.parts or p.as_posix()!=value or p.suffix not in layout_names.SOURCES:raise PackageError(f'invalid package source path: {value}')
    return value
def safe_file(root,rel):
    p=root
    for part in pathlib.PurePosixPath(rel).parts:
        p=p/part
        if p.is_symlink():raise PackageError(f'symlink not allowed in package: {rel}')
    if not p.is_file():raise PackageError(f'package file missing: {rel}')
    return p
def unique(items):
    out={}
    for k,v in items:
        if k in out:raise PackageError(f'duplicate JSON key: {k}')
        out[k]=v
    return out
def read_json(path):
    if path.is_symlink():raise PackageError(f'symlink not allowed: {path.name}')
    if not path.is_file():raise PackageError(f'missing file: {path.name}')
    return json.loads(path.read_text(encoding='utf-8'),object_pairs_hook=unique)
def shape(data):
    if not isinstance(data,dict) or set(data)!={'name','version','entry','files'}:raise PackageError('package manifest expects name, version, entry, files')
    n=name(data['name'],'package name');v=version(data['version']);e=relpath(data['entry'])
    if not isinstance(data['files'],list) or not data['files']:raise PackageError('package files must be a nonempty list')
    files=sorted(relpath(f) for f in data['files'])
    if len(set(files))!=len(files) or e not in files:raise PackageError('package files must be unique and contain entry')
    return {'name':n,'version':v,'entry':e,'files':files}
def digest(meta,contents):
    h=hashlib.sha256()
    def push(x):
        h.update(len(x).to_bytes(8,'big'));h.update(x)
    push(layout_names.domain(meta));push(json.dumps(meta,sort_keys=True,separators=(',',':')).encode())
    for rel in meta['files']:push(rel.encode());push(contents[rel])
    return h.hexdigest()
def parse_imports(bytes_,rel,parse=None):
    # The extension parser translates its own syntax errors to ValueError.
    # Only ordinary package scans require the original Parser.
    try:
        text=bytes_.decode('utf-8')
        if parse is not None:return parse(text,rel)
        from portal_compiler import Parser,Error as CompilerError
        try:return Parser(text).program()[0]
        except CompilerError as e:raise ValueError(str(e)) from e
    except (UnicodeError,ValueError,RecursionError) as e:raise PackageError(f'cannot parse package source {rel}: {e}') from e
def own_imports(meta,contents,parse=None):
    files=set(meta['files'])
    graph={}
    for rel in meta['files']:
        graph[rel]=[]
        for u in parse_imports(contents[rel],rel,parse):
            if not isinstance(u,tuple):raise PackageError(f'package imports must have explicit aliases: {rel}')
            path,alias=u
            if isinstance(path,str) and path.startswith('pkg:'):raise PackageError('vendored source cannot use project package aliases')
            if not isinstance(path,str) or not path or '\\' in path or '\x00' in path or pathlib.PurePosixPath(path).is_absolute():raise PackageError(f'package imports must be relative: {rel}')
            target=posixpath.normpath(posixpath.join(posixpath.dirname(rel),path))
            if target not in files:raise PackageError(f'package import outside declared files: {rel} -> {path}')
            graph[rel].append(target)
    done=set();visiting=set()
    def visit(rel):
        if rel in visiting:raise PackageError(f'cyclic package import: {rel}')
        if rel in done:return
        visiting.add(rel)
        for child in graph[rel]:visit(child)
        visiting.remove(rel);done.add(rel)
    visit(meta['entry'])
    if done!=files:raise PackageError('package declares files not reachable from entry')
def load_package(path,parse=None):
    if path.is_symlink():raise PackageError('package directory must not be a symlink')
    root=path.resolve(strict=True)
    if not root.is_dir():raise PackageError('package path must be a directory')
    meta=shape(read_json(root/layout_names.package(root)))
    contents={f:safe_file(root,f).read_bytes() for f in meta['files']}
    own_imports(meta,contents,parse)
    return {'manifest':meta,'sha256':digest(meta,contents),'files_sha256':{f:hashlib.sha256(contents[f]).hexdigest() for f in meta['files']}},contents
def lock_bytes(lock):return (json.dumps(lock,sort_keys=True,indent=2)+'\n').encode()
def empty_lock():return {'format':1,'packages':{}}
def read_lock(root):
    p=root/layout_names.lock(root);vendor=root/layout_names.vendor(root)
    if p.is_symlink() or vendor.is_symlink():raise PackageError('lock/vendor must not be symlinks')
    if not p.exists():
        if vendor.exists():raise PackageError('vendored sources present but lock is missing')
        return empty_lock()
    lock=read_json(p)
    if not isinstance(lock,dict) or set(lock)!={'format','packages'} or type(lock['format']) is not int or lock['format']!=1 or not isinstance(lock['packages'],dict):raise PackageError('invalid lock format')
    for alias,rec in lock['packages'].items():
        name(alias,'package alias')
        if not isinstance(rec,dict) or set(rec)!={'manifest','sha256','files_sha256'}:raise PackageError(f'invalid lock record: {alias}')
        meta=shape(rec['manifest'])
        if rec['manifest']!=meta or not isinstance(rec['sha256'],str) or not HEX.fullmatch(rec['sha256']) or not isinstance(rec['files_sha256'],dict) or set(rec['files_sha256'])!=set(meta['files']) or any(not isinstance(x,str) or not HEX.fullmatch(x) for x in rec['files_sha256'].values()):raise PackageError(f'invalid lock record: {alias}')
    return lock
def verify(root,parse=None):
    lock=read_lock(root);vendor=root/layout_names.vendor(root)
    if not lock['packages']:
        if vendor.exists() and (not vendor.is_dir() or any(vendor.iterdir())):raise PackageError('unlocked vendored sources')
        return lock
    if not vendor.is_dir():raise PackageError('vendor directory missing')
    aliases=set(p.name for p in vendor.iterdir())
    if aliases!=set(lock['packages']):raise PackageError('vendor package names differ from lock')
    for alias,rec in lock['packages'].items():
        d=vendor/alias;meta=rec['manifest']
        if d.is_symlink() or not d.is_dir():raise PackageError(f'package directory invalid: {alias}')
        # Inspect only names/types within our explicit vendor; no extra file content is read.
        found=set()
        for folder,dirs,files in os.walk(d,followlinks=False):
            for n in [*dirs,*files]:
                p=pathlib.Path(folder)/n
                if p.is_symlink():raise PackageError(f'vendored symlink: {alias}/{p.relative_to(d)}')
            for n in files:found.add((pathlib.Path(folder)/n).relative_to(d).as_posix())
        if found!=set(meta['files']):raise PackageError(f'vendor file set drift: {alias}; missing={sorted(set(meta["files"])-found)} extra={sorted(found-set(meta["files"]))}')
        contents={}
        for f in meta['files']:
            contents[f]=safe_file(d,f).read_bytes()
            if hashlib.sha256(contents[f]).hexdigest()!=rec['files_sha256'][f]:raise PackageError(f'vendor content drift: {alias}/{f}; explicitly update from the package source')
        if digest(meta,contents)!=rec['sha256']:raise PackageError(f'lock identity drift: {alias}')
        own_imports(meta,contents,parse)
    return lock
def named_import(root,importer,spec,lock=None,parse=None):
    # Exact project lock alias, not package name lookup or version resolution.
    root=root.resolve();importer=importer.resolve()
    if not spec.startswith('pkg:'):raise PackageError('expected pkg:ALIAS')
    alias=name(spec[4:],'package alias')
    if not (root/layout_names.project(root)).is_file() or (root/layout_names.project(root)).is_symlink():
        raise PackageError('named package import requires explicit project source root')
    base=root/layout_names.vendor(root)
    if not importer.is_relative_to(root):raise PackageError('module escapes source root')
    if importer.is_relative_to(base):raise PackageError('vendored source cannot use project package aliases')
    if lock is None:lock=verify(root,parse)
    rec=lock['packages'].get(alias)
    if rec is None:raise PackageError('package alias not pinned: '+alias)
    return safe_file(base/alias,rec['manifest']['entry']).resolve()

def verify_imports(root,lock,entries,parse=None):
    # Preserve existing compiler diagnostics for projects without dependencies.
    if not lock['packages']:return
    base=root/layout_names.vendor(root)
    def owner(p):
        if not p.is_relative_to(base):return None
        rel=p.relative_to(base)
        if len(rel.parts)<2 or rel.parts[0] not in lock['packages']:raise PackageError(f'unlocked package import: {rel}')
        return rel.parts[0]
    seen=set()
    def visit(p):
        if p in seen:return
        seen.add(p)
        srcowner=owner(p)
        if not p.is_file():return # actual compiler emits its ordinary missing-file diagnostic
        for imp in parse_imports(p.read_bytes(),str(p.relative_to(root)),parse):
            rel=imp[0] if isinstance(imp,tuple) else imp
            if rel.startswith('pkg:'):
                if not isinstance(imp,tuple):raise PackageError('named package import requires an explicit module alias')
                target=named_import(root,p,rel,lock,parse)
            else:target=(p.parent/rel).resolve()
            if not target.is_relative_to(root):raise PackageError('module escapes source root')
            targetowner=owner(target)
            if targetowner is not None and targetowner!=srcowner:
                rec=lock['packages'][targetowner]
                if srcowner is not None or target!=base/targetowner/rec['manifest']['entry']:raise PackageError(f'package import must use public entry: {targetowner}')
                if not isinstance(imp,tuple):raise PackageError('package import requires an explicit alias')
                if pathlib.PurePosixPath(rel).is_absolute():raise PackageError('package entry import must be relative')
            if srcowner is not None and targetowner!=srcowner:raise PackageError(f'package source cannot import outside itself: {srcowner}')
            visit(target)
    for p in entries:
        if owner(p) is not None:raise PackageError("project entry/test cannot be a vendored package source")
        visit(p)
def change(root,path,alias=None,update=False,parse=None):
    lock=verify(root,parse);rec,contents=load_package(path,parse)
    alias=name(alias or rec['manifest']['name'],'package alias')
    old=lock['packages'].get(alias)
    if update:
        if old is None:raise PackageError(f'unknown package alias: {alias}')
        if old['manifest']['name']!=rec['manifest']['name']:raise PackageError('update must keep package identity')
        if old['sha256']==rec['sha256']:
            print(f'Already pinned {alias} {rec["manifest"]["version"]}');return
        if old['manifest']['version']==rec['manifest']['version']:raise PackageError('changed package content requires a distinct version')
        if old['manifest']['entry']!=rec['manifest']['entry']:raise PackageError('update must keep entry path; add a new alias for changed entry')
    elif old is not None:raise PackageError(f'package alias already exists: {alias}; use update')
    new={'format':1,'packages':{**lock['packages'],alias:rec}}
    vendor=root/layout_names.vendor(root);dest=vendor/alias
    # Stage within project. Normal synchronous failures restore previous vendor.
    # A crash between directory/lock commits fails closed on next check/build/test.
    with tempfile.TemporaryDirectory(prefix='.portal-package-',dir=root) as tmp:
        stage=pathlib.Path(tmp);fresh=stage/'fresh';fresh.mkdir()
        for f,body in contents.items():
            out=fresh/f;out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(body)
        staged_lock=stage/'lock';staged_lock.write_bytes(lock_bytes(new))
        created=not vendor.exists();vendor.mkdir(exist_ok=True)
        backup=stage/'old'
        if old is not None:os.replace(dest,backup)
        installed=False
        try:
            os.replace(fresh,dest);installed=True
            os.replace(staged_lock,root/layout_names.lock(root))
        except OSError:
            if installed:os.replace(dest,fresh)
            if old is not None:os.replace(backup,dest)
            if created:vendor.rmdir()
            raise
    print(f'Pinned {alias} {rec["manifest"]["version"]} {rec["sha256"]}')
    print(f'Use "pkg:{alias}" as an explicit module alias from any project source.')
    print(f'Import {layout_names.vendor(root)}/{alias}/{rec["manifest"]["entry"]} relative to your source file.')
