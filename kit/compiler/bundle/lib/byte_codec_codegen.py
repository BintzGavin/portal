"""Fixed byte codec calls, resolved only when not shadowed by local source."""
from pathlib import Path
import source_locations as hints

OPS={'base64_encode':'str','base64_decode':'result<str>',
     'hex_encode':'str','hex_decode':'result<str>'}
QUALIFIED={'__m_intrinsic_'+name:name for name in OPS}
PARAMS=('str',)

def resolve(name,local):
    if name in OPS and name not in local:return '__m_intrinsic_'+name

def lower(em,name,args,types,error):
    op=QUALIFIED.get(name,name);result=OPS[op]
    if len(args)!=1:raise hints.call_arity(error(op+': wrong argument count'),name,PARAMS,result,len(args))
    t,v,pre=em.materialize(em.expr(args[0]))
    hints.argument_need(em,t,'str',name,0,PARAMS,result)
    em.byte_codec_used=True
    if op=="hex_decode":em.hex_decode_used=True
    if result=='str':return result,f'lt_codec_{op}({v})',pre
    em.typecheck(result,False);r=em.fresh()
    return result,r,pre+[f'{types[result]} {r}={{0}};',
        f'{r}.ok=lt_codec_{op}({v},&{r}.value,&{r}.error);']

def runtime(hex_decode=False):
    source=Path(__file__).with_name('byte_codec_runtime.h').read_text()
    if not hex_decode:return source
    before,marker,_=source.partition('static bool lt_codec_hex_decode(')
    if not marker:raise ValueError('missing scalar hex decoder anchor')
    return before+Path(__file__).with_name('hex_decode_runtime.h').read_text()
