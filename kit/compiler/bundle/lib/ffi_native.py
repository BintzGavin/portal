"""Trusted installed scalar C ABI catalogue, separate from byte adapters.
Each entry names the actual C types; language i64 represents a checked C int
or int64 result. Foreign float output must pass Portal's finite-only check.
"""
# (C argument types, C return type, domain checks). The installed <math.h>
# supplies the actual C declarations; the compiler validates the source declaration.
SCALARS={
 ('m','sqrt'):(('double',),'double',()),
 ('m','hypot'):(('double','double'),'double',()),
 ('m','log'):(('double',),'double',()),
 ('m','log1p'):(('double',),'double',()),
 ('m','log10'):(('double',),'double',()),
 ('m','exp'):(('double',),'double',()),
 ('m','expm1'):(('double',),'double',()),
 ('m','sin'):(('double',),'double',()),
 ('m','cos'):(('double',),'double',()),
 ('m','atan2'):(('double','double'),'double',()),
 ('m','pow'):(('double','double'),'double',()),
 ('m','floor'):(('double',),'double',()),
 ('m','ceil'):(('double',),'double',()),
 ('m','scalbn'):(('double','int'),'double',()),
 ('m','ilogb'):(('double',),'int',(('a0==0.0','ilogb undefined for zero'),)),
 ('m','llround'):(('double',),'long long',(('a0 < -0x1p63 || a0 >= 0x1p63','llround out of i64 range'),)),
}
PORTAL_TYPES={'double':'f64','int':'i64','long long':'i64'}
C_ABI={k:([PORTAL_TYPES[t] for t in a],f'result<{PORTAL_TYPES[r]}>') for k,(a,r,_) in SCALARS.items()}
# Curated span adapters use fixed declarations and host headers. A source
# declaration selects the optional dependency; unrelated programs never link it.
C_ABI[('crypto','sha256')]=(['str'],'result<str>')
C_ABI[('curl','request_bytes')]=(['str','str','vec_str','str','i64','i64','str'],'result<str>')
LIBRARIES={'zlib':('-lz','ffi_zlib.h'),'m':('-lm',None),'crypto':('-lcrypto','ffi_crypto.h'),'curl':('-lcurl','ffi_curl.h')}

def libraries(foreign):return list(dict.fromkeys(k[0] for k in foreign.values()))
def links(foreign):return [LIBRARIES[k][0] for k in libraries(foreign)]
def headers(foreign):return [LIBRARIES[k][1] for k in libraries(foreign) if LIBRARIES[k][1]]

def wrapper(key):
    lib,symbol=key;args,r,guards=SCALARS[key]
    params=[f'{"F" if t=="double" else "I"} a{i}' for i,t in enumerate(args)]
    out='F' if r=='double' else 'I';params.extend((f'{out} *out','S *err'))
    body=[]
    def reject(cond,message):return f'if ({cond}) {{ *err=lt_s("{message}",sizeof("{message}")-1); return false; }}'
    for i,t in enumerate(args):
        if t=='int':body.append(reject(f'a{i}<INT_MIN || a{i}>INT_MAX','native int argument out of range'))
    for cond,message in guards:body.append(reject(cond,message))
    call=symbol+'('+','.join(f'({t})a{i}' for i,t in enumerate(args))+')'
    if r=='double':body.append(f'return lt_f64_checked({call},out,err);')
    else:body.append(f'*out=(I){call};return true;')
    return 'static bool lt_ffi_'+lib+'_'+symbol+'('+','.join(params)+'){'+''.join(body)+'}'
