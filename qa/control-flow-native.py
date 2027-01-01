"""Native conformance controls for structured branches and loop exits."""
import pathlib,random,subprocess,sys,tempfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
P=ROOT/'kit/compiler/bundle/bin/portal'
MODES=('ordinary','graph','typed')
def build(src,out,mode,*,track=False,launcher=P,check=False):
 if mode=='typed':
  cmd=[sys.executable,'-B',launcher.resolve().parents[1]/'lib/portal.py','--callables']
 else:
  cmd=[launcher,'compiler']+(['--edition','graph-v1'] if mode=='graph' else [])
 cmd+=['check' if check else 'emit-c' if track else 'build',src]
 if not check:cmd+=['-o',out.with_suffix('.c') if track else out]
 r=subprocess.run(cmd,capture_output=True,text=True,timeout=120)
 if track and r.returncode==0:
  out.with_suffix('.c').write_text(r.stdout)
  r=subprocess.run(['gcc','-std=c11','-D_GNU_SOURCE','-DLT_TRACK','-O2','-I',str(launcher.resolve().parents[1]/'lib'),out.with_suffix('.c'),'-o',out],capture_output=True,text=True,timeout=120)
 return r
def oracle(tokens):
 p=n=bad=0
 for token in tokens:
  if token=='bad':bad+=1;continue
  x=int(token)
  if x==99:break
  if x>0:p+=1
  if x<0:n+=1
 return f'{p} {n} {bad}\n'
def workloads():
 yield []
 yield ['0','bad','-8','8','99','bad','8']
 yield ['99','bad']
 r=random.Random(12846)
 for size in (1,17,128,1000,40000):
  a=[str(r.randrange(-65,65)) if r.randrange(4) else 'bad' for _ in range(size)]
  yield a
  yield a[:size//2]+['99']+a[size//2:]
NESTED=r'''
fn hit(log:vec<i64>,x:i64)->bool{push(log,x);return x==2;}
fn main()->i64{
 let log:vec<i64>=vec_new<i64>();
 var i:i64=0;var count:i64=0;
 arena{
  let outer:str=concat("out","er");
  while i<5{
   i=i+1;var j:i64=0;
   while j<4{
    j=j+1;
    arena{
     let s:str=concat("a","b");
     if j==2{continue;}
     else if j==4{break;}
     else{if !eq(s,"ab"){return 1;}count=count+1;}
    }
   }
   if hit(log,i){continue;}
   else if hit(log,2){count=count+10;}
   else if hit(log,42){return 2;}
   if !eq(outer,"outer"){return 3;}
  }
 }
 if count!=50||length(log)!=9{return 4;}
 if get(log,0)!=1||get(log,1)!=2||get(log,2)!=2||get(log,8)!=2{return 5;}
 print("ok");return 0;
}
'''
REUSE=r'''
fn main()->i64{
 let v:vec<str>=vec_reuse<str>();
 push(v,"first");var i:i64=0;
 while i<30000{
  i=i+1;
  let before:str=get(v,0);
  set(v,0,i64_text(i));
  if i%2==0{continue;}
  else if !eq(before,"first") && i==1{return 1;}
  if i%3==0{continue;}
 }
 if !eq(get(v,0),"30000"){return 2;}
 print("ok");return 0;
}
'''
BAD=[
 ('continue;', 'continue outside loop'),
 ('arena{continue;}', 'continue outside loop'),
 ('while true{break;}continue;', 'continue outside loop'),
 ('if true{}else if 5{}', 'expected bool'),
 ('var continue:i64=0;', 'reserved'),
 ('while false{continue 1;}', 'expected'),
]
CALLABLE=r'''
fn choose(x:i64)->bool{return x%3==0;}
fn examine<T>(items:vec<T>, accept:fn(T)->bool)->i64{
 var i:i64=0;var count:i64=0;
 while i<length(items){
  let value:T=get(items,i);
  i=i+1;
  if !accept(value){continue;}
  else if count==2{break;}
  else{count=count+1;}
 }
 return count;
}
fn main()->i64{
 let items:vec<i64>=vec_new<i64>();
 push(items,1);push(items,3);push(items,6);push(items,9);
 if examine::<i64>(items,choose)!=2{return 1;}
 print("ok");return 0;
}
'''
def main():
 with tempfile.TemporaryDirectory(prefix='portal-flow-') as tmp:
  work=pathlib.Path(tmp);source=work/'main.portal';exe=work/'app'
  for mode in MODES:
   rc=build(ROOT/'examples/ledger/main.portal',exe,mode)
   assert rc.returncode==0,(mode,rc.stderr)
   for t in workloads():
    data=work/'readings';data.write_text(' '.join(t))
    r=subprocess.run([exe,data],capture_output=True,text=True,timeout=20)
    assert r.returncode==0 and r.stdout==oracle(t),(mode,len(t),r.returncode,r.stdout,r.stderr)
   print(mode,'13 file-batch workloads passed')
   for code in (NESTED,REUSE):
    source.write_text(code);r=build(source,exe,mode,track=True)
    assert r.returncode==0,(mode,r.stderr)
    if code==REUSE:
     emitted=exe.with_suffix('.c').read_text()
     assert '/* iteration scope */' in emitted,(mode,'inferred scope absent')
    r=subprocess.run([exe],capture_output=True,text=True,timeout=20)
    assert r.returncode==0 and r.stdout=='ok' and 'tracked blocks=0 readers=0' in r.stderr,(mode,r)
   print(mode,'nested loops / manual and inferred arena cleanup passed')
   if mode!='ordinary':
    source.write_text(CALLABLE);r=build(source,exe,mode)
    assert r.returncode==0,(mode,r.stderr)
    assert subprocess.check_output([exe],timeout=20)==b'ok'
    print(mode,'generic function with real callback passed')
   for snippet,want in BAD:
    source.write_text('fn main()->i64{'+snippet+'return 0;}')
    r=build(source,exe,mode,check=True)
    assert r.returncode!=0 and want in r.stderr,(mode,snippet,r.stderr)
   print(mode,'six syntax / type / scope controls passed')
if __name__=='__main__':main()
