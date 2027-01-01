"""General half-open range semantics with native baseline and independent oracle."""
import pathlib,random,subprocess,sys,tempfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
P=ROOT/'kit/compiler/bundle/bin/portal'
def run(cmd):return subprocess.run(cmd,capture_output=True,text=True,timeout=120)
def build(src,out,mode,*,check=False,track=False):
 if mode=='typed':cmd=[sys.executable,'-B',P.resolve().parents[1]/'lib/portal.py','--callables']
 else:cmd=[P,'compiler']+(['--edition','graph-v1']if mode=='graph'else [])
 cmd+=['check'if check else 'emit-c'if track else 'build',src]
 if not check:cmd+=['-o',out]
 r=run(cmd)
 if track and r.returncode==0:
  c=out.with_suffix('.c');c.write_text(r.stdout)
  r=run(['gcc','-std=c11','-D_GNU_SOURCE','-DLT_TRACK','-O2','-I',str(P.resolve().parents[1]/'lib'),c,'-o',out])
 return r
def oracle(t):
 total=count=bad=0
 for s in t:
  if s=='bad':bad+=1;continue
  x=int(s)
  if x==99:break
  if x:total+=x;count+=1
 return list(map(str,(total,count,bad)))
def workloads():
 yield []
 yield ['0','bad','4','-2','99','4']
 yield ['99','bad']
 rng=random.Random(283731)
 for n in (1,3,97,1003,35000):
  a=[str(rng.randint(-50,50)) if rng.randrange(5)else'bad' for _ in range(n)]
  yield a
  yield a[:n//2]+['99']+a[n//2:]
CONTROL=r'''
fn bound(log:vec<i64>,v:i64)->i64{push(log,v);return v;}
fn main()->i64{
 let log:vec<i64>=vec_new<i64>();
 var stop:i64=3;let i:i64=42;var sum:i64=0;var count:i64=0;
 for i in range(bound(log,-2),bound(log,stop)){
  stop=0;
  arena{
   let keep:str=concat("a","b");
   if i==0{continue;}
   for j in range(-1,3){
    if j==0{continue;}
    else if j==2{break;}
    else{sum=sum+i+j;count=count+1;}
   }
   if !eq(keep,"ab"){return 1;}
  }
 }
 if i!=42||sum!=0||count!=8||stop!=0{return 2;}
 if length(log)!=2||get(log,0)!=-2||get(log,1)!=3{return 3;}
 for n in range(4,2){return 4;}
 for n in range(5,5){return 5;}
 var last:i64=0;count=0;
 for n in range(9223372036854775805,9223372036854775807){last=n;count=count+1;}
 if count!=2||last!=9223372036854775806{return 6;}
 count=0;for n in range(-9223372036854775808,-9223372036854775806){count=count+1;}
 if count!=2{return 7;}
 print("ok");return 0;
}
'''
CALLABLE=r'''
fn twice(x:i64)->i64{return x*2;}
fn total<T>(v:vec<T>,f:fn(T)->i64)->i64{
 var sum:i64=0;
 for i in range(0,length(v)){sum=sum+f(get(v,i));}
 return sum;
}
fn main()->i64{
 let v:vec<i64>=vec_new<i64>();push(v,3);push(v,4);
 if total::<i64>(v,twice)!=14{return 1;}
 print("ok");return 0;
}
'''
BAD=[('for i in range(0,true){}','expected i64'),('for i in range(1.5,3){}','expected i64'),
 ('for i in range(0,3){i=1;}','immutable'),('for i in range(0,3){}print_i64(i);','unknown local'),
 ('for i in range(0,3){let i:i64=0;}','invalid local'),('for i in range(0,3,1){}','expected'),
 ('for i in range(0,3){}continue;','continue outside loop'),('let for:i64=0;','reserved keyword')]
def main():
 with tempfile.TemporaryDirectory()as tmp:
  d=pathlib.Path(tmp);p=d/'source.portal';exe=d/'app'
  for mode in ('ordinary','graph','typed'):
   r=build(ROOT/'examples/range-scan/main.portal',exe,mode);assert r.returncode==0,(mode,r.stderr)
   for t in workloads():
    f=d/'samples';f.write_text(' '.join(t))
    r=run([exe,f]);assert r.returncode==0 and r.stdout.split()==oracle(t),(mode,len(t),r)
   print(mode,'13 ordinary file workloads pass')
   p.write_text(CONTROL);r=build(p,exe,mode,track=True);assert r.returncode==0,(mode,r.stderr)
   r=run([exe]);assert r.returncode==0 and r.stdout=='ok' and 'tracked blocks=0 readers=0'in r.stderr,(mode,r)
   print(mode,'nested, empty/reversed, evaluated-once bounds, extremes, scope and tracked cleanup pass')
   if mode!='ordinary':
    p.write_text(CALLABLE);r=build(p,exe,mode);assert r.returncode==0,(mode,r.stderr)
    r=run([exe]);assert r.returncode==0 and r.stdout=='ok'
   for snippet,error in BAD:
    p.write_text('fn main()->i64{'+snippet+'return 0;}')
    r=build(p,exe,mode,check=True)
    assert r.returncode!=0 and error in r.stderr,(mode,snippet,r.stderr)
   print(mode,'eight negative controls pass')
if __name__=='__main__':main()
