"""Cross-process receipt reuse for trusted single-writer graph-v1 full builds."""
import argparse,hashlib,json,os,pathlib,shutil,stat,sys,tempfile
from portal_layout import cache
from portal_receipts import source_id,same,tree,digest,identity,sha,parse_inventory

LIMIT=8*1024*1024

def hash_json(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def context(sdk,root,cc,opt):
    # Bind the actual process environment without storing its values. The boot
    # and interpreter identities prevent cross-host or interpreter reuse.
    return dict(version=1,sdk=str(sdk),project=str(root),compiler=cc,opt=opt,
                sdk_manifest=digest(sdk/'SHA256SUMS'),
                runtime=[sys.executable,identity(sys.executable),sys.version],
                boot=pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
                environment=hash_json(dict(os.environ)))

def read_receipt(file):
    if file.is_symlink():raise ValueError('cached build receipt must not be a symlink')
    try:
        fd=os.open(file,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    except FileNotFoundError:return None
    try:
        m=os.fstat(fd)
        if not stat.S_ISREG(m.st_mode) or m.st_uid!=os.getuid() or m.st_mode&0o077 or m.st_size>LIMIT:return None
        with os.fdopen(fd,'rb',closefd=False)as f:return json.loads(f.read(LIMIT+1))
    except (OSError,ValueError,UnicodeError,RecursionError):return None
    finally:os.close(fd)

def save(file,receipt):
    data=json.dumps(receipt,sort_keys=True,separators=(',',':')).encode()
    if len(data)>LIMIT:return
    with tempfile.NamedTemporaryFile(prefix='.cached-full-',dir=file.parent,delete=False)as stage:
        tmp=pathlib.Path(stage.name)
        try:
            stage.write(data);stage.flush();os.fsync(stage.fileno());stage.close()
            os.replace(tmp,file)
        finally:
            if tmp.exists():tmp.unlink()

def hit(receipt,ctx,sdk,root,out):
    if type(receipt)is not dict or receipt.get('context')!=ctx:return False
    try:
        stamps=receipt['sdk_paths']
        # A truncated receipt must not lose validation of a listed SDK file.
        files=parse_inventory(sdk,(sdk/'SHA256SUMS').read_bytes())
        required={str(sdk),str(sdk/'SHA256SUMS')}
        for p in files:
            required.add(str(p))
            required.update(str(q)for q in p.parents if q.is_relative_to(sdk))
        if not required<=stamps.keys() or not same(stamps):return False
        if receipt['source']!=source_id(tree(root)).hex():return False
        native=receipt['native'];headers_hash,headers=native['dependencies']
        if not headers or not native['paths'] or not same(native['paths']):return False
        if any(sha(p)!=headers_hash[p]for p in headers):return False
        if not out.is_file() or out.is_symlink() or stat.S_IMODE(out.stat().st_mode)!=receipt['mode']:return False
        return digest(out)==receipt['output']
    except (OSError,TypeError,KeyError,ValueError,AttributeError):return False

def main(sdk,argv):
    p=argparse.ArgumentParser(prog='portal cached-build',description=__doc__)
    p.add_argument('--project',type=pathlib.Path,default=pathlib.Path.cwd())
    p.add_argument('--native-guard',action='store_true',help=argparse.SUPPRESS)
    p.add_argument('--cc',default='gcc');p.add_argument('--opt',choices=('O0','O1','O2','O3','Os'),default='O2')
    a=p.parse_args(argv)
    if not sys.platform.startswith('linux'):raise ValueError('cached build requires Linux')
    from portal_workspace import locate,read_manifest,manifest_data
    root=locate(a.project)
    data=manifest_data(root)
    if type(data)is not dict or data.get('edition')!='graph-v1':raise ValueError('cached build requires graph-v1')
    name,_,_,native=read_manifest(root,with_native=True,graph=True)
    if native is not None:raise ValueError('cached build does not accept native source configuration')
    cc=shutil.which(a.cc)
    if not cc:raise ValueError('C compiler not found: '+a.cc)
    cc=os.path.abspath(cc)
    sdk=pathlib.Path(sdk).resolve(strict=True)
    if root.is_relative_to(sdk) or sdk.is_relative_to(root):raise ValueError('SDK and project must be disjoint')
    slot=root/cache(root);out=slot/'bin'/name;file=slot/'cached-full.json'
    for f in (slot,slot/'bin',out,file):
        if f.is_symlink():raise ValueError('cached build output or receipt must not be a symlink')
    ctx=context(sdk,root,cc,a.opt)
    previous=read_receipt(file)
    if hit(previous,ctx,sdk,root,out):
        if a.native_guard and cache(root)=='.portal':
            from portal_native_cache import guard
            guard(sdk,root,out,file,previous,ctx)
        print('Reused '+str(out.relative_to(root)))
        return 0
    # A miss uses the same traced full build and publication as the resident
    # backend. Only a successfully observed executable may populate a receipt.
    from portal_build_session import BuildSession
    from portal_full import FullSession
    base=BuildSession(sdk,root,graph=True)
    session=FullSession(base,cc,False,1,8192,False)
    r=session.build('.',a.opt)
    sys.stdout.buffer.write(r.stdout);sys.stderr.buffer.write(r.stderr)
    if r.returncode:return r.returncode
    result=session.results.items.get((root,a.opt))
    if result is not None and context(sdk,root,cc,a.opt)==ctx:
        try:
            _,mode=json.loads(result.inputs)
            receipt=dict(context=ctx,sdk_paths=session.sdk_files,
                         source=result.source.hex(),native=json.loads(result.native),
                         mode=mode,output=result.output)
            save(file,receipt)
            if a.native_guard and cache(root)=='.portal' and read_receipt(file)==receipt:
                from portal_native_cache import guard
                guard(sdk,root,out,file,receipt,ctx)
        except (OSError,ValueError):
            # Build succeeded; cache storage is an optional convenience.
            pass
    return 0
