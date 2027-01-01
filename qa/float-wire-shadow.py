"""Preserve source names, contextual intrinsic/qualified module resolution and effects."""
import argparse,pathlib,subprocess,tempfile,json
p=argparse.ArgumentParser();p.add_argument('candidate',type=pathlib.Path);p.add_argument('--baseline',type=pathlib.Path,required=True);p.add_argument('--cc',required=True);a=p.parse_args();P=a.candidate.resolve();B=a.baseline.resolve();cc=a.cc
def run(args,code=0):
 r=subprocess.run(list(map(str,args)),capture_output=True,timeout=120);assert r.returncode==code,(args,r.returncode,r.stdout,r.stderr);return r
def cli(p,m,op,s,*args):return run([p,'compiler',*m,op,s,'--cc',cc,*args])
with tempfile.TemporaryDirectory(prefix='float-wire-shadow-')as td:
 w=pathlib.Path(td);s=w/'main.portal';exe=w/'out'
 for m in [[],['--callables'],['--edition','graph-v1']]:
  s.write_text('fn read_f32_le(s:str,p:i64)->i64{return p;}fn main()->i64{return read_f32_le("x",0);}')
  assert cli(P,m,'emit-c',s).stdout==cli(B,m,'emit-c',s).stdout
  cli(P,m,'build',s,'-o',exe);run([exe])
  # Mixed shadow and unshadowed wire calls in a single file; no signature confusion.
  s.write_text('fn buffer_write_f64(x:i64)->i64{return x+1;}fn read_f32_le(s:str,p:i64)->i64{return p;}fn main()->i64{let b:buffer=buffer_new();let n:i64=value(buffer_write_f32(b,-0f32,true));let x:f32=value(read_f32_be(buffer_value(b),0));if n!=4||!f32_signbit(x)||read_f32_le("x",3)!=3||buffer_write_f64(6)!=7{return 1;}return 0;}')
  cli(P,m,'build',s,'-o',exe);run([exe])
  # Same-named user function remains callable from a worker; new intrinsic not admitted.
  s.write_text('fn buffer_write_f64(x:i64)->i64{return x+1;}fn work(x:i64)->i64{return buffer_write_f64(x);}fn main()->i64{let v:vec<i64>=vec_new<i64>();push(v,6);let out:vec<i64>=parallel_map(v,work,1);if get(out,0)!=7{return 1;}return 0;}')
  assert cli(P,m,'emit-c',s).stdout==cli(B,m,'emit-c',s).stdout;cli(P,m,'build',s,'-o',exe);run([exe])
  print('legacy C/native shadow, local mixed, user-worker shadow',m,flush=True)
  # Independent aliased modules each have their own unqualified resolution.
  (w/'shadow.portal').write_text('pub fn read_f32_le(s:str,p:i64)->i64{return p+1;}pub fn own()->i64{return read_f32_le("x",4);}')
  (w/'wire.portal').write_text('pub fn decode(s:str)->result<f32>{return read_f32_le(s,0);}')
  s.write_text('use "shadow.portal" as local;use "wire.portal" as read_f32_le;fn main()->i64{let b:buffer=buffer_new();let n:i64=value(buffer_write_f32(b,-0f32,false));let x:f32=value(read_f32_le::decode(buffer_value(b)));if !f32_signbit(x)||local::own()!=5||local::read_f32_le("x",2)!=3{return 1;}return 0;}')
  cli(P,m,'build',s,'-o',exe);run([exe])
  # User alias name includes actual intrinsic name, effects must still resolve target.
  report=cli(P,m,'effects',s).stdout
  effects=json.loads(report);assert effects['effects']==['mutable_collection'],effects
  for row in effects['functions']:
   if row['name'] in ('read_f32_le','own','decode'):assert not row['direct'] and not row['transitive'],row
  assert any(site['effect']=='mutable_collection' and site['operation'].endswith('buffer_write_f32') for row in effects['functions'] for site in row['sites']),effects
  print('aliased module shadow + unshadowed contextual builtin native',m,'effect receipt',len(report),flush=True)
 print('all contextual shadow/native module controls PASS')
