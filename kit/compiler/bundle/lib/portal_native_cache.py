"""Write a local native fast-path guard from a verified full-build receipt."""
import hashlib,os,pathlib,stat,tempfile
from portal_receipts import tree,source_id,identity,sha,same
MAGIC=b'PORTAL-NATIVE-GUARD-1\0'
LIMIT=8*1024*1024

def env_digest():
    h=hashlib.sha256()
    for k,v in sorted(os.environb.items()):h.update(k+b'='+v+b'\0')
    return h.hexdigest()

def guard(sdk,root,out,receipt_file,receipt,context):
    # Only the modern project layout and a trusted source-generated receipt.
    target=root/'.portal/cached-native.guard'
    if target.is_symlink():return
    try:
        # Reserve a new private guard inode atomically; then observe directory
        # stamps. In-place content publication does not alter parent stamps.
        # A crash/truncated guard fails its payload digest and is only a miss.
        fd,tmp=tempfile.mkstemp(prefix='.native-guard-',dir=target.parent)
        try:
            os.replace(tmp,target)
            source=tree(root)
            if source_id(source).hex()!=receipt['source']:return
            stamps=dict(receipt['sdk_paths'])
            stamps.update(receipt['native']['paths'])
            hashes={p:receipt['native']['dependencies'][0][p]for p in receipt['native']['dependencies'][1]}
            hashes.update({p:v for p,v in source.items()if isinstance(v,str)})
            for p,v in source.items():
                if isinstance(v,list):stamps[p]=v
            # Every traversed project directory is guarded. Add/remove/rename
            # forces a miss, including a new source not listed in the receipt.
            for folder,dirs,files in os.walk(root,followlinks=False):
                stamps[folder]=identity(folder)
                for name in dirs:
                    if os.path.islink(os.path.join(folder,name)):return
            hashes.update({str(receipt_file):sha(receipt_file),str(out):receipt['output'],str(sdk/'SHA256SUMS'):context['sdk_manifest'],
                           '/proc/sys/kernel/random/boot_id':sha('/proc/sys/kernel/random/boot_id')})
            stamps[context['runtime'][0]]=context['runtime'][1]
            stamps[str(out)]=identity(out)
            if not same(stamps) or source_id(tree(root)).hex()!=receipt['source']:return
            # Compiler and interpreter are checked by native PATH resolution;
            # no raw environment values are persisted.
            fields=[sha(sdk/'lib/cache_probe.c'),str(sdk/'bin/portal'),str(root),context['compiler'],
                    context['opt'],context['runtime'][0],os.getcwd(),
                    env_digest(),str(out.relative_to(root))]
            def pack(value):return os.fsencode(value)+b'\0'
            parts=[MAGIC,*map(pack,fields)]
            for path,value in sorted(stamps.items()):
                if value is None:parts.extend((b'M\0',pack(path)))
                else:parts.extend((b'S\0',pack(path),pack(','.join(map(str,value)))))
            for path,value in sorted(hashes.items()):
                parts.extend((b'H\0',pack(path),pack(value)))
            parts.append(b'Z\0')
            data=b''.join(parts)
            if len(data)>LIMIT:return
            with os.fdopen(fd,'wb',closefd=False)as f:
                f.write(data);f.write(hashlib.sha256(data).digest());f.flush();os.fsync(f.fileno())
        finally:
            os.close(fd)
            if os.path.exists(tmp):os.unlink(tmp)
    except (OSError,ValueError,TypeError,KeyError):
        # Optional acceleration never changes a successful build's result.
        return


def compile_helper(sdk,argv):
    import argparse,shutil,subprocess
    p=argparse.ArgumentParser(prog='portal native-cache',description='Compile optional local Linux cache launcher; requires GCC and OpenSSL development headers')
    p.add_argument('--out',required=True,type=pathlib.Path)
    a=p.parse_args(argv)
    if not __import__('sys').platform.startswith('linux'):raise ValueError('native cache requires Linux')
    out=a.out.absolute()
    if out.exists() or out.is_symlink() or not out.parent.is_dir() or out.parent.resolve().is_relative_to(sdk):raise ValueError('use a new output path in an existing directory outside the SDK')
    source=sdk/'lib/cache_probe.c'
    from portal_build_session import manifest_files,verify_coverage
    files=manifest_files(sdk);verify_coverage(sdk,files)
    cc=shutil.which('gcc')
    if not cc:raise ValueError('GCC is required')
    with tempfile.TemporaryDirectory(prefix='portal-native-cache-',dir=out.parent)as tmp:
        staged=pathlib.Path(tmp)/'portal-cache'
        cmd=[cc,'-std=c11','-O2','-Wall','-Wextra','-Werror','-DPORTAL_GUARD_SOURCE_SHA="'+sha(source)+'"',str(source),'-lcrypto','-o',str(staged)]
        r=subprocess.run(cmd)
        if r.returncode:return r.returncode
        # No overwrite of another file, even if it appeared during compilation.
        os.link(staged,out)
    print('Built '+str(out))
    return 0
