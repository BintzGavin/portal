"""Rebuild the fixed Unicode 15.1 data from an unpacked UCD. Python 3.10+."""
from pathlib import Path
import sys,hashlib,itertools
root,out=map(Path,sys.argv[1:3])
layout=sys.argv[3] if len(sys.argv)>3 else 'pages'
assert layout in ('ranges','pages')
out.mkdir(parents=True,exist_ok=True)
for line in Path(__file__).with_name('sources.sha256').read_text().splitlines():
    digest,file=line.split()
    if hashlib.sha256((root/file).read_bytes()).hexdigest()!=digest:
        raise SystemExit('Unexpected UCD input '+file)
def props(file):
    for row in (root/file).read_text(encoding='utf-8').splitlines():
        row=row.split('#',1)[0].strip()
        if not row:continue
        span,*values=[v.strip() for v in row.split(';')]
        points=[int(n,16) for n in span.split('..')]
        yield range(points[0],points[-1]+1),values
def save(name,lines):
    header='/* Derived and modified from Unicode 15.1.0 data, Copyright 2023 Unicode, Inc. See UNICODE-LICENSE.txt. */'
    (out/(name+'.inc')).write_text('\n'.join([header,*lines,'']),encoding='ascii')
def array(name,ty,x,k=12):
    yield f'static const {ty} uc_{name}[]={{'
    for i in range(0,len(x),k):
        yield ','.join(map(str,x[i:i+k]))+','
    yield '};'
def structures(name,ty,rows):
    return list(array(name,ty,['{'+','.join(map(str,x))+'}' for x in rows],6))
def mapping(name,table):
    payload=[];lookup=[]
    for c,(xs,compat) in sorted(table.items()):
        assert len(payload)<65536 and 0<len(xs)<256
        lookup.append((c,len(payload),len(xs),int(compat)))
        payload.extend(xs)
    save(name,structures(name,'UcMapping',lookup)+list(array(name+'_data','uint32_t',payload)))
def property_table(name,data):
    if layout=='ranges':
        lo=0;ranges=[]
        for tag,items in itertools.groupby(data):
            hi=lo+len(list(items))
            if tag:ranges.append((lo,hi,tag))
            lo=hi
        save(name,structures(name+'_range','UcRange',ranges)+[f'UC_RANGE_FN({name})'])
    else:
        pages={};index=[]
        for i in range(0,len(data),128):
            block=bytes(data[i:i+128])
            index.append(pages.setdefault(block,len(pages)))
        assert len(pages)<=65536
        pool=b''.join(pages)
        assert all(pool[index[c>>7]*128+(c&127)]==v for c,v in enumerate(data))
        save(name,[*array(name+'_page','uint8_t' if len(pages)<=256 else 'uint16_t',index,32),
                   *array(name+'_pool','uint8_t',pool,32),f'UC_PAGE_FN({name})'])
exclude={c for points,v in props('DerivedNormalizationProps.txt') if v[0]=='Full_Composition_Exclusion' for c in points}
ccc=bytearray(0x110000);decomp={};compose=[]
for line in (root/'UnicodeData.txt').read_text(encoding='utf-8').splitlines():
    f=line.split(';');c=int(f[0],16);ccc[c]=int(f[3])
    if not f[5]:continue
    compat=f[5].startswith('<')
    xs=[int(x,16) for x in f[5].split()[int(compat):]]
    decomp[c]=(xs,compat)
    if not compat and len(xs)==2 and c not in exclude:compose.append((*xs,c))
mapping('decomp',decomp)
save('compose',structures('compose','UcPair',sorted(compose)))
property_table('ccc',ccc)
mapping('fold',{r.start:([int(x,16) for x in v[1].split()],False) for r,v in props('CaseFolding.txt') if v[0] in ('C','F')})
tags='Other CR LF Control L V T LV LVT Extend ZWJ SpacingMark Prepend Regional_Indicator'.split()
save('classes',['enum { '+', '.join('UC_'+name for name in tags)+' };'])
g=bytearray(0x110000)
for r,v in props('auxiliary/GraphemeBreakProperty.txt'):
    for c in r:g[c]=tags.index(v[0])
for r,v in props('emoji/emoji-data.txt'):
    if v[0]=='Extended_Pictographic':
        for c in r:g[c]|=16
for r,v in props('DerivedCoreProperties.txt'):
    if v[0]=='InCB':
        for c in r:g[c]|=('None','Consonant','Linker','Extend').index(v[1])<<5
property_table('gcb',g)
