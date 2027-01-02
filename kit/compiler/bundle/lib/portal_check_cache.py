import portal_layout as layout_names
import collections,hashlib,json,os,pathlib,shutil,subprocess,sys

def digest(x):return hashlib.sha256(x).hexdigest()
def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':')).encode()
def statkey(p):
    st=p.stat();return (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)
class FileFingerprints:
    """Trusted local POSIX filesystem. Source files are not memoized. For
    compiler/header dependencies, stat follows links; file identity is dev/inode.
    Same dev/inode means the same underlying byte object even via a different
    hardlink. Changed mtime/ctime/size/inode triggers an exact byte hash."""
    def __init__(self):self.values={}
    def record(self,p):
        p=pathlib.Path(p);key=statkey(p);previous=self.values.get(str(p))
        if previous and previous[0]==key:return previous[1]
        with p.open('rb') as f:
            before=os.fstat(f.fileno())
            k=(before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns,before.st_ctime_ns)
            if k!=key:raise OSError('file changed before fingerprinting')
            b=f.read();after=os.fstat(f.fileno())
            k2=(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns)
            if k2!=key or statkey(p)!=key:raise OSError('file changed while fingerprinting')
        v=(key[0],key[1],digest(b));self.values[str(p)]=(key,v);return v
FINGERPRINTS=FileFingerprints()
class Graphs:
    def __init__(self,scan):self.scan=scan;self.parsed=collections.OrderedDict()
    def imports(self,raw):
        h=digest(raw)
        if h in self.parsed:
            self.parsed.move_to_end(h);return self.parsed[h]
        tokens=self.scan(raw.decode('utf8'));i=0;imports=[]
        while tokens[i].value=='use':
            i+=1
            if tokens[i].kind!='str':raise ValueError('nonlocal import')
            target=json.loads(tokens[i].value);i+=1
            if tokens[i].value=='as':
                i+=1
                if tokens[i].kind!='id':raise ValueError('unknown alias')
                i+=1
            if tokens[i].value!=';' or not isinstance(target,str) or target.startswith('pkg:'):
                raise ValueError('unqualified import')
            imports.append(target);i+=1
        if any(t.kind=='id' and t.value=='extern' for t in tokens):raise ValueError('native binding excluded')
        value=tuple(imports);self.parsed[h]=value
        if len(self.parsed)>1024:self.parsed.popitem(last=False)
        return value
    def snapshot(self,source,root):
        # These are explicit package graph inputs outside the local source
        # receipt. A local source hash cannot account for package lock/vendor
        # changes. Fail closed, including a dangling symlink.
        if any(os.path.lexists(root/n) for n in
               layout_names.MARKERS):
            raise ValueError('package state excluded from local check cache')
        blobs={};edges=[];size=0
        def walk(p):
            nonlocal size
            p=p.resolve()
            if not p.is_relative_to(root):raise ValueError('outside source root')
            if p in blobs:return
            folder=p.parent
            while folder!=root:
                if any(os.path.lexists(folder/n) for n in
                       layout_names.MARKERS):
                    raise ValueError('nested package state excluded from local check cache')
                folder=folder.parent
            raw=p.read_bytes();size+=len(raw)
            if len(blobs)>=512 or size>16*1024*1024:raise ValueError('graph exceeds pilot bounds')
            blobs[p]=raw
            for target in self.imports(raw):
                child=(p.parent/target).resolve();edges.append((str(p),target,str(child)));walk(child)
        walk(source)
        stamp=digest(canonical([sorted((str(p),digest(b)) for p,b in blobs.items()),sorted(edges)]))
        def reader(p):
            p=p.resolve()
            if p not in blobs:raise ValueError('compiler requested unregistered source')
            return blobs[p].decode('utf8')
        return stamp,reader
class Epoch:
    def __init__(self,core,frontend):
        self.core=core;self.frontend=frontend
        self.gcc=pathlib.Path(shutil.which('gcc')).resolve()
        self.cc1=pathlib.Path(subprocess.check_output([str(self.gcc),'-print-prog-name=cc1'],text=True).strip()).resolve()
        self.binaries=[self.gcc,self.cc1,pathlib.Path(sys.executable).resolve()]
        self.binary_guard=[(str(p),statkey(p)) for p in self.binaries]
        self.bin_hash=[(str(p),digest(p.read_bytes())) for p in self.binaries]
        self.target=subprocess.check_output([str(self.gcc),'-dumpmachine'],text=True).strip()
        probe=subprocess.run([str(self.gcc),'-E','-v','-x','c','-'],input='',text=True,capture_output=True,check=True)
        active=False;dirs=[]
        for line in probe.stderr.splitlines():
            if line.strip()=='#include <...> search starts here:':active=True;continue
            if line.strip()=='End of search list.':break
            if active:
                p=pathlib.Path(line.strip()).resolve()
                if p.is_dir():dirs.append(p)
        self.include_dirs=dirs
        self.dir_guard=[(str(p),statkey(p)) for p in dirs]
        self.env={k:os.environ.get(k) for k in ('PATH','CPATH','C_INCLUDE_PATH','GCC_EXEC_PREFIX','COMPILER_PATH','LIBRARY_PATH','LANG','LC_ALL','PYTHONPATH')}
        self.sdk=self.sdk_hash()
        self.key=digest(canonical([self.bin_hash,self.target,self.env,self.sdk,self.dir_guard,sys.version]))
    def sdk_hash(self):
        paths=sorted(set(self.core.glob('*.py'))|set(self.core.glob('*.h'))|set(self.frontend.glob('*.py'))|set(self.frontend.glob('*.h')))
        return digest(canonical([(str(p),FINGERPRINTS.record(p)) for p in paths]))
    def stable(self):
        try:return (self.sdk_hash()==self.sdk and
            pathlib.Path(shutil.which('gcc')).resolve()==self.gcc and
            [(str(p),statkey(p)) for p in self.binaries]==self.binary_guard and
            [(str(p),statkey(p)) for p in self.include_dirs]==self.dir_guard and
            all(os.environ.get(k)==v for k,v in self.env.items()))
        except (OSError,TypeError):return False

class FreshEpoch:
    """Explicit trusted native driver. Every check actually invokes it.

    Unlike the legacy GCC-only result receipt, no driver-dependency proof
    is reused. Guard the loaded SDK implementation and selected executable
    across requests; do not assume a wrapper's transitive toolchain identity.
    """
    def __init__(self,core,frontend,driver):
        self.core=core;self.frontend=frontend
        self.driver=pathlib.Path(driver)
        self.resolved=self.driver.resolve(strict=True)
        self.driver_guard=FINGERPRINTS.record(self.driver)
        self.python=pathlib.Path(sys.executable).resolve(strict=True)
        self.python_guard=FINGERPRINTS.record(self.python)
        self.sdk=Epoch.sdk_hash(self)
        self.target=subprocess.check_output([str(self.driver),'-dumpmachine'],text=True).strip()
    def stable(self):
        try:return (Epoch.sdk_hash(self)==self.sdk and
            self.driver.resolve(strict=True)==self.resolved and
            FINGERPRINTS.record(self.driver)==self.driver_guard and
            FINGERPRINTS.record(self.python)==self.python_guard)
        except (OSError,TypeError,ValueError,RuntimeError):return False

def dependencies(depfile,generated):
    # GCC -MT supplies a fixed target; parse a restricted, unambiguous subset
    # of Make prerequisite quoting. Never ask Make to interpret the receipt.
    # Paths with literal backslashes, colon, newline or unsupported quoting
    # bypass rather than risk caching dependencies under a different name.
    text=depfile.read_bytes().decode('utf8')
    # GCC wraps prerequisite lines at a whitespace delimiter.
    text=text.replace(' \\\n',' ')
    if not text.endswith('\n') or '\n' in text[:-1] or '\r' in text:return None
    target,sep,rest=text[:-1].partition(':')
    if target.strip()!='lt_dependency_graph' or not sep:return None
    paths=[];token=[];i=0
    def finish():
        if not token:return True
        raw=''.join(token);p=pathlib.Path(raw)
        if not p.is_absolute() or '\\' in raw or not p.is_file():return False
        paths.append(str(p.absolute()));token.clear();return True
    while i<len(rest):
        ch=rest[i];i+=1
        if ch=='\\':
            if i>=len(rest) or rest[i] not in (' ','\t','#'):return None
            nxt=rest[i];i+=1
            # A literal final backslash followed by a token delimiter may be
            # indistinguishable from an escaped space. Never accept this when
            # that alternative path exists (including a dangling symlink).
            if nxt in (' ','\t') and os.path.lexists(''.join(token)+'\\'):return None
            token.append(nxt)
        elif ch=='$':
            if i==len(rest) or rest[i]!='$':return None
            token.append('$');i+=1
        elif ch in (' ', '\t'):
            if not finish():return None
        elif ch in ('#',':',';','|') or ord(ch)<32 or ord(ch)==127:return None
        else:token.append(ch)
    if not finish():return None
    paths=sorted(set(paths))
    generated=str(generated.resolve())
    if generated not in paths:return None
    paths.remove(generated)
    return paths or None

def depstamp(paths):
    try:
        return digest(canonical([(p,FINGERPRINTS.record(p)) for p in paths]))
    except OSError:return None

class Cache:
    def __init__(self,limit=256):self.items=collections.OrderedDict();self.limit=limit
    def hit(self,key):
        saved=self.items.get(key)
        if saved is None:return False
        paths,stamp=saved
        if depstamp(paths)!=stamp:self.items.pop(key,None);return False
        self.items.move_to_end(key);return True
    def save(self,key,paths):
        if not paths:return False
        stamp=depstamp(paths)
        if stamp is None:return False
        self.items[key]=(paths,stamp);self.items.move_to_end(key)
        if len(self.items)>self.limit:self.items.popitem(last=False)
        return True
