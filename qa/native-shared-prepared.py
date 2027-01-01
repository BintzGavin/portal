import argparse,ctypes,hashlib,json,pathlib,subprocess,tempfile,os
P=pathlib.Path
def run(argv,where=None,ok=True):
 p=subprocess.run(argv,cwd=where,capture_output=True,timeout=90)
 assert (p.returncode==0)==ok,(argv,p.returncode,p.stdout,p.stderr);return p

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def fixture(d,package,shared):
 header='#include <stddef.h>\nint library_version(unsigned char *,size_t,size_t *);\n'
 (d/'version.h').write_text(header)
 include,expr=('<curl/curl.h>','curl_version()') if package=='libcurl' else ('<zlib.h>','zlibVersion()')
 (d/'version.c').write_text('#include "version.h"\n#include '+include+'\n#include <string.h>\nint library_version(unsigned char *out,size_t cap,size_t *written){const char*s='+expr+';if(!s)return 1;size_t n=strlen(s);if(n>cap)return 1;memcpy(out,s,n);*written=n;return 0;}\n')
 (d/'main.portal').write_text('extern "local" fn library_version()->result<str>;\nfn main()->i64{let r:result<str>=library_version();if !is_ok(r){return 2;}print(value(r));print("\\n");return 0;}\n')
 version=run(['pkg-config','--modversion',package]).stdout.decode().strip()
 spec={'format':1,'bindings':[{'scope':'project','package_sha256':None,'source':'version.c','header':'version.h','pkg_config':[{'name':package,'version':version}],'objects':[],'defines':[],'symbols':{'library_version':{'parameters':[],'result':'result<str>'}}}]}
 if shared:spec['linkage']='shared'
 (d/'spec.json').write_text(json.dumps(spec,sort_keys=True)+'\n')
def prepare(p,d):
 run([p,'native','prepare','--project',d,'--spec','spec.json','--out','prepared'],d)
 run([p,'native','verify','--project',d,'--receipt','prepared/receipt.json'],d)
 return json.loads((d/'prepared/native-lock.json').read_text())
def build(p,d,ok=True,incremental=False):
 command=[p,'compiler','--edition','graph-v1','build',d/'main.portal','--source-root',d,'--native-receipt','prepared/receipt.json','-o',d/'app']
 if incremental:command+=['--incremental-dir',d/'objects']
 return run(command,d,ok)
def main():
 a=argparse.ArgumentParser();a.add_argument('--baseline',type=P,required=True);a.add_argument('--candidate',type=P,required=True);a=a.parse_args();base=a.baseline.resolve();p=a.candidate.resolve()
 with tempfile.TemporaryDirectory(prefix='portal-native-shared-') as td:
  w=P(td);lib=ctypes.CDLL('libcurl.so.4');lib.curl_version.restype=ctypes.c_char_p;want=lib.curl_version()+b'\n'
  d=w/'dynamic';d.mkdir();fixture(d,'libcurl',True);manifest=prepare(p,d);assert manifest['format']==3
  entries=manifest['bindings'][0]['shared'];assert len(entries)>1 and any(x['link'] for x in entries)
  receipt=json.loads((d/'prepared/receipt.json').read_text());assert receipt['bindings'][0]['shared']==entries and receipt['bindings'][0]['static_archives']==[]
  pins={r['path']:r['sha256'] for r in receipt['bindings'][0]['input_files'] if r['scope']=='system'}
  for x in entries:assert pins[x['path']]==x['sha256']==digest(P(x['path']))
  run([p,'compiler','--edition','graph-v1','check',d/'main.portal','--source-root',d,'--native-receipt','prepared/receipt.json'],d)
  build(p,d);assert run([d/'app'],d).stdout==want
  dyn=run(['readelf','-d',d/'app']).stdout.decode();assert all('['+x['soname']+']' in dyn for x in entries if x['link']);assert 'RUNPATH' not in dyn and 'RPATH' not in dyn
  old=digest(d/'app');bad=build(p,d,False,True);assert b'prepared shared supports monolithic' in bad.stderr and digest(d/'app')==old
  source=d/'version.c';original=source.read_bytes();source.write_bytes(original+b'\n/* drift */\n');bad=build(p,d,False);assert b'dependency drift' in bad.stderr and digest(d/'app')==old;source.write_bytes(original)
  lock=d/'prepared/native-lock.json';original=lock.read_bytes();lock.write_bytes(original+b'\n');bad=build(p,d,False);assert b'dependency drift' in bad.stderr and digest(d/'app')==old;lock.write_bytes(original)
  run([p,'native','verify','--project',d,'--receipt','prepared/receipt.json'],d);build(p,d);assert run([d/'app'],d).stdout==want
  host_zlib=ctypes.CDLL("/usr/lib/x86_64-linux-gnu/libz.so.1");host_zlib.zlibVersion.restype=ctypes.c_char_p
  observations=[]
  for i,compiler in enumerate((base,p)):
   z=w/f'static-{i}';z.mkdir();fixture(z,'zlib',False);m=prepare(compiler,z);assert m['format']==1 and 'shared' not in m['bindings'][0]
   build(compiler,z);assert run([z/'app'],z).stdout==host_zlib.zlibVersion()+b'\n';observations.append((m['bindings'][0]['object']['sha256'],digest(z/'app')))
  assert observations[0]==observations[1],observations
  print('actual graph shared version:',want.decode().strip(),'closure',len(entries),'DSO bytes',sum(P(x['path']).stat().st_size for x in entries),'ELF bytes',(d/'app').stat().st_size,'static exact old artifact+ELF',observations[0], 'receipt/source drift and unsupported incremental refusal PASS')
if __name__=='__main__':main()
