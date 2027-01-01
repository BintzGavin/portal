"""Actual independent OpenSSL and SQLite mixed native graph controls."""
import argparse,pathlib,sys,ctypes,json,sqlite3,subprocess,tempfile
from importlib.machinery import SourceFileLoader
P=pathlib.Path
fixture=SourceFileLoader('base_fixture',str(P(__file__).with_name('native-shared-prepared.py'))).load_module()
run=fixture.run;prepare=fixture.prepare;build=fixture.build
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--portal',type=P,required=True);ap.add_argument('--expect-fail',action='store_true');a=ap.parse_args();p=a.portal.resolve()
 with tempfile.TemporaryDirectory(prefix='portal-shared-mixed-') as td:
  w=P(td)
  sys.path.insert(0,str(p.parent.parent/"lib"))
  from portal_shared import SharedSet
  for mode in ['openssl-ssl','openssl-crypto','curl-sqlite']:
   d=w/mode;d.mkdir()
   if mode.startswith('openssl'):
    fixture.fixture(d,'libcurl',True)
    spec=json.loads((d/'spec.json').read_text());spec['bindings'][0]['pkg_config']=[{'name':'openssl','version':run(['pkg-config','--modversion','openssl']).stdout.decode().strip()}];(d/'spec.json').write_text(json.dumps(spec))
    h='#include "version.h"\n#include <openssl/ssl.h>\n#include <string.h>\n'
    if mode=='openssl-ssl':
     h+='int library_version(unsigned char*out,size_t cap,size_t*written){if(!TLS_method()||cap<3)return 1;memcpy(out,"TLS",3);*written=3;return 0;}'
     want=b'TLS\n';only='libssl.so'
    else:
     h+='int library_version(unsigned char*out,size_t cap,size_t*written){const char*s=OpenSSL_version(OPENSSL_VERSION);size_t n=strlen(s);if(n>cap)return 1;memcpy(out,s,n);*written=n;return 0;}'
     cl=ctypes.CDLL('libcrypto.so.3');cl.OpenSSL_version.argtypes=[ctypes.c_int];cl.OpenSSL_version.restype=ctypes.c_char_p;want=cl.OpenSSL_version(0)+b'\n';only='libcrypto.so'
    (d/'version.c').write_text(h)
    m=prepare(p,d)
    if not a.expect_fail:assert [x['soname'] for x in m['bindings'][0]['shared'] if x['link']]==['libssl.so.3','libcrypto.so.3']
   else:
    fixture.fixture(d,'libcurl',True);m=prepare(p,d)
    # Source is application code outside tracked prepared bridge. Real SQL read.
    (d/'main.portal').write_text('''extern "local" fn library_version()->result<str>;
fn flow()->result<i64>{let v:str=library_version()?;print(v);print("\\n");let db:database=db_open_mode(arg(1),"read-only")?;let s:statement=db_prepare(db,"SELECT SUM(n) FROM values_table")?;let step:i64=stmt_step(s)?;if step!=1{return err<i64>("no row");}print_i64(stmt_i64(s,0)?);print("\\n");let c:i64=stmt_close(s)?;let dc:i64=db_close(db)?;return ok<i64>(0);}
fn main()->i64{let r:result<i64>=flow();if !is_ok(r){eprint(error(r));return 2;}return value(r);}
''')
    db=d/'test.db'
    with sqlite3.connect(db) as conn:conn.executescript('CREATE TABLE values_table(n INTEGER);INSERT INTO values_table VALUES(17),(23),(2);')
    cl=ctypes.CDLL('libcurl.so.4');cl.curl_version.restype=ctypes.c_char_p;want=cl.curl_version()+b'\n42\n';only='libsqlite3.so'
   z=build(p,d,ok=not a.expect_fail)
   if a.expect_fail:
    assert b'generated executable dependency set differs' in z.stderr,z.stderr
    print(mode,'reproduced previous final-link dependency set rejection',flush=True);continue
   out=run([d/'app']+([db] if mode=='curl-sqlite' else []),d).stdout
   assert out==want,(mode,out,want)
   dyn=run(['readelf','-d',d/'app']).stdout.decode();assert only in dyn and 'RPATH' not in dyn and 'RUNPATH' not in dyn
   if mode=='openssl-ssl':
    entries=m['bindings'][0]['shared'];raw=SharedSet();raw.add_binding(entries)
    stage=d/'raw-stage';stage.mkdir();assert [P(x).name for x in raw.stage(stage)]==['libcrypto.so.3','libssl.so.3']
    try:raw.validate_output(d/'app')
    except ValueError as e:assert 'dependency set differs' in str(e)
    else:raise AssertionError('raw strict direct-link validation changed')
    prepared=SharedSet(max_items=64,prepared=True);prepared.add_binding(entries)
    staged=d/'ordered-stage';staged.mkdir();assert [P(x).name for x in prepared.stage(staged)]==['libssl.so.3','libcrypto.so.3']
    try:prepared.add_runtime(['-lnot_api_selected'])
    except ValueError as e:assert 'unsupported compiler runtime link' in str(e)
    else:raise AssertionError('arbitrary runtime link accepted')
   if mode=='curl-sqlite':
    try:prepared.validate_output(d/'app')
    except ValueError as e:assert 'dependency set differs' in str(e)
    else:raise AssertionError('unpinned actual DT_NEEDED accepted')
    # Build-time runtime closure pin drift: alter the expected digest in the
    # test object, never write installed libraries or loader configuration.
    secure=SharedSet(max_items=64,prepared=True);secure.add_binding(m['bindings'][0]['shared']);secure.add_runtime(['-l:libsqlite3.so.0']);rec,_=secure.records['libsqlite3.so.0'];rec['sha256']='0'*64
    try:secure.recheck()
    except ValueError as e:assert 'drift before/after link' in str(e)
    else:raise AssertionError('runtime pin drift accepted')
    print('raw strict+sorted unchanged; prepared ordered; unknown runtime flag, unpinned output dependency, runtime hash drift refused',flush=True)
   print(mode,'actual native result' ,out.decode().strip(),'DT_NEEDED',[line.strip() for line in dyn.splitlines() if '(NEEDED)' in line],flush=True)
if __name__=='__main__':main()
