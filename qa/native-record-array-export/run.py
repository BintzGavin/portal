"""Actual shared/static ABI3 record-array qualification on two ordinary apps."""
import argparse,ctypes as C,hashlib,json,pathlib as P,subprocess as S,tempfile
p=argparse.ArgumentParser();p.add_argument('--portal',required=True,type=P.Path);p.add_argument('--cc',default='gcc');a=p.parse_args()
root=P.Path(__file__).resolve().parent;cli=a.portal.resolve()
def run(args,good=True):
 q=S.run([str(x)for x in args],capture_output=True,timeout=120)
 assert (q.returncode==0)==good,(args,q.returncode,q.stderr[-3000:]);return q
class Entry(C.Structure):_fields_=[('units',C.c_int64),('cost',C.c_int64),('eligible',C.c_uint8),('sku',C.c_uint32)]
class Summary(C.Structure):_fields_=[('amount',C.c_int64),('count',C.c_int64)]
class Sample(C.Structure):_fields_=[('device',C.c_uint32),('raw',C.c_int64),('offset',C.c_int64),('active',C.c_uint8)]
class Reading(C.Structure):_fields_=[('device',C.c_uint32),('value',C.c_int64),('alert',C.c_uint8)]
assert [C.sizeof(x) for x in (Entry,Summary,Sample,Reading)]==[24,16,32,24]
with tempfile.TemporaryDirectory(prefix='portal-record-array-') as tmp:
 d=P.Path(tmp)
 for fmt in ['shared','static']:
  dest=d/fmt;dest.mkdir()
  for n in ['stock','field']:
   src=root/(n+'.portal');mf=root/(n+'.json');out=dest/n
   q=run([cli,'native','export',src,'--manifest',mf,'--out',out,'--format',fmt,'--cc',a.cc])
   r=json.loads(q.stdout);m=json.loads(mf.read_text())
   assert r==json.loads((out/'receipt.json').read_text()) and r['abi']==3 and r['records']==m['records'] and r['record_array_max']==8192
   assert set(r['symbols'])=={n+'_'+x for x in ['abi','last_error','error_size',*m['exports']]}
   assert r['source_files']=={src.name:hashlib.sha256(src.read_bytes()).hexdigest()}
   for name,h in r['artifacts'].items():assert hashlib.sha256((out/name).read_bytes()).hexdigest()==h
  host=dest/'host'
  link=[dest/'stock/libstock.a',dest/'field/libfield.a'] if fmt=='static' else ['-L',dest/'stock','-L',dest/'field','-lstock','-lfield','-Wl,-rpath,'+str(dest/'stock'),'-Wl,-rpath,'+str(dest/'field')]
  run([a.cc,'-std=c11','-O2','-pthread','-I',dest,root/'host.c',*link,'-o',host]);run([host])
 for n in ['stock','field']:
  for f in ['library.c','library.h']:assert (d/'shared'/n/f).read_bytes()==(d/'static'/n/f).read_bytes()
 # Independent Python workload oracle, not copied from the Portal implementation.
 stock=C.CDLL(str(d/'shared/stock/libstock.so'));field=C.CDLL(str(d/'shared/field/libfield.so'))
 def bind(f,*types):f.argtypes=list(types);f.restype=C.c_int;return f
 assess=bind(stock.stock_assess,C.POINTER(Entry),C.c_size_t,C.POINTER(Summary))
 adjust=bind(field.field_adjust,C.POINTER(Sample),C.c_size_t,C.c_int64,C.POINTER(Reading),C.c_size_t,C.POINTER(C.c_size_t))
 divide=bind(field.field_divide,C.POINTER(Sample),C.c_size_t,C.POINTER(Reading),C.c_size_t,C.POINTER(C.c_size_t))
 for count in [0,1,7,19,8192]:
  xs=[(i%33,i%51,int(i%3!=0),i) for i in range(count)];x=(Entry*count)(*(Entry(*r) for r in xs));out=Summary(-1,-1)
  assert assess(x,count,C.byref(out))==0 and (out.amount,out.count)==(sum(a*b for a,b,on,_ in xs if on),sum(on for a,b,on,_ in xs))
  ys=[(i+23,i%101-50,1+i%7,int(i%4!=0)) for i in range(count)];y=(Sample*count)(*(Sample(*r) for r in ys))
  expect=[(dev,raw+off,int(raw+off>0)) for dev,raw,off,on in ys if on]
  dest=(Reading*(count+1))();C.memset(C.addressof(dest),0xC7,C.sizeof(dest));old=bytes(dest);written=C.c_size_t(99)
  if expect:
   assert adjust(y,count,0,dest,0,C.byref(written))==4 and written.value==len(expect) and bytes(dest)==old
  assert adjust(y,count,0,dest,count,C.byref(written))==0 and written.value==len(expect)
  assert [(dest[i].device,dest[i].value,dest[i].alert) for i in range(written.value)]==expect
  assert bytes(dest)[written.value*C.sizeof(Reading):]==old[written.value*C.sizeof(Reading):]
  if count:
   old=bytes(dest);written.value=99;y[count-1].active=3
   assert adjust(y,count,0,dest,count,C.byref(written))==2 and written.value==99 and bytes(dest)==old
   y[count-1].active=1;y[count-1].offset=0
   assert divide(y,count,dest,count,C.byref(written))==3 and written.value==99 and bytes(dest)==old
 # Test-only staging allocator instrumentation inserted ONLY after compiled runtime and before export wrappers.
 c=(d/'shared/field/library.c').read_text();anchor='__attribute__((visibility("default"))) uint32_t field_abi(void)'
 assert c.count(anchor)==1
 hook='''#include <assert.h>
static _Thread_local int abi_stage_live,abi_stage_fail;
static void *abi_stage_malloc(size_t n){if(abi_stage_fail)return NULL;void *p=malloc(n);if(p)abi_stage_live++;return p;}
static void abi_stage_free(void *p){if(p){assert(abi_stage_live>0);abi_stage_live--;}free(p);}
#define malloc abi_stage_malloc
#define free abi_stage_free
'''
 test=d/'tracked.c';test.write_text('#define LT_TRACK 1\n'+c.replace(anchor,hook+anchor)+'\n#undef malloc\n#undef free\n'+(root/'track.c').read_text())
 host=d/'tracked';run([a.cc,'-std=c11','-O2','-pthread','-I',cli.parent.parent/'lib',test,'-o',host]);run([host])
 # New capability never silently opens unrelated collection and legacy ABI boundaries.
 m={'abi':3,'prefix':'bad','exports':['run'],'records':['X']}
 prefix='pub record X{v:i64;} '
 cases=[
 ('scalar_vec',prefix+'pub fn run()->result<i64>{return ok<i64>(length(vec_new<i64>()));}',m),
 ('map',prefix+'pub fn run()->result<i64>{let a:map<i64>=map_new<i64>();return ok<i64>(map_length(a));}',m),
 ('effect',prefix+'pub fn run(x:vec<X>)->result<i64>{print("bad");return ok<i64>(length(x));}',m),
 ('abi2',prefix+'pub fn run(x:vec<X>)->result<i64>{return ok<i64>(length(x));}',{**m,'abi':2}),
 ('wrong_vec',prefix+'pub fn run(x:vec<i64>)->result<i64>{return ok<i64>(length(x));}',m),
 ('unsupported_record','pub record X{v:str;} pub fn run(x:vec<X>)->result<i64>{return ok<i64>(length(x));}',m),
 ('array',prefix+'pub fn run(x:X[])->result<i64>{return ok<i64>(count_of<X>(x));}',m)]
 for name,src,manifest in cases:
  f=d/(name+'.portal');f.write_text(src);mf=d/(name+'.json');mf.write_text(json.dumps(manifest));out=d/(name+'-out')
  q=run([cli,'native','export',f,'--manifest',mf,'--out',out,'--cc',a.cc],False);assert not out.exists() and b'Traceback' not in q.stderr
 print('ABI3 C shared/static, Python independent array outcomes, actual tracked arena and stage cleanup, invalid shapes and unsupported effects PASS')
