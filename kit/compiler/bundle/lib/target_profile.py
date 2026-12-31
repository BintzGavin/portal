"""Small native driver profiles. Target selection follows the actual C driver."""
from dataclasses import dataclass
import re,subprocess

class TargetError(Exception):pass

LINUX_LINK=('-s','-fno-ident','-ffunction-sections','-fdata-sections','-Wl,--gc-sections')
DARWIN_LINK=('-fno-ident','-Wl,-dead_strip')
@dataclass(frozen=True)
class Target:
    triple:str
    os:str
    libc:str
    compiler_flags:tuple
    link_flags:tuple
    def incremental(self):
        if self.os!='linux' or self.libc!='gnu':
            raise TargetError(f'incremental build is qualified only for Linux GNU targets; got {self.triple}')
    def validate(self,features):
        if self.os=='darwin':
            unsupported=features.intersection(('transaction','regular-read','borrowed-chunk','foreign','debug'))
            if unsupported:
                raise TargetError(f'{self.triple}: unqualified target features: '+', '.join(sorted(unsupported)))
        if self.libc!='gnu' and 'debug' in features:raise TargetError(f'{self.triple}: unqualified target features: debug')

def profile(triple):
    if not isinstance(triple,str) or not re.fullmatch(r'[A-Za-z0-9_.+-]+',triple):
        raise TargetError('C driver returned an invalid target triple')
    t=triple.lower()
    if re.search(r'(?:^|-)linux-(?:gnu|musl)[a-z0-9_]*$',t):
        return Target(triple,'linux','musl' if 'linux-musl' in t else 'gnu',(),LINUX_LINK)
    if re.search(r'(?:^|-)apple-darwin[0-9.]*$',t):
        return Target(triple,'darwin','libsystem',('-D_DARWIN_C_SOURCE=1','-DLT_NO_TXN=1'),DARWIN_LINK)
    raise TargetError(f'unsupported C driver target {triple}; native profiles: Linux GNU/musl, macOS candidate (no Windows/WASI support)')

def detect(cc):
    try:
        p=subprocess.run([cc,'-dumpmachine'],capture_output=True,text=True,check=True,timeout=10)
    except (OSError,subprocess.SubprocessError) as e:
        raise TargetError(f'cannot identify C driver target for {cc}: {e}') from e
    return profile(p.stdout.strip())

def features(functions):
    # Emitter's specialized function bodies contain resolved builtin call
    # names. Conservatively flag even a compiled helper not called at runtime.
    seen=set()
    def walk(node):
        if not isinstance(node,(tuple,list)):return
        if isinstance(node,tuple) and node and node[0]=='call':
            n=node[1]
            if n in ('http_listen_on','http_listen','http_port','http_next','http_status','http_method','http_path','http_body','http_header','http_reply','http_reply_json','http_call','http_response_status','http_response_body'):seen.add('http')
            if n in ('txn_open','txn_write','txn_close'):seen.add('transaction')
            if n in ('parallel_map','parallel_read_map','parallel_try_map'):seen.add('parallel')
            if n in ('open_input','read_at','__m_intrinsic_open_input','__m_intrinsic_read_at','try_open_regular','reader_seek','reader_tell','__m_intrinsic_reader_seek','__m_intrinsic_reader_tell'):seen.add('regular-read')
            if n in ('read_chunk_view','reader_regular'):seen.add('borrowed-chunk')
        for item in node:walk(item)
    for _,_,_,body in functions:walk(body)
    return seen
