"""Finite explicit IEEE wire bytes: independent frozen input bits materialized from hex, local native controls."""
import argparse,pathlib,subprocess,tempfile,hashlib,json,os
p=argparse.ArgumentParser();p.add_argument('candidate',type=pathlib.Path);p.add_argument('--baseline',type=pathlib.Path,required=True);p.add_argument('--cc',required=True);p.add_argument('--sanitize',action='store_true');a=p.parse_args()
P=a.candidate.resolve();B=a.baseline.resolve();R=pathlib.Path(__file__).resolve().parents[1];F=R/'qa/float-wire-frozen';L=P.parent.parent/'lib';cc=a.cc
for row in json.loads((F/'manifest.json').read_text()):assert hashlib.sha256((F/row['path']).read_bytes()).hexdigest()==row['sha256'],row
cases=json.loads((F/'oracles.json').read_text());modes=((),('--callables',),('--edition','graph-v1'))
def run(args,code=0,env=None):
 r=subprocess.run(list(map(str,args)),capture_output=True,timeout=120,env=env);assert r.returncode==code,(args,r.returncode,r.stdout[-1000:],r.stderr[-1500:]);return r
def cli(p,m,op,s,*args,code=0):return run([p,'compiler',*m,op,s,'--cc',cc,*args],code)
with tempfile.TemporaryDirectory(prefix='float-wire-native-')as td:
 w=pathlib.Path(td);out=w/'out'
 for c in cases:
  b=bytes.fromhex(c['inputHex']);assert hashlib.sha256(b).hexdigest()==c['inputSHA256'];(w/c['file']).write_bytes(b)
 for mode in modes:
  for app in ('transcode','validate'):
   s=F/(app+'.portal');bad=cli(B,mode,'check',s,code=1);assert b'unknown function read_f32_'in bad.stderr
   cli(P,mode,'build',s,'-o',out)
   for c in (x for x in cases if x['app']==app):
    r=run([out,w/c['file'],*([c['order']]if app=='transcode'else[])],0 if c['valid']else 2)
    if c['valid']:assert r.stdout==bytes.fromhex(c['expected']),c['file']
    else:assert r.stdout in (b'truncated sensor pair',b'nonfinite f32 wire value',b'nonfinite f64 wire value'),(c,r.stdout)
  print('frozen float wire bytes',mode,len(cases),'exact native outputs/negative cases PASS',flush=True)
  legacy=w/'legacy.portal';legacy.write_text('fn main()->i64{let b:buffer=buffer_new();let n:i64=value(buffer_write_u64(b,18446744073709551615u64,8,true));if n!=8{return 1;}let v:u64=value(read_u64_be(buffer_value(b),0));print(u64_text(v));return 0;}')
  assert cli(P,mode,'emit-c',legacy).stdout==cli(B,mode,'emit-c',legacy).stdout;cli(P,mode,'build',legacy,'-o',out);assert run([out]).stdout==b'18446744073709551615'
  print('legacy integer wire C/native exact',mode,flush=True)
 # Direct generated C with injected nonfinite bit patterns: runtime refuses before changing buffer or out.
 s=F/'transcode.portal';c=w/'wire.c';emitted=cli(P,('--edition','graph-v1'),'emit-c',s).stdout
 # Reuse the real emitted runtime header by renaming native program main. No new production ABI.
 c.write_bytes(b'#define main portal_generated_main\n'+emitted+b'\n#undef main\n'+b'''int main(void){
 Region root;lt_arena_begin(&root);LB b={.owner=lt_region};lt_buffer_append(&b,lt_s("X",1));I n=99;S err;
 uint32_t a=UINT32_C(0x7fc00001);float x;memcpy(&x,&a,4);
 uint64_t z=UINT64_C(0x7ff0000000000000);F y;memcpy(&y,&z,8);
 if(lt_buffer_write_f32(&b,x,false,&n,&err)||n!=99||lt_buffer_view(&b).n!=1)return 2;
 if(lt_buffer_write_f64(&b,y,true,&n,&err)||n!=99||lt_buffer_view(&b).n!=1)return 3;
 lt_arena_end(&root);return 0;}
''')
 flags=['-fsanitize=address,undefined','-fno-sanitize-recover=undefined']if a.sanitize else[]
 run([cc,'-std=c11','-D_GNU_SOURCE','-O1','-g',*flags,'-I',L,c,'-o',out,'-lm','-pthread']);run([out],env={**os.environ,'ASAN_OPTIONS':'detect_leaks=0'});print('native injected nonfinite writes leave prefix and output unchanged; sanitizer',a.sanitize,flush=True)
