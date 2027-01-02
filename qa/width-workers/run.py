"""Independent byte-oracle apps, native worker boundary controls, stock parity."""
import argparse, hashlib, json, pathlib, random, struct, subprocess, tempfile
p=argparse.ArgumentParser()
p.add_argument('--portal',type=pathlib.Path,required=True)
p.add_argument('--stock',type=pathlib.Path,required=True)
p.add_argument('--cc',default='gcc')
p.add_argument('--receipt',type=pathlib.Path)
a=p.parse_args(); portal=a.portal.resolve();stock=a.stock.resolve();src=pathlib.Path(__file__).resolve().parent
def run(cmd,want=0):
    z=subprocess.run([str(x) for x in cmd],capture_output=True,timeout=30)
    assert z.returncode==want,(cmd,z.returncode,z.stdout[:500],z.stderr[:1000])
    return z
def sha(b):return hashlib.sha256(b).hexdigest()
def f32(v):return struct.unpack('<f',struct.pack('<f',v))[0]
rng=random.Random(314159)
pixels=[0,65535,0xf800,0x07e0,0x001f]+[rng.randrange(65536) for _ in range(4096)]
def rgb(pixel):
    r=(pixel>>11)&31;g=(pixel>>5)&63;b=pixel&31
    return bytes(((r<<3)|(r>>2),(g<<2)|(g>>4),(b<<3)|(b>>2)))
samples=[-0.0,0.0,0.1,0.3,1.25,-1.25,2**-149,-2**-149,999.99,-1000.1]+[f32(rng.uniform(-999.0,999.0)) for _ in range(2048)]
def calibrated(sample):
    return struct.pack('<fH',f32(f32(f32(sample)*f32(1.125))+f32(-0.125)),65535)
receipt={'compiler':subprocess.check_output([a.cc,'--version'],text=True).splitlines()[0],'native':[],'refused':[],'stock_emit_parity':[]}
with tempfile.TemporaryDirectory(prefix='portal-width-qa-') as d:
    d=pathlib.Path(d)
    fixtures={}
    for name,body in [('raster',struct.pack('<'+'H'*len(pixels),*pixels)),('telemetry',struct.pack('<'+'f'*len(samples),*samples)),('empty',b''),('bad',struct.pack('<3f',0,1001,1)),('overflow',struct.pack('<f',-3.4028234663852886e38))]:
        path=d/(name+'.bin');path.write_bytes(body);fixtures[name]=path
    legacy=d/'legacy.portal'
    legacy.write_text('fn twice(n:i64)->i64{return n*2;} fn echo(n:i64)->result<i64>{return ok<i64>(n);} fn main()->i64{let v:vec<i64>=vec_new<i64>();push(v,21);print_i64(get(parallel_map(v,twice,2),0));let o:vec<i64>=vec_new<i64>();if !is_ok(parallel_try_map(v,echo,2,0,o)){return 1;}return 0;}')
    denied={
      'read_map': 'record R{x:u16;} fn work(s:str)->R{return R(1u16);} fn main()->i64{let v:vec<str>=vec_new<str>();let x:vec<R>=parallel_read_map(v,work,1);return 0;}',
      'mixed_text': 'record R{x:u16;label:str;} fn work(x:R)->u16{return x.x;} fn main()->i64{let v:vec<R>=vec_new<R>();let o:vec<u16>=parallel_map(v,work,1);return 0;}',
      'optional_context': 'fn work(x:i64,c:u16?)->result<u16>{return ok<u16>(1u16);} fn main()->i64{let out:vec<u16>=vec_new<u16>();let r:result<i64>=parallel_try_map(1,work,1,0,out,present<u16>(2u16));return 0;}',
      'effect': 'fn work(x:u16)->u16{print("bad");return x;} fn main()->i64{let v:vec<u16>=vec_new<u16>();let o:vec<u16>=parallel_map(v,work,1);return 0;}',
      'mixed_context': 'fn work(x:u16,s:str)->result<u16>{return ok<u16>(x);} fn main()->i64{let v:vec<u16>=vec_new<u16>();let o:vec<u16>=vec_new<u16>();let r:result<i64>=parallel_try_map(v,work,1,0,o,"no");return 0;}',
    }
    for mode,flags in [('ordinary',[]),('typed',['--callables']),('graph',['--edition','graph-v1'])]:
        capture=lambda source: [*flags,'emit-c',source,'--source-root',source.parent]
        old=run([stock,'compiler',*capture(legacy)]).stdout
        new=run([portal,'compiler',*capture(legacy)]).stdout
        assert old==new;receipt['stock_emit_parity'].append({'mode':mode,'sha256':sha(new)})
        for name in ('raster','telemetry','controls'):
            source=src/(name+'.portal');exe=d/(mode+'-'+name)
            run([portal,'compiler',*flags,'build',source,'--source-root',src,'--cc',a.cc,'-o',exe])
            cases=[]
            if name=='raster':
                expected=b''.join(map(rgb,pixels))
                cases=[([fixtures['raster'],str(w)],0,expected) for w in (1,2,8)]+[([fixtures['empty'],'8'],0,b'')]
            elif name=='telemetry':
                expected=b''.join(calibrated(v) for v in samples)
                cases=[([fixtures['telemetry'],str(w)],0,expected) for w in (1,2,8)]+[([fixtures['empty'],'8'],0,b''),([fixtures['bad'],'8'],2,b'sensor overrange'),([fixtures['overflow'],'8'],2,b'nonfinite f32 result')]
            else:cases=[([],0,b'OK')]
            for args,code,expected in cases:
                z=run([exe,*args],code);assert z.stdout==expected and z.stderr==b'',(mode,name,args,z.stdout[:100],expected[:100],z.stderr)
                receipt['native'].append({'mode':mode,'app':name,'case':[pathlib.Path(x).name for x in args], 'exit':z.returncode,'bytes':len(z.stdout),'sha256':sha(z.stdout)})
        for name,text in denied.items():
            source=d/(name+'.portal');source.write_text(text)
            z=run([portal,'compiler',*flags,'check',source,'--cc',a.cc],1)
            expected=b'forbidden effect' if name=='effect' else b'fixed-width named workers require'
            assert expected in z.stderr,(name,mode,z.stderr)
            receipt['refused'].append({'mode':mode,'case':name,'diagnostic':z.stderr.decode().strip().replace(str(d),'<fixture>')})
    print(f"{len(receipt['native'])} native outcomes; {len(receipt['refused'])} boundary refusals; {len(receipt['stock_emit_parity'])} byte-identical legacy emit-C controls")
if a.receipt:a.receipt.write_text(json.dumps(receipt,indent=2)+'\n')
