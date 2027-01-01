"""Radix and separator semantics plus a real binary file header oracle."""
import pathlib,random,subprocess,sys,tempfile,json,zlib,struct
ROOT=pathlib.Path(__file__).resolve().parents[1]
P=ROOT/'kit/compiler/bundle/bin/portal'
def run(args):return subprocess.run(list(map(str,args)),capture_output=True,text=True,timeout=120)
def build(src,out,mode,check=False):
 cmd=[sys.executable,'-B',P.resolve().parents[1]/'lib/portal.py','--callables']if mode=='typed'else[P,'compiler']+(['--edition','graph-v1']if mode=='graph'else[])
 cmd+=['check'if check else'build',src]
 if not check:cmd+=['-o',out]
 return run(cmd)
def decorated(n,base,sep,upper):
 sign='-'if n<0 else'';n=abs(n)
 prefix,digits={2:('0b',format(n,'b')),8:('0o',format(n,'o')),10:('',str(n)),16:('0x',format(n,'x'))}[base]
 if upper:prefix=prefix.upper();digits=digits.upper()
 if sep:digits='_'.join(digits[i:i+sep]for i in range(0,len(digits),sep))
 return sign+prefix+digits
BAD=['0x','0b','0o','0xg','0b2','0o8','0X1G','0x_1','0b1__1','0o7_','1__2','1_','0_','0x8000000000000000','-0x8000000000000001','0b1'+'0'*64,'0o1000000000000000000000','0x'+'f'*1000,'9'*5000,'1_2.3','1.2_3','0x1.2']
# Last octal overflow must be strictly >max, including octal representation
# of the signed-minimum magnitude without unary minus.
def chunk(kind,data):return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data))
SIGNATURE=b'\x89PNG\r\n\x1a\n'
def header(w,h,depth,color,compression=0,filtermethod=0,interlace=0):
 return SIGNATURE+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,depth,color,compression,filtermethod,interlace))
def image(w,h,color):
 channels={0:1,2:3,4:2,6:4}[color]
 payload=b''.join(b'\0'+bytes((i+y)%256 for i in range(w*channels))for y in range(h))
 return header(w,h,8,color)+chunk(b'IDAT',zlib.compress(payload))+chunk(b'IEND',b'')
def main():
 rng=random.Random(458192)
 values=[0,1,-1,127,256,-256,(1<<63)-1,-(1<<63)]+[rng.randrange(-(1<<63),1<<63)for _ in range(80)]
 variants=[(decorated(n,b,rng.choice((0,3,4)),rng.choice((True,False))),n)for n in values for b in(2,8,10,16)]
 variants += [('00000_0001',1),('0x'+'0'*300+'1',1),('1_0_0',100),('0b0',0),('0o0',0)]
 good=[]
 for w,h in ((1,1),(7,13),(32,16)):
  for c in (0,2,4,6):good.append((image(w,h,c),dict(width=w,height=h,depth=8,color=c,interlace=0)))
 # Header-only inspections for legal boundary dimensions and packed depths.
 for color,depths in ((0,(1,2,4,16)),(2,(16,)),(3,(1,2,4,8)),(4,(16,)),(6,(16,))):
  for depth in depths:good.append((header(2**31-1,33,depth,color,interlace=1),dict(width=2**31-1,height=33,depth=depth,color=color,interlace=1)))
 h=header(2,3,8,6);bad=[b'',h[:32],b'bad'+h[3:],h[:8]+chunk(b'IDAT',h[16:29]),h[:8]+chunk(b'IHDR',h[16:28]),h[:-1]+bytes([h[-1]^1]),header(0,2,8,6),header(2,2**31,8,6),header(2,2,4,6),header(2,2,16,3),header(2,2,8,5),header(2,2,8,6,compression=1),header(2,2,8,6,filtermethod=1),header(2,2,8,6,interlace=2)]
 with tempfile.TemporaryDirectory()as tmp:
  d=pathlib.Path(tmp);src=d/'lit.portal';exe=d/'app';f=d/'file.png'
  for mode in ('ordinary','graph','typed'):
   src.write_text('fn main()->i64{\n'+''.join(f'if ({x})!=({n}){{return 1;}}\n' for x,n in variants)+'if 123.5+0.5!=124.0{return 2;}print("ok");return 0;}')
   r=build(src,exe,mode);assert r.returncode==0,(mode,r.stderr)
   r=run([exe]);assert r.returncode==0 and r.stdout=='ok',(mode,r)
   for text in BAD:
    src.write_text('fn main()->i64{return '+text+';}')
    r=build(src,exe,mode,True);assert r.returncode!=0,(mode,text[:80],r)
    assert 'Traceback' not in r.stderr,(mode,text[:80],r.stderr)
   r=build(ROOT/'examples/png-header/main.portal',exe,mode);assert r.returncode==0,(mode,r.stderr)
   for data,expect in good:
    f.write_bytes(data);r=run([exe,f]);assert r.returncode==0 and json.loads(r.stdout)==expect,(mode,expect,r)
   for data in bad:
    f.write_bytes(data);r=run([exe,f]);assert r.returncode!=0 and not r.stdout,(mode,r)
   print(mode,len(variants),'literal oracle comparisons;',len(BAD),'malformed/overflow controls;',len(good),'PNG header cases and',len(bad),'negative fixtures')
if __name__=='__main__':main()
