"""Opt-in disposable compiler-owned common-header PCH for ordinary incremental builds.

No retained header artifact, no new dependency mechanism, no native bindings.
The ordinary compiler still validates the full dependency graph on every build.
"""
import hashlib,json,os,pathlib,re,shutil,subprocess,sys,time

_OVERRIDE=('CPATH','C_INCLUDE_PATH','COMPILER_PATH','GCC_EXEC_PREFIX','SDKROOT',
           'CLANG_CONFIG_FILE_SYSTEM_DIR','CLANG_CONFIG_FILE_USER_DIR',
           'DEPENDENCIES_OUTPUT','SUNPRO_DEPENDENCIES','LD_PRELOAD','LD_AUDIT',
           'GCC_COMPARE_DEBUG','LD_LIBRARY_PATH')
_CONTEXT=re.compile(rb'\b__(?:BASE_FILE|INCLUDE_LEVEL|COUNTER|DATE|TIME|TIMESTAMP)__\b')
_INCLUDE='#include "program.h"\n'
_LIMIT=32*1024*1024

def eligible(cc):
    # The direct native drivers under Linux own PCH validity. Unknown/script
    # launchers and toolchain overrides use the existing compilation path.
    if sys.platform!='linux' or any(os.environ.get(k) for k in _OVERRIDE):return False
    try:
        with pathlib.Path(shutil.which(cc) or cc).resolve(strict=True).open('rb') as f:
            return f.read(4)==b'\x7fELF'
    except (OSError,ValueError):return False

def family(cc):
    try:
        text=subprocess.check_output([cc,'--version'],text=True,timeout=10).splitlines()[0]
        if re.search(r'\bclang version \d',text):return 'clang'
        if re.search(r'\b(?:gcc|cc)\b.*\d',text,re.I):return 'gcc'
    except (OSError,subprocess.SubprocessError,IndexError,UnicodeError):pass
    return None

class Prepared:
    def __init__(self,kind,path,header):
        self.kind=kind;self.path=path;self.header=header
        # Preserve the first source line number while avoiding a second header
        # inclusion. GCC verifies/loads the .gch via explicit original header.
        self.flags=['-Werror=invalid-pch','-include',str(header),'-H'] if kind=='gcc' else ['-include-pch',str(path)]
        self.trace=b'! '+os.fsencode(path)

    def source(self,text):
        if not text.startswith(_INCLUDE):raise ValueError('unexpected PCH unit prefix')
        return '\n'+text[len(_INCLUDE):]

    def accepted(self,returncode,stderr):
        return returncode==0 and (self.kind=='clang' or any(line==self.trace for line in stderr.splitlines()))

    def diagnostics(self,stderr):
        if self.kind=='clang':return stderr
        return b''.join(line for line in stderr.splitlines(keepends=True) if line.rstrip(b'\r\n')!=self.trace)

    def compile(self,cc,opts,c,source,output):
        c.write_text(self.source(source))
        result=subprocess.run([cc,*opts,*self.flags,'-c',str(c),'-o',output],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        if self.accepted(result.returncode,result.stderr):
            if result.stdout:os.write(1,result.stdout)
            if result.stderr:os.write(2,self.diagnostics(result.stderr))
            return True
        # A PCH-specific compiler failure or unverified GCC inclusion is not
        # a language diagnostic. Retry the canonical exact source/flags once.
        self.path.unlink(missing_ok=True)
        c.write_text(source)
        subprocess.run([cc,*opts,'-c',str(c),'-o',output],check=True)
        return False

def dependency_context(dependencies):
    sensitive=False
    # The original scanner already read/hash-verified these bytes. If a
    # subsequent read disagrees or fails, do not publish an object under a
    # stale dependency key; an opted build can be retried after the edit.
    try:
        items=json.loads(dependencies)
        for name,digest in items:
            data=pathlib.Path(name).read_bytes()
            if hashlib.sha256(data).hexdigest()!=digest:
                raise ValueError('compiler header changed during PCH preparation; retry')
            sensitive=sensitive or bool(_CONTEXT.search(data))
    except (OSError,TypeError) as exc:
        raise ValueError('compiler header unavailable during PCH preparation; retry') from exc
    return sensitive

def prepare(cc,opts,d,generated,dependencies,pending):
    # Four independent missing objects is an explicit conservative lower bound
    # for amortizing a preprocessing artifact; this is not a speed guarantee.
    if len(pending)<4:return None,'fewer-than-four-missing'
    if any(len(x)>1024*1024 or _CONTEXT.search(x.encode()) for x in generated):
        return None,'context-or-size'
    # Context macros evaluated while making a PCH can otherwise differ
    # from those in each ordinary translation unit.
    if dependency_context(dependencies):return None,'dependency-context'
    try:
        if shutil.disk_usage(d).free<128*1024*1024:return None,'disk-budget'
    except OSError:return None,'disk-budget'
    kind=family(cc)
    if kind is None:return None,'unknown-driver-family'
    header=d/'program.h';path=d/('program.h.gch' if kind=='gcc' else 'program.pch')
    try:
        result=subprocess.run([cc,*opts,'-x','c-header',str(header),'-o',str(path)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=60)
        if result.returncode or not path.is_file() or not 0<path.stat().st_size<=_LIMIT:
            path.unlink(missing_ok=True);return None,'pch-unavailable'
    except (OSError,subprocess.SubprocessError):
        path.unlink(missing_ok=True);return None,'pch-unavailable'
    # Publish no cached object before confirming the header closure still
    # equals the ordinary dependency key after native PCH generation.
    if dependency_context(dependencies):
        path.unlink(missing_ok=True);return None,'dependency-context'
    return Prepared(kind,path,header),None
