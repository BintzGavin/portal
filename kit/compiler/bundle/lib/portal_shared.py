"""Opt-in trusted installed shared libraries for Linux x86_64 GNU only.
Pins actual installed files and ELF SONAME/NEEDED closure at compile/check.
Runtime loader remains the system loader: no runtime integrity or isolation claim.
"""
import hashlib,json,os,pathlib,re,stat,subprocess,tempfile
P=pathlib.Path
SONAME=re.compile(r'(?:lib[A-Za-z0-9_+.-]+|ld-linux-x86-64)\.so\.[0-9][A-Za-z0-9_.-]*\Z')
HEX=re.compile(r'[0-9a-f]{64}\Z')
BASE=P('/usr/lib/x86_64-linux-gnu')
MAX_SHARED=16*1024*1024
OVERRIDES=('LD_LIBRARY_PATH','LD_PRELOAD','LD_AUDIT','LIBRARY_PATH','COMPILER_PATH','GCC_EXEC_PREFIX','CPATH','C_INCLUDE_PATH','CPLUS_INCLUDE_PATH')
ENV={'PATH':'/usr/bin:/bin','LC_ALL':'C','LANG':'C'}
def die(msg):raise ValueError(msg)
def hash_bytes(b):return hashlib.sha256(b).hexdigest()
def tool(argv):
    p=subprocess.run(argv,capture_output=True,text=True,stdin=subprocess.DEVNULL,env=ENV,timeout=10)
    if p.returncode:die('shared declaration inspection failed: '+p.stderr[:200])
    return p.stdout

def clean_env():
    if any(os.environ.get(k) for k in OVERRIDES):die('shared library builds reject linker/compiler/loader override environment')

def canonical(path):
    if not isinstance(path,str) or not path.startswith(str(BASE)+'/'):die('shared path must be canonical installed host path')
    p=P(path)
    if p.as_posix()!=path or p.parent!=BASE or not re.fullmatch(r'[A-Za-z0-9_.+-]+',p.name) or p.resolve()!=p or not p.is_file():die('unsafe or missing shared path: '+path)
    return p

def data_at(path):
    p=canonical(path)
    with p.open('rb') as f:
        s=os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_size>MAX_SHARED:die('shared file exceeds bound')
        b=f.read(MAX_SHARED+1);t=os.fstat(f.fileno())
        if len(b)>MAX_SHARED or (s.st_dev,s.st_ino,s.st_size,s.st_ctime_ns,s.st_mtime_ns)!=(t.st_dev,t.st_ino,t.st_size,t.st_ctime_ns,t.st_mtime_ns):die('shared file changed during read')
    # ELF64 LE, ET_DYN, EM_X86_64. Metadata is parsed against snapshotted bytes.
    if len(b)<64 or b[:6]!=b'\x7fELF\x02\x01' or int.from_bytes(b[16:18],'little')!=3 or int.from_bytes(b[18:20],'little')!=62:die('shared file not an ELF64 x86-64 DYN object')
    return b

def metadata(blob):
    with tempfile.TemporaryDirectory(prefix='portal-shared-inspect-') as td:
        p=P(td)/'lib.so';p.write_bytes(blob)
        data=tool(['/usr/bin/readelf','-d',str(p)])
    if re.search(r'\((?:RPATH|RUNPATH|FILTER|AUXILIARY|AUDIT|DEPAUDIT)\)',data):die('shared object has unsupported runtime lookup tags')
    sonames=re.findall(r'\(SONAME\).*?\[([^\]]+)\]',data);needs=re.findall(r'\(NEEDED\).*?\[([^\]]+)\]',data)
    if len(sonames)!=1 or not SONAME.fullmatch(sonames[0]) or len(needs)>32 or len(set(needs))!=len(needs) or any(not SONAME.fullmatch(n) for n in needs):die('invalid ELF soname/needed metadata')
    return sonames[0],needs

def host_resolution():
    rows={}
    for line in tool(['/usr/sbin/ldconfig','-p']).splitlines():
        m=re.fullmatch(r'\s*([^ ]+) \(libc6,x86-64\) => (\S+)\s*',line)
        if m:rows.setdefault(m[1],set()).add(str(P(m[2]).resolve()))
    return rows

class SharedSet:
    def __init__(self,*,max_items=32,prepared=False):
        if type(max_items)is not int or not 1<=max_items<=64:die('invalid shared item bound')
        self.records={};self.direct=set();self.direct_order=[];self.total=0;self.max_items=max_items;self.prepared=prepared
    def add_binding(self,items,*,runtime=False):
        clean_env()
        if runtime and not self.prepared:die('runtime pins require prepared shared mode')
        if not isinstance(items,list) or not 1<=len(items)<=self.max_items:die('invalid shared dependency list')
        local={};direct=set();resolutions=host_resolution()
        for item in items:
            if not isinstance(item,dict) or set(item)!={'path','sha256','soname','needed','link'}:die('invalid shared dependency descriptor')
            name=item['soname'];need=item['needed'];hashv=item['sha256']
            if not isinstance(name,str) or not SONAME.fullmatch(name) or name in local or not isinstance(hashv,str) or not HEX.fullmatch(hashv) or type(item['link']) is not bool or not isinstance(need,list) or len(need)>32 or any(not isinstance(n,str) or not SONAME.fullmatch(n) for n in need):die('invalid shared declared ABI')
            blob=data_at(item['path'])
            if hash_bytes(blob)!=hashv:die('shared artifact drift: '+item['path'])
            if metadata(blob)!=(name,need):die('shared ELF soname/needed drift: '+name)
            if resolutions.get(name)!= {item['path']}:die('shared loader cache resolution ambiguous or differs: '+name)
            if name in self.records:
                old,old_blob=self.records[name]
                if {k:v for k,v in old.items() if k!='link'}!={k:v for k,v in item.items() if k!='link'} or old_blob!=blob:die('conflicting shared dependency '+name)
            else:
                if self.prepared and len(self.records)>=self.max_items:die('shared aggregate item count exceeds bound')
                self.total+=len(blob)
                if self.total>64*1024*1024:die('shared aggregate exceeds bound')
                self.records[name]=(dict(item),blob)
            if item['link']:
                if not name.startswith('lib') or (name=='libc.so.6' and not runtime):die('host loader/libc must be declared as implicit dependencies, not direct links')
                direct.add(name)
                if name not in self.direct_order:self.direct_order.append(name)
            local[name]=need
        if not direct:die('shared binding requires direct link')
        reached=set();stack=list(direct)
        while stack:
            n=stack.pop()
            if n in reached:continue
            if n not in local:die('undeclared shared dependency '+n)
            reached.add(n);stack.extend(local[n])
        if reached!=set(local):die('unreachable shared dependency declaration')
        self.direct.update(direct)
    def add_runtime(self,flags):
        """Snapshot compiler-owned dependencies selected by system_links.
        The flag list is internal, not a source/user linker option. Resolve
        exact canonical SONAMEs and their complete actual ELF closures, then
        stage all explicit libraries below. GCC supplies implicit libc.
        """
        clean_env()
        known={'-lm':'libm.so.6','-lz':'libz.so.1',
               '-l:libsqlite3.so.0':'libsqlite3.so.0','-ldl':'libdl.so.2'}
        if not self.prepared or any(flag not in known for flag in flags):
            die('unsupported compiler runtime link for prepared shared build')
        roots=list(dict.fromkeys([known[f] for f in flags]+['libc.so.6']))
        resolutions=host_resolution();rows={};pending=list(roots)
        while pending:
            name=pending.pop(0)
            if name in rows:continue
            if len(rows)>=self.max_items:die('runtime shared dependency graph exceeds bound')
            paths=resolutions.get(name,set())
            if len(paths)!=1:die('runtime shared loader resolution missing/ambiguous: '+name)
            path=next(iter(paths));blob=data_at(path);soname,needed=metadata(blob)
            if soname!=name:die('runtime shared SONAME mismatch: '+name)
            rows[name]=dict(path=path,sha256=hash_bytes(blob),soname=name,needed=needed,link=name in roots)
            pending.extend(needed)
        self.add_binding([rows[n] for n in roots+sorted(set(rows)-set(roots))],runtime=True)
    def recheck(self):
        clean_env();resolutions=host_resolution()
        for name,(rec,blob) in self.records.items():
            if resolutions.get(name)!= {rec['path']} or hash_bytes(data_at(rec['path']))!=rec['sha256']:die('shared dependency drift before/after link: '+name)
    def validate_output(self,path):
        data=tool(['/usr/bin/readelf','-d',str(path)])
        if re.search(r'\((?:RPATH|RUNPATH|FILTER|AUXILIARY|AUDIT|DEPAUDIT)\)',data):die('generated executable contains unexpected runtime lookup tags')
        needed=set(re.findall(r'\(NEEDED\).*?\[([^\]]+)\]',data))
        if (not self.prepared and not self.direct<=needed) or not needed<=set(self.records):die('generated executable dependency set differs from declaration')
    def stage(self,directory):
        self.recheck();staged=[]
        for name in (self.direct_order if self.prepared else sorted(self.direct)):
            if self.prepared and name=='libc.so.6':continue
            path=directory/name;path.write_bytes(self.records[name][1]);staged.append(str(path))
        return staged
