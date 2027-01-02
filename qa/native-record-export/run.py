"""Actual two ordinary native record ABI apps; no network, fresh destination."""
import argparse, ctypes as C, pathlib as P, subprocess as S, tempfile, json, hashlib
p=argparse.ArgumentParser();p.add_argument('--portal',required=True,type=P.Path);p.add_argument('--cc',default='gcc');a=p.parse_args()
root=P.Path(__file__).resolve().parent
def run(args,good=True):
 r=S.run([str(x) for x in args],capture_output=True,timeout=120)
 assert (r.returncode==0)==good,(args,r.returncode,r.stderr[-3000:]);return r
def check_receipt(q,out,source,manifest):
 r=json.loads(q.stdout);assert r==json.loads((out/'receipt.json').read_text())
 m=json.loads(manifest.read_text());assert r['abi']==2 and r['records']==m['records'] and r['exports']==m['exports']
 assert r['source_files']=={source.name:hashlib.sha256(source.read_bytes()).hexdigest()}
 assert r['manifest_sha256']==hashlib.sha256(manifest.read_bytes()).hexdigest()
 assert set(r['symbols'])=={m['prefix']+'_'+x for x in ['abi','last_error','error_size',*m['exports']]}
 for name,h in r['artifacts'].items():assert hashlib.sha256((out/name).read_bytes()).hexdigest()==h
class Parcel(C.Structure):_fields_=[('mass',C.c_int64),('distance',C.c_int64),('priority',C.c_uint8),('zone',C.c_uint16)]
class Assessment(C.Structure):_fields_=[('amount',C.c_int64),('priority',C.c_uint8),('zone',C.c_uint16)]
class Device(C.Structure):_fields_=[('channel',C.c_uint32),('enabled',C.c_uint8),('threshold',C.c_int64),('offset',C.c_int64),('code',C.c_int8)]
class Reading(C.Structure):_fields_=[('channel',C.c_uint32),('alert',C.c_uint8),('adjusted',C.c_int64),('code',C.c_int8)]
assert [(C.sizeof(T),[getattr(T,n).offset for n,_ in T._fields_]) for T in [Parcel,Assessment,Device,Reading]]==[(24,[0,8,16,18]),(16,[0,8,10]),(32,[0,4,8,16,24]),(24,[0,4,8,16])]
with tempfile.TemporaryDirectory(prefix='portal-record-abi-') as tmp:
 d=P.Path(tmp);cli=a.portal.resolve()
 for n in ['parcel','sensor']:
  src=root/(n+'.portal');m=root/(n+'.json');o=d/n
  check_receipt(run([cli,'native','export',src,'--manifest',m,'--out',o,'--cc',a.cc]),o,src,m)
 host=d/'host';run([a.cc,'-std=c11','-O2','-pthread','-I',d,root/'host.c','-L',d/'parcel','-L',d/'sensor','-lparcel','-lsensor','-Wl,-rpath,'+str(d/'parcel'),'-Wl,-rpath,'+str(d/'sensor'),'-o',host]);run([host])
 pl=C.CDLL(str(d/'parcel/libparcel.so'));sl=C.CDLL(str(d/'sensor/libsensor.so'))
 def bind(f,*types):f.argtypes=list(types);f.restype=C.c_int;return f
 assess=bind(pl.parcel_assess,C.POINTER(Parcel),C.c_int64,C.POINTER(Assessment))
 report=bind(sl.sensor_report,C.POINTER(Device),C.c_int64,C.POINTER(Reading))
 divide=bind(sl.sensor_divide,C.POINTER(Device),C.c_int64,C.POINTER(Reading))
 for mass in [0,1,7,2097152]:
  for dist in [0,1,23]:
   for priority in [0,1]:
    inp=Parcel(mass,dist,priority,65535);out=Assessment()
    assert assess(C.byref(inp),19,C.byref(out))==0 and (out.amount,out.priority,out.zone)==(mass*dist+19,priority,65535)
    old=bytes(out);inp.priority=255;assert assess(C.byref(inp),19,C.byref(out))==2 and bytes(out)==old
 for raw in [-101,-1,0,42,100,101,400]:
  for offset in [-7,0,1,15]:
   inp=Device(4294967295,1,100,offset,-128);out=Reading()
   assert report(C.byref(inp),raw,C.byref(out))==0 and (out.channel,out.alert,out.adjusted,out.code)==(inp.channel,int(raw+offset>100),raw+offset,inp.code)
   old=bytes(out);inp.enabled=0;assert report(C.byref(inp),raw,C.byref(out))==1 and bytes(out)==old
   inp.enabled=1
   if not offset:assert divide(C.byref(inp),raw,C.byref(out))==3 and bytes(out)==old
   else:assert divide(C.byref(inp),raw,C.byref(out))==0 and out.adjusted==int(raw/offset)
 # Reject incompatible host pack and accept ordinary C++ header.
 cpp=d/'header.cpp';cpp.write_text('#include "parcel/library.h"\n#include "sensor/library.h"\nint main(){return 0;}\n')
 run([a.cc,'-x','c++','-std=c++11','-fsyntax-only','-I',d,cpp])
 run([a.cc,'-std=c11','-x','c','-fpack-struct=1','-fsyntax-only','-I',d,cpp],False)
 base={'abi':2,'prefix':'check','exports':['run'],'records':['X']}
 good='pub record X{a:i64;} pub fn run(x:X)->result<X>{return ok<X>(x);}'
 negatives=[
  ('private',good.replace('pub record','record'),base),
  ('float',good.replace('a:i64','a:f64'),base),
  ('text',good.replace('a:i64','a:str'),base),
  ('enum','pub enum X{A;B;} pub fn run(x:X)->result<X>{return ok<X>(x);}',base),
  ('nested','pub record Y{a:i64;}pub record X{y:Y;}pub fn run(x:X)->result<X>{return ok<X>(x);}',{**base,'records':['X','Y']}),
  ('unlisted','record Y{a:i64;}'+good,base),
  ('dup',good,{**base,'records':['X','X']}),
  ('empty',good,{**base,'records':[]}),
  ('abi1',good,{'abi':1,'prefix':'check','exports':['run']}),
  ('effect',good.replace('return ok<X>(x);','print("bad");return ok<X>(x);'),base),
  ('collision',good.replace('fn run','fn record_X'),{**base,'exports':['record_X']}),
  ('too_many_fields',good.replace('a:i64;',''.join('f'+str(i)+':i64;' for i in range(17))),base)]
 for n,src,m in negatives:
  f=d/(n+'.portal');f.write_text(src);j=d/(n+'.json');j.write_text(json.dumps(m));o=d/(n+'-out')
  q=run([cli,'native','export',f,'--manifest',j,'--out',o,'--cc',a.cc],False);assert not o.exists() and b'Traceback' not in q.stderr,(n,q.stderr)
 print('ABI2 two native record libraries: C four threads, Python independent outcomes, layout checks, 12 fail-closed sources PASS')
