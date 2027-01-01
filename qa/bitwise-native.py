"""Cross-edition native bitwise operations, independent Python oracle and CRC32."""
import pathlib,random,subprocess,sys,tempfile,zlib
ROOT=pathlib.Path(__file__).resolve().parents[1]
P=ROOT/'kit/compiler/bundle/bin/portal'
MASK=(1<<64)-1
def signed(x):
 x&=MASK
 return x if x<1<<63 else x-(1<<64)
def run(cmd):
 return subprocess.run(list(map(str,cmd)),capture_output=True,text=True,timeout=120)
def build(src,out,mode,check=False):
 cmd=[sys.executable,'-B',P.resolve().parents[1]/'lib/portal.py','--callables'] if mode=='typed' else [P,'compiler']+(['--edition','graph-v1']if mode=='graph'else [])
 cmd+=['check'if check else'build',src]
 if not check:cmd+=['-o',out]
 return run(cmd)
PROGRAM=r'''
fn seen(log:vec<i64>,v:i64)->i64{push(log,v);return v;}
fn main()->i64{
 let a:i64=value(parse_i64(arg(1)));let b:i64=value(parse_i64(arg(2)));let n:i64=value(parse_i64(arg(3)));
 let log:vec<i64>=vec_new<i64>();
 let now:i64=seen(log,a) ^ seen(log,b);
 if length(log)!=2 || get(log,0)!=a || get(log,1)!=b || now!=(a^b){return 1;}
 if 1<<3+1!=16 || 8>>1>>1!=2 || ~1+3!=1 || 1|2^3&1!=3{return 2;}
 if false && (1<<64)==0{return 3;}
 print_i64(a&b);print(" ");print_i64(a|b);print(" ");print_i64(now);print(" ");
 print_i64(~a);print(" ");print_i64(a<<n);print(" ");print_i64(a>>n);
 return 0;
}
'''
GENERIC=r'''
fn main()->i64{
 let a:result<vec<i64>>=vec_filled<i64>(2,2);
 if !is_ok(a){return 1;}
 if (get(value(a),0)<<2)!=8{return 2;}return 0;
}
'''
def main():
 rng=random.Random(382659)
 edges=[0,1,-1,2,-2,(1<<63)-1,-(1<<63),1<<62,-(1<<62)]
 cases=[(a,b,n)for a in edges for b in edges for n in (0,1,31,63)]
 cases += [(rng.randrange(-(1<<63),1<<63),rng.randrange(-(1<<63),1<<63),rng.randrange(64))for _ in range(256)]
 with tempfile.TemporaryDirectory()as tmp:
  d=pathlib.Path(tmp);p=d/'main.portal';exe=d/'app';crc=d/'crc';f=d/'input'
  for mode in ('ordinary','graph','typed'):
   p.write_text(PROGRAM);r=build(p,exe,mode);assert r.returncode==0,(mode,r.stderr)
   for a,b,n in cases:
    expect=[a&b,a|b,a^b,~a,signed(a<<n),a>>n]
    r=run([exe,a,b,n]);assert r.returncode==0 and list(map(int,r.stdout.split()))==expect,(mode,a,b,n,r)
   for shift in (-1,64,9223372036854775807,-9223372036854775808):
    r=run([exe,1,1,shift]);assert r.returncode!=0 and 'shift count outside 0..63' in r.stderr,(mode,shift,r)
   p.write_text('fn main()->i64{return 1 >> value(parse_i64(arg(1)));}')
   r=build(p,exe,mode);assert r.returncode==0,(mode,r.stderr)
   for shift in (-1,64):
    r=run([exe,shift]);assert r.returncode!=0 and 'shift count outside 0..63'in r.stderr
   for op in ('&','|','^','<<','>>'):
    for exp in ('true'+op+'1','1'+op+'1.5'):
     p.write_text('fn main()->i64{return '+exp+';}')
     r=build(p,exe,mode,True);assert r.returncode!=0 and 'expected i64'in r.stderr,(mode,exp,r)
   for exp in ('~true','~1.5','1 < < 2','1 > > 2','1 <<'):
    p.write_text('fn main()->i64{return '+exp+';}')
    r=build(p,exe,mode,True);assert r.returncode!=0,(mode,exp,r)
   p.write_text(GENERIC);r=build(p,exe,mode);assert r.returncode==0,(mode,r.stderr)
   assert run([exe]).returncode==0
   r=build(ROOT/'examples/crc32/main.portal',crc,mode);assert r.returncode==0,(mode,r.stderr)
   for payload in (b'',b'123456789',bytes(range(256)),b'\x00'*65537,*[rng.randbytes(n)for n in (31,4097,65535,65536,65537,400003)]):
    f.write_bytes(payload);r=run([crc,f]);assert r.returncode==0 and int(r.stdout)==zlib.crc32(payload),(mode,len(payload),r)
   print(mode,len(cases),'signed native oracle vectors, 21 invalid controls, nested generic parsing and 10 actual CRC32 files')
  p.write_text(PROGRAM)
  r=run([P,'compiler','emit-c',p,'-o',d/'ubsan.c']);assert r.returncode==0,r.stderr
  c=d/'san.c';c.write_text(r.stdout if r.stdout else (d/'ubsan.c').read_text())
  r=run(['gcc','-std=c11','-D_GNU_SOURCE','-O2','-fsanitize=undefined','-fno-sanitize-recover=undefined','-I',P.resolve().parents[1]/'lib',c,'-o',exe]);assert r.returncode==0,r.stderr
  for a,b,n in cases[:324]:
   r=run([exe,a,b,n]);assert r.returncode==0 and not r.stderr,(a,b,n,r)
  print('UBSan: 324 edge vectors passed')
if __name__=='__main__':main()
