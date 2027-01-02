"""Actual ABI1 and ABI2 native static archive qualification; no installs/network."""
import argparse, hashlib, json, pathlib, subprocess, tempfile, os
p=argparse.ArgumentParser();p.add_argument('--portal',required=True,type=pathlib.Path);p.add_argument('--cc',default='gcc');a=p.parse_args()
cli=a.portal.resolve();root=pathlib.Path(__file__).resolve().parents[1]
def run(args,good=True):
 q=subprocess.run([str(x) for x in args],capture_output=True,timeout=120)
 assert (q.returncode==0)==good,(args,q.returncode,q.stderr[-3000:]);return q
def digest(b):return hashlib.sha256(b).hexdigest()
def build(src,mf,out,fmt=None):
 args=[cli,'native','export',src,'--manifest',mf,'--out',out,'--cc',a.cc]
 if fmt:args+=['--format',fmt]
 q=run(args);r=json.loads(q.stdout);assert r==json.loads((out/'receipt.json').read_text())
 assert r['source_files']=={src.name:digest(src.read_bytes())};assert r['manifest_sha256']==digest(mf.read_bytes())
 for n,h in r['artifacts'].items():assert digest((out/n).read_bytes())==h
 return r
with tempfile.TemporaryDirectory(prefix='portal-static-abi-') as tmp:
 d=pathlib.Path(tmp);quote=root/'native-export';records=root/'native-record-export'
 pairs=[('quote',quote/'quote_lib.portal',quote/'export-manifest.json'),*((n,records/(n+'.portal'),records/(n+'.json')) for n in ['parcel','sensor'])]
 archives={}
 for n,src,mf in pairs:
  out=d/n;st=build(src,mf,out,'static');sh=build(src,mf,d/(n+'-shared'))
  prefix=st['prefix'];lib='lib'+prefix
  assert st['abi']==sh['abi'] and st['symbols']==sh['symbols'] and st['exports']==sh['exports'] and st.get('records')==sh.get('records')
  assert 'format' not in sh and 'archive_member' not in sh
  assert st['format']=='static' and st['archive_member']=='library.o' and st['link_flags']==['-pthread']
  assert set(st['artifacts'])=={'library.c','library.h',lib+'.a'} and set(x.name for x in out.iterdir())==set(st['artifacts'])|{'receipt.json'}
  for f in ['library.c','library.h']:assert (out/f).read_bytes()==(d/(n+'-shared')/f).read_bytes()
  arc=out/(lib+'.a');archives[n]=arc
  assert run(['ar','t',arc]).stdout==b'library.o\n'
  assert digest(run(['ar','p',arc,'library.o']).stdout)==st['archive_member_sha256']
  again=build(src,mf,d/(n+'-again'),'static')
  assert again==st and (d/(n+'-again')/(lib+'.a')).read_bytes()==arc.read_bytes()
  if n=='quote':
   explicit=build(src,mf,d/'quote-explicit-shared','shared')
   assert sh==explicit
 # Existing ABI1 C native host, linked by archive path, no shared application library.
 host=d/'quote-host';run([a.cc,'-std=c11','-O2','-pthread','-I',d/'quote',quote/'c-host.c',archives['quote'],'-o',host]);run([host])
 needed=run(['readelf','-d',host]).stdout;assert b'libportal_quote' not in needed
 # Existing two record ABI2 hosts, directly archive-linked, C and C++ translation units.
 for lang,std in [('c','c11'),('c++','c++11')]:
  obj=d/('record-'+lang+'.o');host=d/('record-'+lang)
  run([a.cc,'-x',lang,'-std='+std,'-O2','-pthread','-I',d,'-c',records/'host.c','-o',obj])
  run([a.cc,'-pthread',obj,archives['parcel'],archives['sensor'],'-o',host]);run([host])
  needed=run(['readelf','-d',host]).stdout;assert b'libparcel' not in needed and b'libsensor' not in needed
 # A single host linking two independent ABI2 archives must keep separate thread-local error state.
 cross=d/'cross.c';cross.write_text('''#include "parcel/library.h"
#include "sensor/library.h"
#include <assert.h>
#include <string.h>
int main(void){
 parcel_record_Parcel p={-1,2,1,3};parcel_record_Assessment a={0};
 sensor_record_Device d={1,1,0,0,0};sensor_record_Reading r={0};
 assert(parcel_assess(&p,0,&a)==1);
 assert(parcel_error_size()==15&&!memcmp(parcel_last_error(),"negative parcel",15));
 assert(sensor_divide(&d,8,&r)==3);
 assert(sensor_error_size()==16&&!memcmp(sensor_last_error(),"invalid division",16));
 assert(parcel_error_size()==15&&!memcmp(parcel_last_error(),"negative parcel",15));
 p.m_mass=3;assert(parcel_assess(&p,0,&a)==0&&a.m_amount==6&&parcel_error_size()==0);
 assert(sensor_error_size()==16&&!memcmp(sensor_last_error(),"invalid division",16));
 d.m_offset=2;assert(sensor_divide(&d,8,&r)==0&&r.m_adjusted==4&&sensor_error_size()==0);return 0;
}
''')
 host=d/'cross';run([a.cc,'-std=c11','-O2','-pthread','-I',d,cross,archives['parcel'],archives['sensor'],'-o',host]);run([host])
 # A Python application links a PIC archive into its own shared bridge; Python does not load .a directly.
 shim=d/'client.so';run([a.cc,'-shared','-Wl,-z,defs','-pthread','-Wl,--whole-archive',archives['quote'],'-Wl,--no-whole-archive','-o',shim]);run([os.sys.executable,'-B',quote/'ctypes-host.py',shim])
 # Failure must not publish destination or mutate an existing target.
 src,mf=pairs[0][1:];new=d/'bad-format';run([cli,'native','export',src,'--manifest',mf,'--out',new,'--format','invalid','--cc',a.cc],False);assert not new.exists()
 old=d/'occupied';old.mkdir();(old/'keep').write_text('custom data');run([cli,'native','export',src,'--manifest',mf,'--out',old,'--format','static','--cc',a.cc],False);assert [x.name for x in old.iterdir()]==['keep'] and (old/'keep').read_text()=='custom data'
 print('Static ABI1+ABI2: deterministic actual archives, C and C++ hosts, library-local TLS, Python PIC bridge, shared parity and failed publication PASS')
