NAME='db_changes'
QUALIFIED='__m_intrinsic_'+NAME
def resolve(name,local):
    if name==NAME and name not in local:return QUALIFIED
def lower(em,args,types,error):
    if len(args)!=1:raise error('db_changes: wrong argument count')
    t,v,pre=em.materialize(em.expr(args[0]))
    em.need(t,'database')
    em.sqlite_used=True
    em.affected=True
    rt='result<i64>'
    em.typecheck(rt,False);r=em.fresh()
    return rt,r,pre+[f'{types[rt]} {r}={{0}};',f'{r}.ok=lt_db_changes({v},&{r}.value,&{r}.error);']
SOURCE="""
extern sqlite3_int64 sqlite3_changes64(sqlite3*);
static bool lt_db_changes(LTDB *d,I *out,S *err){
 if(!d||!d->p)return lt_db_err(err,"database closed");
 *out=(I)sqlite3_changes64(d->p);return true;
}
"""
