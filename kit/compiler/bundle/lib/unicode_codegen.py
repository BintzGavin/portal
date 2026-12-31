"""Emit pinned Unicode data once, only for the operations used by a program."""
from pathlib import Path
ROOT=Path(__file__).resolve().with_name('ucd')
PREFIX='__g_uc151_'
FORMS=('nfc','nfd','nfkc','nfkd')
BUILTINS={PREFIX+op:(['str'],'result<str>') for op in (*FORMS,'fold','key')}
BUILTINS[PREFIX+'cluster']=(['str','i64'],'result<i64>')

def signature(n):
    args='S s,I pos,I *out' if n==PREFIX+'cluster' else 'S s,S *out'
    return 'bool lt_'+n+'('+args+',S *err)'

def header(used):
    return '\n'.join(signature(n)+';' for n in sorted(used))

def runtime(used,partition):
    ops={n.removeprefix(PREFIX) for n in used}
    parts=['base.c']
    if ops-{'cluster'}:parts+=['text.c']
    if 'key' in ops or ops.intersection(FORMS):parts+=['ccc.inc','decomp.inc','compose.inc','norm.c']
    if 'fold' in ops or 'key' in ops:parts+=['fold.inc','fold.c']
    if 'key' in ops:parts+=['key.c']
    if 'cluster' in ops:parts+=['classes.inc','gcb.inc','cluster.c']
    lines=['/*\n'+(ROOT/'UNICODE-LICENSE.txt').read_text(encoding='utf8')+'\n*/']
    lines.extend((ROOT/f).read_text(encoding='utf8') for f in parts)
    for op in sorted(ops):
        if op=='cluster':call='uc_cluster(s,pos,out,err)'
        elif op=='key':call='uc_key(s,out,err)'
        elif op=='fold':call='uc_casefold(s,out,err)'
        else:call='uc_normalize(s,out,err,%d,%d)'%('k' in op,op.endswith('c'))
        lines.append(('' if partition else 'static ')+signature(PREFIX+op)+'{return '+call+';}')
    lines.extend(['#undef '+x for x in ('UC_LEN','UC_FAIL','UC_RANGE_FN','UC_PAGE_FN')])
    return '\n'.join(lines)+'\n'
