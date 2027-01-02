"""Rebuild unsigned Portal source artifacts offline from one verified source kit."""
import argparse,gzip,hashlib,io,json,os,tarfile,tempfile
from pathlib import Path
VERSION='1.22.0-rc.106'
NAME='Portal-Developer-Kit-'+VERSION
CREATED='2027-01-02T00:00:00Z' # Fixed release metadata epoch, not observed rebuild time.
PREFIX='compiler/bundle/'
def sha(data):return hashlib.sha256(data).hexdigest()
def inventory(root):
    if root.is_symlink() or not root.is_dir():raise ValueError('invalid source directory')
    result={}
    for f in sorted(root.rglob('*'),key=lambda p:p.relative_to(root).as_posix()):
        if f.is_symlink():raise ValueError('symlink in source')
        if f.is_dir():continue
        if not f.is_file():raise ValueError('special source entry')
        result[f.relative_to(root).as_posix()]=f.read_bytes()
    for base in ('',PREFIX):
        key=base+'SHA256SUMS'
        want={}
        for row in result[key].decode('utf-8').splitlines():
            digest,rel=row.split('  ',1)
            if rel in want:raise ValueError('duplicate path '+rel)
            want[rel]=digest
        actual={p[len(base):]:sha(b) for p,b in result.items() if p.startswith(base) and p!=key}
        if want!=actual:raise ValueError('inventory or content mismatch '+base)
    return result

def spdx(files,package,data):
    records=[];hashes=[]
    for index,(path,b) in enumerate(files.items()):
        h=hashlib.sha1(b,usedforsecurity=False).hexdigest()
        hashes.append(h)
        derived=path.startswith(PREFIX+'lib/ucd/') and path.endswith('.inc')
        unicode_notice=path in (PREFIX+'lib/ucd/UNICODE-LICENSE.txt',PREFIX+'lib/ucd/copyright')
        concluded='Unicode-3.0' if derived or unicode_notice else 'Apache-2.0'
        records.append(dict(SPDXID='SPDXRef-File-'+str(index+1),fileName='./'+path,
            checksums=[dict(algorithm='SHA1',checksumValue=h),dict(algorithm='SHA256',checksumValue=sha(b))],
            licenseConcluded=concluded,licenseInfoInFiles=['NOASSERTION'],
            copyrightText='Copyright 2023 Unicode, Inc.' if derived else ('NOASSERTION' if unicode_notice else 'Copyright 2026 Swirl Creative LLC')))
    verify=hashlib.sha1(''.join(sorted(hashes)).encode(),usedforsecurity=False).hexdigest()
    pkg=dict(SPDXID='SPDXRef-SDK',name='Portal Developer Kit',versionInfo=VERSION,
        packageFileName=package,downloadLocation='NOASSERTION',filesAnalyzed=True,
        checksums=[dict(algorithm='SHA256',checksumValue=sha(data))],
        packageVerificationCode=dict(packageVerificationCodeValue=verify),
        licenseConcluded='Apache-2.0 AND Unicode-3.0',licenseDeclared='Apache-2.0 AND Unicode-3.0',licenseInfoFromFiles=['NOASSERTION'],
        copyrightText='Copyright 2026 Swirl Creative LLC; Unicode data retains separate attribution',comment='See DEPENDENCIES.json and NOTICE for host dependencies and Unicode data notices.')
    return dict(spdxVersion='SPDX-2.3',dataLicense='CC0-1.0',SPDXID='SPDXRef-DOCUMENT',name=NAME,
        documentNamespace='urn:portal:kit:sha256:'+sha(data),
        creationInfo=dict(created=CREATED,creators=['Tool: Portal-repack-'+VERSION]),
        packages=[pkg],files=records,relationships=[
            dict(spdxElementId='SPDXRef-DOCUMENT',relationshipType='DESCRIBES',relatedSpdxElement='SPDXRef-SDK'),
            *[dict(spdxElementId='SPDXRef-SDK',relationshipType='CONTAINS',relatedSpdxElement=r['SPDXID'])for r in records]])

def pack(root,out,quiet=False):
    files=inventory(root)
    if json.loads(files['DEPENDENCIES.json'])['kit']!=VERSION:raise ValueError('version mismatch')
    if out.resolve().is_relative_to(root.resolve()) or out.exists() or out.is_symlink():
        raise ValueError('use a fresh separate output directory')
    buf=io.BytesIO()
    with gzip.GzipFile(filename='',fileobj=buf,mode='wb',mtime=0,compresslevel=9) as gz:
        with tarfile.open(fileobj=gz,mode='w',format=tarfile.GNU_FORMAT)as tar:
            directories={p for name in files for p in Path(NAME,name).parents if p!=Path('.')}
            for directory in sorted(directories,key=lambda p:p.as_posix()):
                item=tarfile.TarInfo(directory.as_posix())
                item.mode=0o755;item.type=tarfile.DIRTYPE;tar.addfile(item)
            for path,b in files.items():
                if b.startswith((b'\x7fELF',b'!<arch>')) or path.endswith(('.o','.so','.tgz','.pyc')):
                    raise ValueError('unexpected binary input '+path)
                item=tarfile.TarInfo(NAME+'/'+path)
                item.mode=0o755 if path in ('install.py','compiler/install.py','release.py') or path.startswith(PREFIX+'bin/') else 0o644
                item.size=len(b);tar.addfile(item,io.BytesIO(b))
    package=NAME+'.tgz';data=buf.getvalue()
    parts={package:data,NAME+'.spdx.json':(json.dumps(spdx(files,package,data),indent=1,sort_keys=True)+'\n').encode(),
           NAME+'.dependencies.json':files['DEPENDENCIES.json']}
    parts[NAME+'.review.json']=(json.dumps(review(files),sort_keys=True,indent=1)+'\n').encode()
    with tempfile.TemporaryDirectory(dir=out.parent) as td:
        stage=Path(td)/'release';stage.mkdir()
        for path,b in parts.items():(stage/path).write_bytes(b)
        checks=''.join(sha(b)+'  '+path+'\n' for path,b in parts.items())
        (stage/'SHA256SUMS').write_bytes(checks.encode('ascii'))
        stage.rename(out)
    if not quiet:print(checks,end='')

def review(files):
    # Source-license and component inventory; generated program dependencies are separate.
    records = []
    for path,b in files.items():
        key = path.removeprefix(PREFIX)
        state = 'project-source-apache-2.0'
        if key.startswith(('lib/','stdlib/','stdlib-versions/')) or key in ('bin/portal-classic','bin/portal-local-compiler'):
            state = 'project-source-apache-2.0'
        elif key.startswith('examples/'):
            state = 'project-source-apache-2.0'
        elif key == 'bin/portal-notices':
            state = 'project-source-apache-2.0'
        if key in ('lib/portal_layout.py','lib/read_at.h'):state='project-source-apache-2.0'
        if key.startswith('lib/ucd/') and key.endswith('.inc'):
            state = 'unicode-3.0-derivative'
        elif key in ('lib/ucd/copyright','lib/ucd/UNICODE-LICENSE.txt'):
            state = 'upstream-notice'
        elif path.endswith('/SHA256SUMS') or path=='SHA256SUMS':
            state = 'generated-checksums'
        records.append(dict(file=path,sha256=sha(b),review=state))
    return dict(format=1,kit=VERSION,clearance='repository-source-license-declared',
                scope='Repository source license inventory; external linked dependencies and generated program distribution are separate.',
                dependencies=NAME+'.dependencies.json',files=records)


def verify_release(root,target):
    # Reproduce all expected bytes from an independently trusted source tree.
    with tempfile.TemporaryDirectory(prefix='portal-repack-') as tmp:
        fresh = Path(tmp)/'release'
        pack(root,fresh,quiet=True)
        for expected in fresh.iterdir():
            file=target/expected.name
            if (file.is_symlink() or not file.is_file() or
                    file.stat().st_size!=expected.stat().st_size or file.read_bytes()!=expected.read_bytes()):
                raise ValueError('release verification failed: '+expected.name)
        print('Verified five expected release files against local source. No signature check.')

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('destination',type=Path)
    ap.add_argument('--verify',action='store_true',help='rebuild and compare the expected files in an existing output directory')
    a=ap.parse_args()
    try:(verify_release if a.verify else pack)(Path(__file__).resolve().parent,a.destination)
    except (OSError,ValueError,KeyError)as e:ap.error(str(e))
