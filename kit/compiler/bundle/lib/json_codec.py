"""Typed JSON operations on fully resolved Portal types, no source reflection."""
from pathlib import Path
import json
import presence
import frozen_arrays as arrays
import array_commit
import fixed_widths as fw

OPS=frozenset(('json_decode','json_encode','json_append','json_encode_array'))
BASE=frozenset(('i64','bool','f64','str'))
ARRAY=frozenset(('json_append','json_encode_array'))
READ=frozenset(('json_decode','json_append'))

def signature(op,t):
    vector='vec<'+t+'>'
    return {'json_decode':(('str',),t),'json_append':(('str',vector),'i64'),
            'json_encode':((t,),'str'),'json_encode_array':((vector,),'str')}[op]

def schema(em,t,Error):
    # Bound both the schema expansion and native call stack. Record fields
    # already obey the frontend's acyclic declaration rules.
    pending=[(t,0)]
    count=0
    while pending:
        item,depth=pending.pop()
        count+=1
        if depth>64 or count>1024:raise Error('JSON schema exceeds 64 levels or 1024 expanded values')
        if arrays.is_array(item):
            e=arrays.inner(item)
            em.array_ops.add(('codec',e))
            pending.append((e,depth+1));continue
        if presence.optional(item):
            pending.append((presence.inner(item),depth));continue
        if item in getattr(em,'payload_enums',{}):raise Error('payload enum JSON codec is not supported')
        if item in BASE or item=='f32' or item in fw.WIDTHS or item in em.enums:continue
        if item not in em.records or item in em.native_records or item.startswith('__pc_sig_'):
            raise Error('JSON requires integer scalar, f32, f64, bool, str, enum or plain record, got '+item)
        if depth==64:raise Error('JSON schema exceeds 64 record levels')
        pending.extend((child,depth+1) for child in em.records[item].values())

def lower(em,op,t,args,Error):
    if fw.contains_numeric(t,em.records,("f32",)):em.f32_used=True
    if fw.contains_numeric(t,em.records,fw.WIDTHS):em.width_used=True
    schema(em,t,Error)
    params,out=signature(op,t)
    if len(params)!=len(args):raise Error(op+' expects '+str(len(params))+' argument(s)')
    terms=[];pre=[]
    for expr,expected in zip(args,params):
        em.typecheck(expected,False)
        typ,term,before=em.materialize(em.expr(expr))
        presence.need(typ,expected,op,Error)
        pre+=before;terms.append(term)
    rt='result<'+out+'>'
    em.typecheck(rt,False)
    em.jdoc_used=em.service_used=True
    em.json_ops.add((op,t))
    return rt,symbol(op,t)+'('+','.join(terms)+')',pre

def symbol(op,t):
    # Encode the operation boundary. encode<array_T> and encode_array<T>
    # must remain distinct even when the type names contain underscores.
    return 'tj_call_'+str(len(op))+'_'+op+'_'+t

def declaration(op,t,types):
    params,out=signature(op,t)
    args=', '.join(types[k]+' '+v for k,v in zip(params,('x','dest')))
    return types['result<'+out+'>']+' '+symbol(op,t)+'('+args+')'

def header(em,types):
    return '\n'.join(declaration(op,t,types)+';' for op,t in sorted(em.json_ops))

def literal(s):
    return 'lt_s('+json.dumps(s)+','+str(len(s.encode()))+')'

def decoder(em,t,ct,types):
    yield f'static bool tj_get_{t}(TJ *j,{ct} *out){{'
    if t=='f32':
        yield 'S s,err;return (jd_number(&j->p,&s)&&lt_parse_f32(s,out,&err))||tj_bad(j,"expected finite f32");}'
        return
    if t in fw.WIDTHS:
        bits=t[1:];signed=t[0]=='i';tmp='int64_t' if signed else 'uint64_t'
        parse=f'lt_width_parse_signed(s,INT{bits}_MIN,INT{bits}_MAX,&v)' if signed else f'lt_width_parse_unsigned(s,UINT{bits}_MAX,&v)'
        yield f'S s;{tmp} v=0;if(!jd_number(&j->p,&s)||!{parse})return tj_bad(j,"expected {t} integer");*out=({ct})v;return true;}}'
        return
    if arrays.is_array(t):
        yield from arrays.decoder(t,types,freezing=('freeze',arrays.inner(t)) in em.array_ops)
        return
    if presence.optional(t):
        yield f'S word;*out=({ct}){{0}};if(jd_word(&j->p,"null",&word)){{out->m___g_state=1;return true;}}'
        yield f'out->m___g_state=2;return tj_get_{presence.inner(t)}(j,&out->m___g_payload);}}'
        return
    if t in em.enums:
        yield 'S v;if(!tj_get_str(j,&v))return false;'
        for name in em.enums[t]:
            yield f'if(lt_eq(v,{literal(name)})){{*out={em.enum_values[t+"::"+name][1]};return true;}}'
        yield 'return tj_bad(j,"unknown enum variant");}'
        return
    fields=em.records[t]
    yield f'bool seen[{max(1,len(fields))}]={{0}};JDParser *p=&j->p;'
    yield """if(!jd_take(p,'{'))return tj_bad(j,"expected object");
 jd_ws(p);
 if(!jd_take(p,'}'))for(;;){
  S key;if(!tj_get_str(j,&key))return false;
  jd_ws(p);if(!jd_take(p,':'))return tj_bad(j,"expected colon");jd_ws(p);"""
    for i,(name,ty) in enumerate(fields.items()):
        yield ('else ' if i else '')+f'if(lt_eq(key,{literal(name)})){{'
        yield f'j->path[j->depth++]="{name}";if(seen[{i}])return tj_bad(j,"duplicate field");seen[{i}]=true;'
        yield f'if(!tj_get_{ty}(j,&out->m_{name}))return false; j->depth--;}}'
    yield ('else ' if fields else '')+'return tj_bad(j,"unknown field");'
    yield """jd_ws(p);if(jd_take(p,'}'))break;
  if(!jd_take(p,','))return tj_bad(j,"expected comma or end of object");
  jd_ws(p);
 }"""
    for i,name in enumerate(fields):
        if presence.optional(fields[name]):
            yield f'if(!seen[{i}])out->m_{name}=({"R_"+fields[name]}){{0}};'
            continue
        yield f'if(!seen[{i}]){{j->path[j->depth++]="{name}";return tj_bad(j,"missing field");}}'
    yield 'return true;}'

def encoder(em,t,ct,types):
    yield f'static bool tj_put_{t}(LB *b,const {ct} *in){{'
    if t=='f32':
        yield 'if(!isfinite(*in))return false;S text=lt_f32_text(*in);return lt_decimal_lexeme(text)&&jd_append(b,text);}'
        return
    if t in fw.WIDTHS:
        if t[0]=='i':
            yield 'char z[20];return jd_append(b,lt_decimal_span(z,(I)*in));}'
        else:
            yield "char z[20],*p=z+sizeof z;uint64_t v=*in;do{*--p=(char)('0'+v%10);v/=10;}while(v);return jd_append(b,lt_s(p,(size_t)(z+sizeof z-p)));}"
        return
    if arrays.is_array(t):
        yield from arrays.encoder(t,types)
        return
    if presence.optional(t):
        yield 'if(in->m___g_state==1)return jd_append(b,lt_s("null",4));'
        yield f'return in->m___g_state==2&&tj_put_{presence.inner(t)}(b,&in->m___g_payload);}}'
        return
    if t in em.enums:
        yield 'switch(*in){'
        for name in em.enums[t]:
            yield f'case {em.enum_values[t+"::"+name][1]}:return jd_append(b,{literal(json.dumps(name))});'
        yield 'default:return false;}}'
        return
    yield "if(!jd_char(b,'{'))return false;"
    if any(presence.optional(x) for x in em.records[t].values()):
        yield 'bool comma=false;'
        for name,ty in em.records[t].items():
            if presence.optional(ty):yield f'if(in->m_{name}.m___g_state!=0){{'
            label=literal(json.dumps(name)+':')
            yield "if(comma&&!jd_char(b,','))return false;comma=true;"
            yield f'if(!jd_append(b,{label})||!tj_put_{ty}(b,&in->m_{name}))return false;'
            if presence.optional(ty):yield '}'
        yield "return jd_char(b,'}');}"
        return
    for i,(name,ty) in enumerate(em.records[t].items()):
        label=literal((',' if i else '')+json.dumps(name)+':')
        yield f'if(!jd_append(b,{label})||!tj_put_{ty}(b,&in->m_{name}))return false;'
    yield "return jd_char(b,'}');}"

def strings(em,t,path):
    if t=='str':yield path
    for key,child in em.records.get(t,{}).items():
        yield from strings(em,child,path+'.m_'+key)

def wrapper(em,op,t,types,partition):
    ret=types['result<'+signature(op,t)[1]+'>']
    yield ('' if partition else 'static ')+declaration(op,t,types)+'{'
    yield f'{ret} r={{0}};Region tmp;lt_arena_begin(&tmp);'
    if op in READ:
        yield 'TJ j={0};if(!tj_start(&j,x))goto fail;'
        if op=='json_decode':
            yield f'if(!tj_get_{t}(&j,&r.value)||!tj_end(&j))goto fail;'
            yield from array_commit.publish(em,t,'r.value')
        else:
            yield types[t]+' *items=NULL;'
            yield """size_t n=0,cap=0;
 if(!jd_take(&j.p,'[')){tj_bad(&j,"expected array");goto fail;}
 jd_ws(&j.p);
 if(!jd_take(&j.p,']'))for(;;){
  j.indexed=true;j.item=n;
  if(n==JD_MAX_NODES || n>=67108864u/sizeof(*items)){tj_bad(&j,"array limit exceeded");goto fail;}
  if(n==cap){
   cap=cap?cap*2:8;
   if(cap>67108864u/sizeof(*items))cap=67108864u/sizeof(*items);
   items=lt_resize(items,cap,sizeof(*items));
  }"""
            yield f'if(!tj_get_{t}(&j,&items[n]))goto fail;'
            yield """n++;jd_ws(&j.p);if(jd_take(&j.p,']'))break;
  if(!jd_take(&j.p,',')){tj_bad(&j,"expected comma or end of array");goto fail;}
  jd_ws(&j.p);
 }
 j.indexed=false;
 if(!tj_end(&j))goto fail;"""
            yield f'for(size_t k=0;k<n;k++)lt_vec_push_{t}(dest,items[k]);r.value=(I)n;'
        yield 'r.ok=true;lt_arena_end(&tmp);return r;'
        yield f'fail:r=({ret}){{.error=tj_error(&j,tmp.parent)}};'
    else:
        yield 'LB b={.owner=lt_region};'
        if op=='json_encode':yield f'bool good=tj_put_{t}(&b,&x);'
        else:
            yield """bool good=x->n<=JD_MAX_NODES&&jd_char(&b,'[');
 for(size_t i=0;i<x->n&&good;i++){"""
            yield f"good=(!i||jd_char(&b,','))&&tj_put_{t}(&b,&x->p[i]);"
            yield "}good=good&&jd_char(&b,']');"
        yield 'if(good){r.ok=true;r.value=lt_copy_in(tmp.parent,lt_buffer_view(&b));}'
        if presence.optional(t):
            yield 'else r.error='+literal('missing value outside object or JSON encoding error')+';'
        else:yield 'else r.error='+literal('JSON output limit, invalid UTF-8 or unsupported value')+';'
    yield 'lt_arena_end(&tmp);return r;}'

def runtime(em,types,partition):
    template=Path(__file__).with_name('json_codec_runtime.h').read_text()
    if any(op=='codec' for op,t in em.array_ops):
        template=arrays.index_paths(template)
    plans=array_commit.needed(em)
    if plans:template=array_commit.with_pool(template)
    lines=[template]
    if any(op=='json_decode' and array_commit.has_array(em,t) for op,t in em.json_ops):
        lines.append(array_commit.TRANSFER)
    done=set()
    def generate(t,read):
        if t in BASE or (t,read) in done:return
        for child in em.records.get(t,{}).values():generate(child,read)
        if arrays.is_array(t):generate(arrays.inner(t),read)
        if read and t in plans:
            lines.append(array_commit.decoder(em,t,types))
        else:lines.extend((decoder if read else encoder)(em,t,types[t],types))
        done.add((t,read))
    for op,t in sorted(em.json_ops):
        generate(t,op in READ)
        lines.extend(wrapper(em,op,t,types,partition))
    return '\n'.join(lines)+'\n'
