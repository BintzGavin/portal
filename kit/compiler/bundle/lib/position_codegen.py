from pathlib import Path
INPUT={'open_input':(('str',),'result<reader>'),'read_at':(('reader','i64','i64'),'result<str>'),'buffer_read_at':(('buffer','reader','i64','i64'),'result<i64>'),'buffer_read_chunk':(('buffer','reader','i64'),'result<i64>')}
OPS=('reader_tell','reader_seek',*INPUT)
QUALIFIED={'__m_intrinsic_'+op:op for op in OPS}
def resolve(name,local):
    if name in OPS and name not in local:
        return '__m_intrinsic_'+name
def lower(em,name,args,types,error):
    op=QUALIFIED.get(name,name)
    seek=op=='reader_seek'
    wants=('reader','i64') if seek else ('reader',)
    if op in INPUT:wants=INPUT[op][0]
    if len(args)!=len(wants):raise error(op+': wrong argument count')
    before=[];vals=[]
    for x,want in zip(args,wants):
        got,v,pre=em.materialize(em.expr(x))
        em.need(got,want)
        before+=pre;vals.append(v)
    if op in INPUT:
        rt=INPUT[op][1]
        em.typecheck(rt,False)
        if op!='buffer_read_chunk':em.inputs=True
        if op=='buffer_read_chunk':em.sequential_buffer_read=True
        if op=='read_at':em.position_read=True
        if op=='buffer_read_at':em.position_buffer_read=True
        if op=='open_input':em.regular_read_used=True
        v=em.fresh()
        before+=[f'{types[rt]} {v}={{0}};',f'{v}.ok=lt_{op}({",".join(vals)},&{v}.value,&{v}.error);']
        return rt,v,before
    rt='result<i64>'
    em.typecheck(rt,False)
    em.positions=True
    v=em.fresh()
    mode='true,'+vals[1] if seek else 'false,0'
    before+=[f'{types[rt]} {v}={{0}};',f'{v}.ok=lt_position({vals[0]},{mode},&{v}.value,&{v}.error);']
    return rt,v,before
def generate(em):
    if getattr(em,'sequential_buffer_read',False):
        yield BUFFER_READ_CHUNK
    if getattr(em,'positions',False):
        yield Path(__file__).with_name('position.h').read_text()
    if getattr(em,'position_read',False):
        yield Path(__file__).with_name('read_at.h').read_text()
    if getattr(em,'position_buffer_read',False):
        yield Path(__file__).with_name('buffer_read_at.h').read_text()

BUFFER_READ_CHUNK=r'''/* Consume bytes from the existing stdio stream directly into a buffer tail.
   An argument/read error preserves the logical destination; the stream may
   already have advanced and its error indicator may remain set. */
static bool lt_buffer_read_chunk(LB *b,Reader *r,I count,I *out,S *err){
 if(!r->f){*err=lt_s("reader is closed",16);return false;}
 if(r->borrowed_by){*err=lt_s("reader is borrowed",18);return false;}
 if(count<1||count>1048576){*err=lt_s("invalid chunk size",18);return false;}
 size_t start=b->n;
 lt_buffer_reserve_more(b,(size_t)count);
 size_t n=fread(b->p+start,1,(size_t)count,r->f);
 if(ferror(r->f)){*err=lt_s("read failed",11);return false;}
 b->n=start+n;*out=(I)n;return true;
}'''
