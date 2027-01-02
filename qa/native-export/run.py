"""Actual installed checked C ABI export qualification with independent hosts."""
import argparse,json,pathlib,subprocess,tempfile,sys,os,hashlib,ctypes
p=argparse.ArgumentParser();p.add_argument('--portal',type=pathlib.Path,required=True);p.add_argument('--cc',default='gcc');a=p.parse_args()
r=pathlib.Path(__file__).resolve().parent;cli=a.portal.resolve()
for name,digest in json.loads((r/'frozen-hosts.json').read_text()).items():assert hashlib.sha256((r/name).read_bytes()).hexdigest()==digest,name
def run(args,good=True):
 q=subprocess.run([str(x)for x in args],capture_output=True,timeout=120)
 assert (q.returncode==0)==good,(args,q.returncode,q.stderr[-200:]);return q
with tempfile.TemporaryDirectory(prefix='portal-native-export-') as t:
 d=pathlib.Path(t);out=d/'library'
 q=run([cli,'native','export',r/'quote_lib.portal','--manifest',r/'export-manifest.json','--out',out,'--cc',a.cc])
 receipt=json.loads(q.stdout);assert receipt==json.loads((out/'receipt.json').read_text());assert len(receipt['symbols'])==7
 for name,h in receipt['artifacts'].items():assert hashlib.sha256((out/name).read_bytes()).hexdigest()==h
 host=d/'host';run([a.cc,'-std=c11','-O2','-pthread','-I',out,r/'c-host.c','-L',out,'-lportal_quote','-Wl,-rpath,'+str(out),'-o',host])
 print(run([host]).stdout.decode().strip());print(run([sys.executable,'-B',r/'ctypes-host.py',out/'libportal_quote.so']).stdout.decode().strip())
 # Direct test translation unit only: inspect actual runtime TLS counts after
 # every host sequence, including trap/recovery on all four host threads.
 test=d/'tracked-host.c';body=(r/'c-host.c').read_text();anchor='\n}\nstatic void *worker'
 assert body.count(anchor)==1
 body=body.replace(anchor,'\n assert(lt_blocks==0&&lt_readers==0&&!lt_region&&!lt_root.head&&!lt_root.strings&&lt_embed_active==0);'+anchor)
 test.write_text('#define LT_TRACK 1\n'+(out/'library.c').read_text()+'\n'+body)
 tracked=d/'tracked-host';run([a.cc,'-std=c11','-O2','-pthread','-I',out,'-I',cli.parent.parent/'lib',test,'-o',tracked])
 print(run([tracked]).stdout.decode().strip()+'; zero live TLS blocks/readers after each sequence')
 # Plain local imported helper, with source bytes pinned by receipt.
 src=d/'imports';src.mkdir();(src/'helper.portal').write_text('pub fn twice(x:i64)->result<i64>{return try_i64_mul(x,2);}')
 (src/'main.portal').write_text('use "helper.portal" as helper; pub fn calc(x:i64)->result<i64>{return helper::twice(x);}')
 (src/'manifest.json').write_text('{"abi":1,"prefix":"portal_calc","exports":["calc"]}')
 out2=d/'calc';run([cli,'native','export',src/'main.portal','--manifest',src/'manifest.json','--out',out2,'--cc',a.cc]);r2=json.loads((out2/'receipt.json').read_text());assert set(r2['source_files'])=={'helper.portal','main.portal'}
 lib=ctypes.CDLL(str(out2/'libportal_calc.so'));f=lib.portal_calc_calc;f.argtypes=[ctypes.c_int64,ctypes.POINTER(ctypes.c_int64)];f.restype=ctypes.c_int;x=ctypes.c_int64()
 assert f(21,ctypes.byref(x))==0 and x.value==42;assert f(2**62,ctypes.byref(x))==1 and x.value==42
 print('Imported helper checked output and source pins PASS')
 widths=d/'widths';widths.mkdir()
 primitives=[('i64',ctypes.c_int64,64,True),('u64',ctypes.c_uint64,64,False),('i32',ctypes.c_int32,32,True),('u32',ctypes.c_uint32,32,False),('i16',ctypes.c_int16,16,True),('u16',ctypes.c_uint16,16,False),('i8',ctypes.c_int8,8,True),('u8',ctypes.c_uint8,8,False),('bool',ctypes.c_uint8,1,False)]
 (widths/'main.portal').write_text('\n'.join('pub fn echo_'+t+'(x:'+t+')->result<'+t+'> {return ok<'+t+'>(x);}' for t,_,_,_ in primitives))
 (widths/'manifest.json').write_text(json.dumps(dict(abi=1,prefix='portal_width',exports=['echo_'+t for t,_,_,_ in primitives])))
 out3=d/'width-lib';run([cli,'native','export',widths/'main.portal','--manifest',widths/'manifest.json','--out',out3,'--cc',a.cc]);l=ctypes.CDLL(str(out3/'libportal_width.so'))
 for t,T,n,signed in primitives:
  f=getattr(l,'portal_width_echo_'+t);f.argtypes=[T,ctypes.POINTER(T)];f.restype=ctypes.c_int;lo=-(1<<(n-1)) if signed else 0;hi=(1<<(n-1))-1 if signed else (1<<n)-1
  for v in (lo,0,hi):
   y=T(0);assert f(v,ctypes.byref(y))==0 and y.value==v
  if t=='bool':
   y=T(77);assert f(2,ctypes.byref(y))==2 and y.value==77
 print('All nine ABI primitive widths and invalid bool PASS')
 manifest={'abi':1,'prefix':'checked','exports':['run']}
 bad=[
 ('nonpub','fn run()->result<i64>{return ok<i64>(1);}',manifest),
 ('stdio','pub fn run()->result<i64>{print("no");return ok<i64>(1);}',manifest),
 ('wrong','pub fn run()->i64{return 1;}',manifest),
 ('dup','pub fn run()->result<i64>{return ok<i64>(1);}',{**manifest,'exports':['run','run']}),
 ('unknown','pub fn run()->result<str>{return ok<str>(base64_encode("x"));}',manifest),
 ('defer','fn noop()->void{return;}pub fn run()->result<i64>{defer noop();return ok<i64>(1);}',manifest),
 ('syntax','pub fn run(->result<i64>{return ok<i64>(1);}',manifest),
 ('shape','pub fn run()->result<i64>{return ok<i64>(1);}',[])]
 for name,source,m in bad:
  file=d/(name+'.portal');file.write_text(source);mf=d/(name+'.json');mf.write_text(json.dumps(m));new=d/(name+'-out')
  q=run([cli,'native','export',file,'--manifest',mf,'--out',new,'--cc',a.cc],False);assert not new.exists() and b'Traceback' not in q.stderr,(name,q.stderr)
 sentinel=d/'existing';sentinel.mkdir();(sentinel/'keep').write_text('untouched')
 q=run([cli,'native','export',r/'quote_lib.portal','--manifest',r/'export-manifest.json','--out',sentinel,'--cc',a.cc],False);assert [x.name for x in sentinel.iterdir()]==['keep'] and (sentinel/'keep').read_text()=='untouched'
 print('Eight rejected sources/manifests and existing output preservation PASS')
