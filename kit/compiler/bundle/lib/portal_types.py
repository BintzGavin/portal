# Type application syntax, shared by namespace resolution and typed lowering.
def split_type_app(t):
    if '<' not in t:return t,()
    base,raw=t.split('<',1)
    if not raw.endswith('>'):raise ValueError('invalid type application '+t)
    depth=0;start=0;parts=[]
    for i,ch in enumerate(raw[:-1]):
        if ch=='<':depth+=1
        elif ch=='>':depth-=1
        elif ch==',' and depth==0:
            parts.append(raw[start:i]);start=i+1
        if depth<0:raise ValueError('invalid type application '+t)
    parts.append(raw[start:-1])
    if depth!=0 or not all(parts):raise ValueError('invalid type application '+t)
    return base,tuple(parts)
def type_app(n,args):return n+'<'+','.join(args)+'>' if args else n

import hashlib
P='__pc_'
SCALARS={'i64','f64','str','bool'}
def intern_signature(registry,args,r):
    key=(tuple(args),r)
    name=P+'sig_'+hashlib.sha256(repr(key).encode()).hexdigest()[:24]
    if name in registry and registry[name]!=key:raise ValueError('callable signature collision')
    registry[name]=key
    return name

