import random,struct,pathlib,subprocess,sys,statistics,time,tempfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
KIT=ROOT/'kit/compiler/bundle'
P=KIT/'bin/portal'
def bits(x):return struct.pack('>d',x)
def cases():
 # Hand-authored numeric extremes and repeatable distributions of varying lengths.
 yield []
 yield [1.25]
 yield [-0.,0.,-0.,0.,-2.5,2.5,1e-300,-1e-300,1e300,-1e300,5e-324,-5e-324]
 rng=random.Random(10849)
 for n in [2,3,17,64,513,8047]:
  a=[rng.randint(-10000,10000)/16 for _ in range(n)]
  yield a
  yield sorted(a)
  yield sorted(a,reverse=True)
  yield [a[i%max(1,n//4)] for i in range(n)]
def test_float(exe,work):
 for i,a in enumerate(cases()):
  f=work/f'float-{i}';f.write_text(' '.join(repr(x) for x in a))
  r=subprocess.run([exe,f],capture_output=True,text=True,timeout=20)
  assert r.returncode==0,(i,r.stderr,r.stdout[:200])
  b=[float(x) for x in r.stdout.splitlines()]
  assert b==sorted(a),(i,len(a))
  assert sorted(map(bits,b))==sorted(map(bits,a)),(i,'bit preservation')
 print('27 float distributions, sorted values and binary64 multiset passed')
 for x in ['junk','nan','inf','1e999']:
  f=work/'bad';f.write_text(x)
  r=subprocess.run([exe,f],capture_output=True,text=True,timeout=10)
  assert r.returncode!=0 and not r.stdout,(x,r.returncode,r.stdout)
 print('four invalid-input controls passed')
def test_int(old,new,work):
 rng=random.Random(69212)
 reports=[]
 for n in [0,1,15,4000,150000]:
  a=rng.sample(range(-10*n-1,10*n+1),n)
  for label,nums in [('mixed',a),('ascending',sorted(a)),('descending',sorted(a,reverse=True)),('ties',sorted(x//100 for x in a))]:
   f=work/'integers';f.write_text(' '.join(map(str,nums)))
   want=''.join(str(x)+'\n' for x in sorted(nums)).encode()
   for exe in ([old,new] if old else [new]):
    r=subprocess.run([exe,f],capture_output=True,timeout=30)
    assert r.returncode==0 and r.stdout==want,(n,label,exe,r.stderr[:200])
   if n==150000 and old:
    values=[[],[]]
    for k in range(6):
     for j in ([0,1] if k%2==0 else [1,0]):
      t=time.perf_counter()
      r=subprocess.run([[old,new][j],f],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=30)
      assert r.returncode==0
      values[j].append(time.perf_counter()-t)
    reports.append((label,*[round(statistics.median(v)*1000,2) for v in values]))
 print('20 integer workload distributions, exact Python sort passed')
 print('process-inclusive median ms (old, new):',reports)


INT_SOURCE='fn main()->i64{\n if argc()!=2{return 1;}\n let body:result<str>=try_read_file(arg(1));if !is_ok(body){return 2;}\n let fields:vec<str>=split_whitespace(value(body));\n let values:vec<i64>=vec_new<i64>();var i:i64=0;\n while i<length(fields){let x:result<i64>=parse_i64(get(fields,i));if !is_ok(x){return 3;}push(values,value(x));i=i+1;}\n let alias:vec<i64>=values;sort(values);\n i=0;while i<length(alias){print(i64_text(get(alias,i)));print("\\n");i=i+1;}\n return 0;\n}\n'
STR_SOURCE='fn main()->i64{\n let a:vec<str>=vec_reuse<str>();\n push(a,"z");push(a,"y");push(a,"x");push(a,"w");\n let retained:str=get(a,0);\n sort(a);\n if !eq(get(a,0),"w")||!eq(get(a,3),"z")||!eq(retained,"z"){return 1;}\n set(a,0,"u");if !eq(retained,"z"){return 2;}\n sort(a);\n if !eq(get(a,0),"u")||!eq(get(a,3),"z"){return 3;}\n let b:vec<str>=vec_new<str>();\n push(b,"a");push(b,"a");push(b,"b");push(b,"c");\n sort(b);if !eq(join(b,""),"aabc"){return 4;}\n let c:vec<str>=vec_reuse<str>();\n push(c,"d");push(c,"b");push(c,"a");push(c,"b");\n sort(c);if !eq(join(c,""),"abbd"){return 5;}\n print("ok");return 0;\n}\n'
def build(src,out,mode,launcher=P):
 if mode=='ordinary':
  cmd=[launcher,'compiler','build',src,'-o',out]
 elif mode=='graph':
  cmd=[launcher,'compiler','--edition','graph-v1','build',src,'-o',out]
 else:
  cmd=[sys.executable,'-B',launcher.resolve().parents[1]/'lib/portal.py','--callables','build',src,'-o',out]
 subprocess.run(cmd,check=True,timeout=120)
def verify(baseline):
 with tempfile.TemporaryDirectory(prefix='portal-order-') as temp:
  work=pathlib.Path(temp); readings=ROOT/'examples/readings/main.portal'
  for mode in ('ordinary','graph','typed'):
   exe=work/mode;build(readings,exe,mode);test_float(exe,work)
   src=work/'strings.portal';src.write_text(STR_SOURCE)
   build(src,exe,mode)
   assert subprocess.check_output([exe],timeout=10)==b'ok',mode
   print(mode+': string aliases, reusable slots, duplicate keys and monotone paths passed')
  src=work/'integers.portal';src.write_text(INT_SOURCE)
  new=work/'int-new';build(src,new,'ordinary')
  old=work/'int-old' if baseline else None
  if baseline:build(src,old,'ordinary',baseline)
  test_int(old,new,work)
  for bad in ['let v:vec<bool>=vec_new<bool>();sort(v);','let v:vec<f64>=vec_new<f64>();sort_str(v);']:
   src.write_text('fn main()->i64{'+bad+'return 0;}')
   r=subprocess.run([P,'compiler','check',src],capture_output=True,text=True,timeout=30)
   assert r.returncode!=0 and 'expected' in r.stderr,r.stderr
  print('unsupported type and sort_str controls passed')
if __name__=='__main__':
 verify(pathlib.Path(sys.argv[1]).resolve() if len(sys.argv)>1 else None)
