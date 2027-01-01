"""Generate checked C ABI bridges for explicit trusted local POD functions.
No raw pointers in Portal. Input strings borrow bytes during synchronous
calls. POD records copy to/from separately declared native structs."""
SCALARS={'i64':'int64_t','f64':'double','f32':'float','bool':'bool'}
from fixed_widths import CTYPES
SCALARS.update(CTYPES)
def signature(key):return list(key[2]),key[3]
def wrapper(key,records,types,Error,binding=None):
    _,name,args,r=key[:4]
    binding=binding or name
    native_names=dict(zip(args,key[4])) if len(key)>4 else {}
    if len(key)>4:native_names[r[7:-1]]=key[5][7:-1]
    if not r.startswith('result<') or not r.endswith('>'):raise Error('local C binding must return result<POD or scalar> or result<str>')
    out=r[7:-1]
    # An output record may carry exactly one owned byte field and scalar metadata.
    out_fields=records.get(out,{})
    byte_fields=[f for f,t in out_fields.items() if t=='str']
    meta_output=bool(byte_fields)
    if meta_output and (len(byte_fields)!=1 or len(out_fields)<2 or any(t!='str' and t not in SCALARS for t in out_fields.values())):
        raise Error('local C owned record requires one str and flat scalar metadata')
    def pod(t):
        if t not in records or t=='TxnData' or not records[t] or any(x not in SCALARS for x in records[t].values()):raise Error('local C binding requires flat scalar POD record '+t)
        return records[t]
    def ctype(t):
        if t in SCALARS:return SCALARS[t]
        pod(t);n=native_names.get(t,t)
        if '::' in n or n.startswith('__m_'):raise Error('local C POD must be declared in its binding source')
        return 'struct '+n
    checked=[]
    for t in dict.fromkeys([t for t in args if t not in SCALARS and t!='str']+[out] if out not in SCALARS and out!='str' and not meta_output else [t for t in args if t not in SCALARS and t!='str']):
        fields=pod(t);ct=ctype(t);lt=types[t]
        checked += [f'_Static_assert(sizeof({ct})==sizeof({lt}) && _Alignof({ct})==_Alignof({lt}),"local C POD size/alignment mismatch: {t}");']
        for f,ft in fields.items():
            checked += [f'_Static_assert(offsetof({ct},{f})==offsetof({lt},m_{f}),"local C POD offset mismatch: {t}.{f}");',f'_Static_assert(_Generic((({ct}*)0)->{f},{SCALARS[ft]}:1,default:0),"local C POD field type mismatch: {t}.{f}");']
    params=[];native=[];call=[];body=[]
    for i,t in enumerate(args):
        params.append(f'{types[t]} a{i}')
        if t=='str':
            native+=['const unsigned char *','size_t'];call += [f'a{i}.p',f'a{i}.n']
        elif t in SCALARS:native.append(ctype(t));call.append(f'a{i}')
        else:
            fields=pod(t);native.append('const '+ctype(t)+' *')
            body.append(f'{ctype(t)} in{i}={{'+','.join(f'.{f}=a{i}.m_{f}' for f in fields)+'};');call.append(f'&in{i}')
    if out=='str':
        # New explicit bounded, caller-owned buffer ABI. Existing scalar/POD
        # declarations retain the exact bridge source and ABI.
        native+=['unsigned char *','size_t','size_t *']
        params+=['S *out','S *err']
        checked.append(f'_Static_assert(_Generic(&{name},int (*)('+','.join(native)+'):1,default:0),"local C signature mismatch: '+name+'");')
        body+=['size_t cap=65536,written=SIZE_MAX;unsigned char *buf=calloc(cap,1);',
               'if(!buf){*err=lt_s("local C allocation failed",25);return false;}',
               f'int status={name}('+','.join(call+['buf','cap','&written'])+');',
               'if(status){free(buf);*err=lt_s("local C call failed",19);return false;}',
               'if(written>cap){free(buf);*err=lt_s("local C result exceeds capacity",31);return false;}',
               '*out=lt_copy_in(lt_region,(S){buf,written});free(buf);return true;']
        return '\n'.join(checked+[f'static bool lt_ffi_local_{binding}('+','.join(params)+'){'+''.join(body)+'}'])
    if meta_output:
        n=native_names.get(out,out)
        if '::' in n or n.startswith('__m_'):raise Error('local C metadata must be declared in its binding source')
        ct='struct '+n
        native+=['unsigned char *','size_t','size_t *',ct+' *']
        params+=[types[out]+' *out','S *err']
        for f,t in out_fields.items():
            if t!='str':checked.append(f'_Static_assert(_Generic((({ct}*)0)->{f},{SCALARS[t]}:1,default:0),"local C metadata field type mismatch: {out}.{f}");')
        checked.append(f'_Static_assert(_Generic(&{name},int (*)('+','.join(native)+'):1,default:0),"local C signature mismatch: '+name+'");')
        body+=['size_t cap=65536,written=SIZE_MAX;unsigned char *buf=calloc(cap,1);',
               'if(!buf){*err=lt_s("local C allocation failed",25);return false;}',ct+' v={0};',
               f'int status={name}('+','.join(call+['buf','cap','&written','&v'])+');',
               'if(status){free(buf);*err=lt_s("local C call failed",19);return false;}',
               'if(written>cap){free(buf);*err=lt_s("local C result exceeds capacity",31);return false;}']
        for f,t in out_fields.items():
            if t in ('f32','f64'):body.append(f'if(!isfinite(v.{f})){{free(buf);*err=lt_s("nonfinite local C result",24);return false;}}')
        body.append('S owned=lt_copy_in(lt_region,(S){buf,written});free(buf);')
        body.append('*out=('+types[out]+'){'+','.join(f'.m_{f}='+('owned' if t=='str' else f'v.{f}') for f,t in out_fields.items())+'};return true;')
        return '\n'.join(checked+[f'static bool lt_ffi_local_{binding}('+','.join(params)+'){'+''.join(body)+'}'])
    ct=ctype(out);native.append(ct+' *');params += [types[out]+' *out','S *err']
    checked.append(f'_Static_assert(_Generic(&{name},int (*)('+','.join(native)+'):1,default:0),"local C signature mismatch: '+name+'");')
    body += [ct+' v={0};',f'if ({name}('+','.join(call+['&v'])+')) {{ *err=lt_s("local C call failed",19);return false; }}']
    if out in ('f32','f64'):body.append('return lt_'+out+'_checked(v,out,err);')
    elif out in SCALARS:body.append('*out=v;return true;')
    else:
        fields=pod(out)
        for f,t in fields.items():
            if t in ('f32','f64'):body.append(f'if(!isfinite(v.{f})){{*err=lt_s("nonfinite local C result",24);return false;}}')
        body.append('*out=('+types[out]+'){'+','.join(f'.m_{f}=v.{f}' for f in fields)+'};return true;')
    return '\n'.join(checked+[f'static bool lt_ffi_local_{binding}('+','.join(params)+'){'+''.join(body)+'}'])
