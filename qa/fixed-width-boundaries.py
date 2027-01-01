import pathlib,subprocess,sys,tempfile
work=tempfile.TemporaryDirectory(prefix='portal-width-rejections-');d=pathlib.Path(work.name);p=pathlib.Path(sys.argv[1]).resolve()
ordinary=[p,'compiler'];graph=[p,'compiler','--edition','graph-v1'];typed=[p,'compiler','--callables']
record='record Inner{stamp:u64;} record Outer{inner:Inner;label:str;} '
tests=[
('nested-width-result',record+'fn mk()->result<vec<Outer>>{let v:vec<Outer>=vec_new<Outer>();push(v,Outer(Inner(18446744073709551615u64),"sensor"));return ok<vec<Outer>>(v);} fn main()->i64{let v:result<vec<Outer>>=mk();return 0;}','prototype excludes fixed-width vector ownership',[ordinary,graph,typed]),
('nested-worker',record+'fn worker(x:Outer)->Outer{return x;} fn main()->i64{let v:vec<Outer>=vec_new<Outer>();let out:vec<Outer>=parallel_map(v,worker,2);return 0;}','prototype excludes fixed-width named-worker',[ordinary,graph,typed]),
('nested-shared',record+'fn worker(i:i64,x:Outer)->result<i64>{return ok<i64>(i);} fn main()->i64{let out:vec<i64>=vec_new<i64>();let r:result<i64>=parallel_try_map(1,worker,2,0,out,Outer(Inner(1u64),"x"));return 0;}','prototype excludes fixed-width named-worker',[ordinary,graph,typed]),
('nested-capture',record+'fn main()->i64{let x:Outer=Outer(Inner(1u64),"x");let c:fn()->i64=lambda(x)()->i64{return 0;};return c();}','prototype excludes fixed-width callable capture',[typed]),
('nested-signature',record+'fn main()->i64{let c:fn(Outer)->i64=lambda()(x:Outer)->i64{return 0;};return c(Outer(Inner(1u64),"x"));}','prototype excludes fixed-width callable signature',[typed]),
('nested-f32-worker','record Inner{stamp:f32;}record Outer{inner:Inner;label:str;}fn worker(x:Outer)->Outer{return x;}fn main()->i64{let v:vec<Outer>=vec_new<Outer>();let x:vec<Outer>=parallel_map(v,worker,2);return 0;}','prototype excludes fixed-width named-worker',[ordinary,graph,typed]),
]
count=0
for name,src,err,commands in tests:
 f=d/(name+'.portal');f.write_text(src)
 for cmd in commands:
  r=subprocess.run([*map(str,cmd),'check',str(f)],capture_output=True,text=True)
  assert r.returncode!=0 and err in r.stderr,(name,cmd,r.returncode,r.stderr)
  count+=1
 print(name,len(commands),'explicit rejection checks passed')
print(count,'nested boundary controls passed')

work.cleanup()
