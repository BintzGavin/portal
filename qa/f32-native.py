"""Native binary32 boundaries and exact-rational signal oracle, stdlib only."""
import argparse,hashlib,math,pathlib,random,struct,subprocess,sys,tempfile,json
from fractions import Fraction
from decimal import Decimal,localcontext
ROOT=pathlib.Path(__file__).resolve().parents[1]
CONTROL='fn show(x:f32)->i64 {print(f32_text(x));return 0;}\nfn main()->i64{\n let op:str=arg(1);\n if eq(op,"exact64")||eq(op,"round64"){\n  let r:result<f64>=parse_f64(arg(2));if !is_ok(r){return 2;}\n  var f:result<f32>=f64_to_f32(value(r));\n  if eq(op,"round64"){f=round_f64_to_f32(value(r));}\n  if !is_ok(f){return 3;}return show(value(f));\n }\n if eq(op,"fromi64"){\n  let r:result<i64>=parse_i64(arg(2));if !is_ok(r){return 2;}\n  let y:result<f32>=i64_to_f32(value(r));if !is_ok(y){return 3;}return show(value(y));\n }\n if eq(op,"fromu64"){\n  let r:result<u64>=parse_u64(arg(2));if !is_ok(r){return 2;}\n  let y:result<f32>=try_f32_from_u64(value(r));if !is_ok(y){return 3;}return show(value(y));\n }\n let ra:result<f32>=parse_f32(arg(2));if !is_ok(ra){return 2;}\n let a:f32=value(ra);\n if eq(op,"parse"){return show(a);}\n if eq(op,"neg"){return show(-a);}\n if eq(op,"sign"){if f32_signbit(a){print("1");}else{print("0");}return 0;}\n if eq(op,"widen"){print(f64_text(value(f32_to_f64(a))));return 0;}\n if eq(op,"toi64"){let r:result<i64>=f32_to_i64(a);if !is_ok(r){return 3;}print_i64(value(r));return 0;}\n if eq(op,"tou64"){let r:result<u64>=try_u64_from_f32(a);if !is_ok(r){return 3;}print(u64_text(value(r)));return 0;}\n if eq(op,"toi8"){let r:result<i8>=try_i8_from_f32(a);if !is_ok(r){return 3;}print(i8_text(value(r)));return 0;}\n if eq(op,"tou8"){let r:result<u8>=try_u8_from_f32(a);if !is_ok(r){return 3;}print(u8_text(value(r)));return 0;}\n let rb:result<f32>=parse_f32(arg(3));if !is_ok(rb){return 2;}\n let b:f32=value(rb);\n if eq(op,"add"){return show(a+b);}\n if eq(op,"sub"){return show(a-b);}\n if eq(op,"mul"){return show(a*b);}\n if eq(op,"div"){return show(a/b);}\n if eq(op,"compare"){if a==b{print("eq");}else if a<b{print("lt");}else{print("gt");}return 0;}\n var r:result<f32>=err<f32>("bad op");\n if eq(op,"tryadd"){r=try_f32_add(a,b);}\n if eq(op,"trysub"){r=try_f32_sub(a,b);}\n if eq(op,"trymul"){r=try_f32_mul(a,b);}\n if eq(op,"trydiv"){r=try_f32_div(a,b);}\n if !is_ok(r){return 3;}return show(value(r));\n}\n'
def bits(x):return struct.unpack('>I',struct.pack('>f',float(x)))[0]
def value(i):return struct.unpack('>f',struct.pack('>I',i))[0]
def q(x):return Fraction.from_float(x)
MAX=0x7f7fffff
OVERFLOW=Fraction((1<<128)-(1<<103))
def nearest(exact,negzero=False):
    """Independent checker: use approximate rounding only to find neighbors;
    select nearest from exact rational distances and even low bit on ties."""
    if exact==0:return 0x80000000 if negzero else 0
    sign=0x80000000 if exact<0 else 0;mag=abs(exact)
    if mag>=OVERFLOW:return None
    try:center=min(MAX,bits(float(mag)))
    except OverflowError:center=MAX
    candidates=range(max(0,center-2),min(MAX,center+2)+1)
    chosen=min(candidates,key=lambda i:(abs(q(value(i))-mag),i&1))
    return chosen|sign
def arithmetic(op,a,b):
    if op=='div' and b==0:return None
    if op=='add':exact=q(a)+q(b);host=a+b
    elif op=='sub':exact=q(a)-q(b);host=a-b
    elif op=='mul':exact=q(a)*q(b);host=a*b
    else:exact=q(a)/q(b);host=a/b
    return nearest(exact,math.copysign(1.0,host)<0)
def run(argv,rc=0):
    r=subprocess.run(list(map(str,argv)),capture_output=True,timeout=90)
    assert r.returncode==rc,(r.args,r.returncode,r.stdout[-300:],r.stderr[-300:])
    assert b'runtime error:' not in r.stderr,(r.args,r.stderr)
    return r.stdout
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--portal',type=pathlib.Path,default=ROOT/'kit/compiler/bundle/bin/portal')
    ap.add_argument('--cc',default='gcc');ap.add_argument('--rows',type=int,default=2503)
    ap.add_argument('--sanitizer',action='store_true');ap.add_argument('--report',type=pathlib.Path)
    a=ap.parse_args();p=a.portal.resolve();lib=p.parents[1]/'lib'
    if a.rows<1:ap.error('--rows must be positive')
    with tempfile.TemporaryDirectory(prefix='portal-f32-') as tmp:
        d=pathlib.Path(tmp);src=d/'control.portal';src.write_text(CONTROL)
        with localcontext() as ctx:
            ctx.prec=256;half=Decimal(2)**-150;mid=Decimal(1)+Decimal(2)**-24
            literals=[('0',0),('-0',0x80000000),('1',0x3f800000),(format(mid,'f'),0x3f800000),
                (format(mid+Decimal('1e-80'),'f'),0x3f800001),(format(mid-Decimal('1e-80'),'f'),0x3f800000),
                (format(half,'f'),0),(format(half+Decimal('1e-200'),'f'),1),(str(int(OVERFLOW)-1),MAX),
                ('1e-999999999999999999999999999999999999999',0),('-1e-5000',0x80000000)]
        lf=d/'literal.portal';lf.write_text('fn main()->i64{'+''.join(f'print(f32_text({s}f32));print("\\n");' for s,b in literals)+'return 0;}')
        rng=random.Random(872632);samples=[value(nearest(q((rng.random()-.5)*2000))) for _ in range(a.rows)]
        data=d/'sensor.txt';data.write_text(''.join(repr(x)+'\n' for x in samples));expected=[];cal=[]
        for x in samples:
            v=value(arithmetic('mul',x,1.03125));cal.append(value(arithmetic('add',v,-0.0625)))
        for i,v in enumerate(cal):
            start=max(0,i-3);total=0.0
            for x in cal[start:i+1]:total=value(arithmetic('add',total,x))
            mean=arithmetic('div',total,float(i-start+1));expected.append((bits(v),mean))
        extras=[]
        x=d/'conversion-matrix.portal';x.write_text('fn main()->i64{\n if value(try_f32_from_i8(-128i8))!=-128f32 || value(try_f32_from_u8(255u8))!=255f32{return 1;}\n if value(try_f32_from_i16(-32768i16))!=-32768f32 || value(try_f32_from_u16(65535u16))!=65535f32{return 2;}\n if value(try_f32_from_i32(-2147483648i32))!=-2147483648f32 || is_ok(try_f32_from_i32(2147483647i32)){return 3;}\n if value(try_f32_from_u32(2147483648u32))!=2147483648f32 || is_ok(try_f32_from_u32(4294967295u32)){return 4;}\n if value(try_i8_from_f32(-128f32))!=-128i8 || is_ok(try_i8_from_f32(-129f32)){return 5;}\n if value(try_u8_from_f32(255f32))!=255u8 || is_ok(try_u8_from_f32(256f32)){return 6;}\n if value(try_i16_from_f32(-32768f32))!=-32768i16 || is_ok(try_i16_from_f32(32768f32)){return 7;}\n if value(try_u16_from_f32(65535f32))!=65535u16 || is_ok(try_u16_from_f32(65536f32)){return 8;}\n if value(try_i32_from_f32(-2147483648f32))!=-2147483648i32 || is_ok(try_i32_from_f32(2147483648f32)){return 9;}\n if value(try_u32_from_f32(2147483648f32))!=2147483648u32 || is_ok(try_u32_from_f32(4294967296f32)){return 10;}\n return 0;\n}\n');extras.append((x,b''))
        x=d/'no-fma.portal';x.write_text('fn main()->i64{let x:f32=1.00000011920928955078125f32;let y:f32=0.999999940395355224609375f32;let z:f32=x*y-1f32;print(f32_text(z));return 0;}');extras.append((x,b'0'))
        x=d/'ownership.portal';x.write_text('record Reading{value:f32;label:str;}\nfn make(x:f32)->result<Reading>{\n arena{let r:Reading=Reading(x,concat("sample","!"));return ok<Reading>(r);}\n}\nfn main()->i64{\n let r:Reading=value(make(-0f32));let m:map<Reading>=map_new<Reading>();map_store(m,"x",r);\n let x:Reading=value(map_find(m,"x"));\n let v:vec<Reading>=vec_new<Reading>();push(v,x);let y:Reading=value(try_get(v,0));\n if !f32_signbit(y.value)||!eq(y.label,"sample!"){return 1;}\n print(f32_text(y.value));return 0;\n}\n');extras.append((x,b'-0'))
        modes=[('ordinary',[p,'compiler'],None),('graph',[p,'compiler','--edition','graph-v1'],None),('typed',[sys.executable,'-B',lib/'portal.py','--callables'],None)]
        if a.sanitizer:modes.append(('ubsan',[p,'compiler'],['-fsanitize=undefined,float-cast-overflow,float-divide-by-zero','-fno-sanitize-recover=all']))
        results=[]
        for name,cmd,flags in modes:
            ctl=d/f'ctl-{name}';lit=d/f'lit-{name}';sig=d/f'signal-{name}'
            for source,out in [(src,ctl),(lf,lit),(ROOT/'examples/vibration-signal/main.portal',sig)]:
                if flags:
                    c=out.with_suffix('.c');c.write_bytes(run([*cmd,'emit-c',source]))
                    run([a.cc,'-std=c11','-O2','-I',lib,*flags,c,'-o',out])
                else:run([*cmd,'build',source,'--cc',a.cc,'-o',out])
            if not flags:
                for j,(source,want) in enumerate(extras):
                    out=d/f'extra-{name}-{j}';run([*cmd,'build',source,'--cc',a.cc,'-o',out]);assert run([out])==want
            assert [bits(float(x)) for x in run([lit]).splitlines()]==[b for s,b in literals]
            n=0
            def check(op,x,y=None,expected=None,rc=0,binary=True):
                nonlocal n
                got=run([ctl,op,str(x),*([str(y)] if y is not None else [])],rc);n+=1
                if rc==0:
                    assert (bits(float(got)) if binary else got.decode())==(expected if binary else str(expected)),(op,x,y,got,expected)
            for s,b in literals:check('parse',s,expected=b)
            for bad in ('nan','inf','+1','01','1.','1e',str(int(OVERFLOW))):check('parse',bad,rc=2)
            raw=[0,0x80000000,1,0x80000001,0x007fffff,0x00800000,0x3f800000,0xbf800000,MAX,MAX|0x80000000,0x4b800000,0x4b800001,0x5f000000,0x5f800000]
            raw += [i for i in (rng.getrandbits(32) for _ in range(35)) if (i>>23)&255!=255]
            for b in raw:
                x=value(b);text=repr(x)
                check('parse',text,expected=b);check('neg',text,expected=b^0x80000000);check('sign',text,expected=b>>31,binary=False)
                assert struct.pack('>d',float(run([ctl,'widen',text])))==struct.pack('>d',x);n+=1
                for op,lo,hi in [('toi64',-(1<<63),(1<<63)-1),('tou64',0,(1<<64)-1),('toi8',-128,127),('tou8',0,255)]:
                    valid=lo<=x<=hi and x==int(x)
                    check(op,text,expected=int(x) if valid else None,rc=0 if valid else 3,binary=False)
                check('exact64',text,expected=b)
            for op,nums in [('fromi64',[-(1<<63),-(1<<63)+1,-16777217,-16777216,0,16777216,16777217,(1<<63)-1]),('fromu64',[0,16777216,16777217,1<<32,1<<63,(1<<64)-1])]:
                for x in nums:
                    want=nearest(Fraction(x));exact=q(value(want))==x
                    check(op,x,expected=want,rc=0 if exact else 3)
            for x in (0.1,-0.1,1e-100,-1e-100,1.0000000596046448,3.4028235e38,3.4028236e38):
                want=nearest(q(x),math.copysign(1.,x)<0)
                check('round64',repr(x),expected=want,rc=0 if want is not None else 3)
                check('exact64',repr(x),expected=want,rc=0 if want is not None and q(value(want))==q(x) else 3)
            for ba,bb in list(zip(raw,raw[::-1]))+[(0,0),(0x80000000,0x80000000),(MAX,MAX),(1,0x3f000000),(0x80000001,0x3f000000),(0x3f800000,0)]:
                x,y=value(ba),value(bb);tx,ty=repr(x),repr(y)
                for op in ('add','sub','mul','div'):
                    expect=arithmetic(op,x,y)
                    check(op,tx,ty,expected=expect,rc=0 if expect is not None else 1)
                    check('try'+op,tx,ty,expected=expect,rc=0 if expect is not None else 3)
            got=[tuple(bits(float(t)) for t in line.split()) for line in run([sig,data]).splitlines()]
            assert got==expected
            results.append({'mode':name,'controls':n,'literal_edges':len(literals),'signal_rows':len(expected),'oracle_sha256':hashlib.sha256(b''.join(struct.pack('>II',*v) for v in expected)).hexdigest()})
            print(name,n,'native controls;',len(literals),'literal edges;',len(expected),'signal rows exact',flush=True)
        if a.report:a.report.write_text(json.dumps(results,indent=2)+'\n')
if __name__=='__main__':main()
