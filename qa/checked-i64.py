"""Native recoverable signed arithmetic, independent unbounded integer oracle."""
import pathlib,random,subprocess,sys,tempfile,importlib.util
ROOT=pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("bitwise",ROOT/"qa/bitwise-native.py")
b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
LO=-(1<<63);HI=(1<<63)-1
PROGRAM=r'''
fn show(r:result<i64>)->void{if is_ok(r){print_i64(value(r));}else{print(error(r));}print("\n");}
fn seen(v:vec<i64>,n:i64)->i64{push(v,n);return n;}
fn mul(a:i64,b:i64)->result<i64>{return try_i64_mul(a,b);}
fn main()->i64{
 let a:i64=value(parse_i64(arg(1)));let b:i64=value(parse_i64(arg(2)));
 let log:vec<i64>=vec_new<i64>();
 show(try_i64_add(seen(log,a),seen(log,b)));
 if length(log)!=2 || get(log,0)!=a || get(log,1)!=b{return 1;}
 show(try_i64_sub(a,b));show(mul(a,b));show(try_i64_div(a,b));show(try_i64_mod(a,b));show(try_i64_neg(a));
 if false && is_ok(try_i64_add(seen(log,1),seen(log,2))){return 2;}
 if length(log)!=2{return 3;}
 return 0;
}
'''
def bounded(v):return str(v) if LO<=v<=HI else 'i64 overflow'
def oracle(a,b):
 if not b:q='i64 division by zero';m='i64 modulo by zero'
 elif a==LO and b==-1:q=m='i64 overflow'
 else:
  z=(abs(a)//abs(b))*(-1 if (a<0)!=(b<0) else 1)
  q=str(z);m=str(a-z*b)
 return [bounded(a+b),bounded(a-b),bounded(a*b),q,m,bounded(-a)]
def total_oracle(xs):
 total=good=bad=0
 for x in xs:
  try:n=int(x);assert LO<=n<=HI and LO<=total+n<=HI
  except (ValueError,AssertionError):bad+=1;continue
  total+=n;good+=1
 return [total,good,bad]
def main():
 rng=random.Random(817903)
 edge=[0,1,-1,2,-2,LO,HI,LO+1,HI-1,3037000499,-3037000500,1<<32]
 pairs=[(a,b)for a in edge for b in edge]+[(rng.randrange(LO,HI+1),rng.randrange(LO,HI+1)) for _ in range(200)]
 inputs=[[],[str(HI),'1','-5','3','bad'],[str(LO),'-1','1','2','bad'],[str(HI+1),'12','-4'],*[list(map(str,[rng.choice(edge) for _ in range(n)])) for n in (7,31,100,200)]]
 with tempfile.TemporaryDirectory()as tmp:
  d=pathlib.Path(tmp);src=d/'test.portal';exe=d/'app';fixture=d/'input'
  for mode in ('ordinary','graph','typed'):
   src.write_text(PROGRAM);r=b.build(src,exe,mode);assert r.returncode==0,(mode,r.stderr)
   for a,c in pairs:
    r=b.run([exe,a,c]);assert r.returncode==0 and r.stdout.splitlines()==oracle(a,c),(mode,a,c,r)
   for exp in ('try_i64_add(1)','try_i64_add(1,2,3)','try_i64_add(true,2)','try_i64_sub(1,2.0)','try_i64_neg()','try_i64_neg(1.0)','try_i64_mod(1,false)'):
    src.write_text('fn main()->i64{let r:result<i64>='+exp+';return 0;}')
    r=b.build(src,exe,mode,True);assert r.returncode!=0 and 'Traceback' not in r.stderr,(mode,exp,r)
   # Verify original operators still trap instead of silently returning.
   for exp in ('9223372036854775807+1','-9223372036854775808/-1','7%0'):
    src.write_text('fn main()->i64{return '+exp+';}')
    r=b.build(src,exe,mode);assert r.returncode==0,(mode,exp,r.stderr)
    assert b.run([exe]).returncode!=0
   r=b.build(ROOT/'examples/checked-total/main.portal',exe,mode);assert r.returncode==0,(mode,r.stderr)
   for xs in inputs:
    fixture.write_text(' '.join(xs));r=b.run([exe,fixture]);assert r.returncode==0 and list(map(int,r.stdout.split()))==total_oracle(xs),(mode,xs,r)
   print(mode,len(pairs)*6,'arithmetic oracle checks; seven invalid calls; three unchanged traps;',len(inputs),'file aggregation cases')
  src.write_text(PROGRAM);c=d/'san.c';r=b.run([b.P,'compiler','emit-c',src,'-o',c]);assert r.returncode==0,r.stderr
  if r.stdout:c.write_text(r.stdout)
  r=b.run(['gcc','-std=c11','-D_GNU_SOURCE','-O2','-fsanitize=undefined','-fno-sanitize-recover=undefined','-I',b.P.resolve().parents[1]/'lib',c,'-o',exe]);assert r.returncode==0,r.stderr
  for a,c in pairs[:len(edge)**2]:
   r=b.run([exe,a,c]);assert r.returncode==0 and not r.stderr and r.stdout.splitlines()==oracle(a,c),(a,c,r)
  print('UBSan',len(edge)**2,'edge vectors')
if __name__=='__main__':main()
