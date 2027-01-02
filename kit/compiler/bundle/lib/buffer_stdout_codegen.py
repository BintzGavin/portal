"""Explicit synchronous stdout buffer write+flush; no borrowed spans escape."""
import source_locations as hints

NAME='buffer_stdout_write'
QUALIFIED='__m_intrinsic_'+NAME
PARAMS=('buffer',)
RESULT='result<i64>'

def resolve(name,local):
    if name==NAME and name not in local:return QUALIFIED

def lower(em,name,args,types,error):
    if len(args)!=1:raise hints.call_arity(error(NAME+': wrong argument count'),name,PARAMS,RESULT,len(args))
    t,v,pre=em.materialize(em.expr(args[0]))
    hints.argument_need(em,t,'buffer',name,0,PARAMS,RESULT)
    em.buffer_stdout_used=True
    em.typecheck(RESULT,False);r=em.fresh()
    return RESULT,r,pre+[f'{types[RESULT]} {r}={{0}};',f'{r}.ok=lt_buffer_stdout_write({v},&{r}.value,&{r}.error);']

def runtime():
    return r"""/* Synchronous stdio only: no ownership change or retry. */
static bool lt_buffer_stdout_write(LB *b,I *out,S *err){
 if(b->n>INT64_MAX){*err=lt_s("write too large",15);return false;}
 if(ferror(stdout)){*err=lt_s("stdout error",12);return false;}
 if(b->n&&fwrite(b->p,1,b->n,stdout)!=b->n){*err=lt_s("write failed",12);return false;}
 if(fflush(stdout)||ferror(stdout)){*err=lt_s("flush failed",12);return false;}
 *out=(I)b->n;return true;
}
"""
