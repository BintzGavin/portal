"""Native fixed-width arithmetic, conversion, parsing and range oracle."""
import argparse,pathlib,random,subprocess,sys,tempfile
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("portal",type=pathlib.Path)
parser.add_argument("--cc",default="gcc")
parser.add_argument("--mode",choices=["ordinary","graph","typed","ubsan"],default="ordinary")
parser.add_argument("--baseline",type=pathlib.Path,help="optional previous launcher for exact legacy C comparison")
args=parser.parse_args()
P=args.portal.resolve()
work=tempfile.TemporaryDirectory(prefix="portal-width-oracle-")
D=pathlib.Path(work.name)
C=args.cc
B=args.baseline.resolve() if args.baseline else None
types=('u8','u16','u32','u64','i8','i16','i32')
def limits(t):
 bits=int(t[1:]);return (-(1<<(bits-1)),(1<<(bits-1))-1) if t[0]=='i' else (0,(1<<bits)-1)
def wrap(x,t):
 bits=int(t[1:]);x&=(1<<bits)-1;return x-(1<<bits) if t[0]=='i' and x>(1<<(bits-1))-1 else x
def run(argv,check=True):
 r=subprocess.run(list(map(str,argv)),capture_output=True)
 if check:assert r.returncode==0,(r.args,r.stderr)
 return r
def build(cmd,src,dst,cc):run([*cmd,'build',src,'--cc',cc,'-o',dst])
ops={'sum':('+',lambda a,b:a+b),'sub':('-',lambda a,b:a-b),'mul':('*',lambda a,b:a*b),'div':('/',lambda a,b:abs(a)//abs(b)*(-1 if (a<0)!=(b<0) else 1)),'and':('&',lambda a,b:a&b),'or':('|',lambda a,b:a|b),'xor':('^',lambda a,b:a^b),'shl':('<<',lambda a,b:a<<b),'shr':('>>',lambda a,b:a>>b)}
ops['mod']=('%',lambda a,b:a-ops['div'][1](a,b)*b)
s='fn main()->i64{\n'
for t in types:
 s+=f'''if eq(arg(1),"{t}"){{
 let ra:result<{t}>=parse_{t}(arg(2));let rb:result<{t}>=parse_{t}(arg(3));if !is_ok(ra)||!is_ok(rb){{return 2;}}
 let a:{t}=value(ra);let b:{t}=value(rb);
 if eq(arg(4),"parse"){{print({t}_text(a));return 0;}}
'''
 for op,(sym,f) in ops.items():s+=f'if eq(arg(4),"{op}"){{print({t}_text(a{sym}b));return 0;}}\n'
 for target in (*types,'i64'):
  s+=f'if eq(arg(4),"{target}"){{let r:result<{target}>=try_{target}_from_{t}(a);if !is_ok(r){{return 3;}}print({target}_text(value(r)));return 0;}}\n'
 for op,fn in [('add','sum'),('sub','sub'),('mul','mul')]:s+=f'if eq(arg(4),"wrap_{op}"){{print({t}_text(wrap_{op}_{t}(a,b)));return 0;}}\n'
 s+=f'if eq(arg(4),"not"){{print({t}_text(~a));return 0;}}\n'
 if t[0]=='i':s+=f'if eq(arg(4),"neg"){{print({t}_text(-a));return 0;}}\n'
 s+='}\n'
s+='return 99;}';source=D/'oracle.portal';source.write_text(s)
configs={'ordinary':[P,'compiler'],'graph':[P,'compiler','--edition','graph-v1'],'typed':[P,'compiler','--callables'],'ubsan':[P,'compiler']}
for name,cmd,cc in [(args.mode,configs[args.mode],C)]:
 exe=D/f'oracle-{name}'
 if name=='ubsan':
  c=D/'oracle.c';c.write_bytes(run([*cmd,'emit-c',source]).stdout)
  run([C,'-O2','-fsanitize=undefined','-fno-sanitize-recover=all','-I',P.parent.parent/'lib',c,'-o',exe])
 else:build(cmd,source,exe,cc)
 rng=random.Random(101);n=0
 def call(t,a,b,op,expected=None,rc=0):
  global n
  r=run([exe,t,a,b,op],False)
  assert b'runtime error:' not in r.stderr,(t,a,b,op,r.stderr)
  if rc==-1:assert r.returncode!=0 and any(k in r.stderr for k in (b'overflow',b'shift',b'zero')),(t,a,b,op,r.stderr)
  elif rc==0:assert r.returncode==0 and r.stdout==str(expected).encode(),(t,a,b,op,r.stdout,expected)
  else:assert r.returncode==rc,(t,a,b,op,r.returncode)
  n+=1
 for t in types:
  lo,hi=limits(t);bits=int(t[1:]);samples={lo,lo+1,0,1,hi-1,hi}
  if lo<0:samples.add(-1)
  for a in samples:
   call(t,a,0,'parse',a);call(t,a,0,'not',wrap(~a,t)); 
   if lo<0:call(t,a,0,'neg',-a,0 if a!=lo else -1)
   for target in (*types,'i64'):
    dl,dh=limits(target);call(t,a,0,target,a,0 if dl<=a<=dh else 3)
  for bad in ('',str(lo-1),str(hi+1),' 12','x'):call(t,bad,0,'parse',None,2)
  pairs=[(lo,0),(lo,1),(hi,1),(hi,hi),(lo,lo),(hi,lo),(0,hi),(1,1),(lo,-1)] if lo<0 else [(hi,1),(lo,hi),(hi,hi),(0,0),(hi,bits),(hi,bits-1),(1,1)]
  pairs += [(rng.randrange(lo,hi+1),rng.randrange(lo,hi+1)) for _ in range(8)]
  for a,b in pairs:
   for op,(sym,f) in ops.items():
    if op in ('div','mod') and (b==0 or (lo<0 and a==lo and b==-1)) or op in ('shl','shr') and not 0<=b<bits:call(t,a,b,op,None,-1);continue
    want=f(a,b)
    if op in ('shl','shr','and','or','xor'):want=wrap(want,t)
    call(t,a,b,op,want,0 if lo<=want<=hi else -1)
   for op,fname in [('add','sum'),('sub','sub'),('mul','mul')]:call(t,a,b,'wrap_'+op,wrap(ops[fname][1](a,b),t))
 print(name,n,'controls pass',flush=True)
if B:
 legacy=D/'legacy.portal';legacy.write_text('fn main()->i64{let x:i64=1;print_i64(x+2);return 0;}')
 assert run([P,'compiler','emit-c',legacy]).stdout==run([B,'compiler','emit-c',legacy]).stdout
 print('unchanged i64 C output exact',flush=True)
work.cleanup()
