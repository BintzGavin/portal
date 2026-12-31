"""Narrow trusted same-thread synchronous callback ABI (format 4).
The bridge may borrow the callback and its stack context only before returning;
native code is trusted. No pointer escapes into Portal or callback storage ABI.
"""
from portal_types import intern_signature

def dispatch_signature():
    return intern_signature({},['i64'],'i64')

def wrapper(key,name,types,Error):
    _,symbol,args,r=key[:4];sig=dispatch_signature()
    if args.count(sig)!=1 or any(t not in ('i64',sig) for t in args) or r!='result<i64>':
        raise Error('synchronous callback binding requires one fn(i64)->i64, i64 scalar arguments and result<i64>')
    ct=types[sig];dispatch='f_'+sig+'_call';tramp='lt_sync_callback_'+name
    params=[];native=[];call=[]
    for i,t in enumerate(args):
        arg='a'+str(i);params.append(types[t]+' '+arg)
        if t==sig:
            native+=['int64_t (*)(void *,int64_t)','void *']
            call += [tramp,'&'+arg]
        else:
            native.append('int64_t');call.append(arg)
    params+=['I *out','S *err'];native+=['int64_t *']
    return '\n'.join([
        f'static I {dispatch}({ct},I);',
        f'static int64_t {tramp}(void *raw,int64_t x){{Region r;lt_arena_begin(&r);I v={dispatch}(*(const {ct} *)raw,x);lt_arena_end(&r);return v;}}',
        f'_Static_assert(_Generic(&{symbol},int (*)('+','.join(native)+'):1,default:0),"synchronous callback ABI signature mismatch: '+symbol+'");',
        f'static bool lt_ffi_local_{name}('+','.join(params)+'){I v=0;if('+symbol+'('+','.join(call+['&v'])+')){*err=lt_s("local C call failed",19);return false;}*out=v;return true;}'
    ])
