"""Native RFC4648 byte codecs against independent Python byte oracles."""
import argparse,base64,hashlib,json,pathlib,random,subprocess,tempfile

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('portal',type=pathlib.Path);p.add_argument('--cc',default='gcc');a=p.parse_args()
 portal=a.portal.resolve()
 def run(args,code=0):
  z=subprocess.run([str(v) for v in args],capture_output=True,timeout=120)
  assert z.returncode==code,(args,z.returncode,z.stderr[:2000]);return z
 def native(mode,src,exe,extra=()):
  z=run([portal,'compiler',*mode,'build',src,'-o',exe,'--cc',a.cc,*extra]);assert not z.stderr or (extra and b'"compiled"' in z.stderr),z.stderr
 vectors=[b'',b'f',b'fo',b'foo',b'foob',b'fooba',b'foobar',bytes(range(256)),b'\x00\xff\x80\xc3\xa9']
 rng=random.Random(309684);vectors.extend(rng.randbytes(n) for n in range(1,65))
 vectors.extend(rng.randbytes(n) for n in (4095,4096,4097,1048577))
 bad64=[b'A',b'AA',b'AAA',b'AAAAA',b'====',b'=AAA',b'AA=A',b'AAA==',b'AAAA====',b'AB==',b'AAB=',b'Zg= ',b'Zg==\n',b'Zg\x00=',b'Zg\xff=',b'-_==',b'AAAA AA=',b'AAAA\r\n']
 badhex=[b'0',b'abc',b'0x00',b'-1',b' 0',b'\x00a',b'\xfff',b'aa\n0',b'gg',b'abcd00Z0']
 with tempfile.TemporaryDirectory(prefix='portal-codecs-') as tmp:
  w=pathlib.Path(tmp);src=w/'main.portal';exe=w/'program';data=w/'data'
  src.write_text('''
fn transform(op:str,input:str)->result<str>{
 arena{
  if eq(op,"b64e"){return ok<str>(base64_encode(input));}
  if eq(op,"hexe"){return ok<str>(hex_encode(input));}
  if eq(op,"b64d"){return ok<str>(base64_decode(input)?);}
  if eq(op,"hexd"){return ok<str>(hex_decode(input)?);}
 }
 return err<str>("unknown");
}
fn main()->i64{
 let data:str=read_file(arg(2));
 let output:result<str>=transform(arg(1),data);
 if !is_ok(output){eprint(error(output));return 2;}
 print(value(output));return 0;
}
''')
  cases=[]
  for b in vectors:
   cases.extend([('b64e',b,base64.b64encode(b)),('b64d',base64.b64encode(b),b),('hexe',b,b.hex().encode()),('hexd',b.hex().encode(),b),('hexd',b.hex().upper().encode(),b)])
  # Exhaust final sextet values for both padded lengths.
  alphabet=b'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/'
  for tail in range(64):
   b=b'A'+alphabet[tail:tail+1]+b'=='
   if tail%16:bad64.append(b)
   else:cases.append(('b64d',b,base64.b64decode(b)))
   b=b'AA'+alphabet[tail:tail+1]+b'='
   if tail%4:bad64.append(b)
   else:cases.append(('b64d',b,base64.b64decode(b)))
  for mode in ([],['--callables'],['--edition','graph-v1']):
   native(mode,src,exe)
   for op,raw,expected in cases:
    data.write_bytes(raw);z=run([exe,op,data]);assert (z.stdout,z.stderr)==(expected,b''),(mode,op,len(raw),z.stdout[:30],expected[:30])
   for op,inputs,error in [('b64d',bad64,b'invalid base64'),('hexd',badhex,b'invalid hex')]:
    for raw in inputs:
     data.write_bytes(raw);z=run([exe,op,data],2);assert (z.stdout,z.stderr)==(b'',error),(mode,op,raw,z.stdout,z.stderr)
   print('native',mode or ['ordinary'],len(cases)+len(bad64)+len(badhex),'independent vectors and rejection controls',flush=True)
  mod=w/'codec.portal';mod.write_text('pub fn roundtrip(s:str)->result<str>{return base64_decode(base64_encode(s));}')
  src.write_text('''use "codec.portal" as c;
fn base64_encode(s:str)->str{return concat("local:",s);}
fn job(n:i64)->i64{let decoded:result<str>=c::roundtrip(i64_text(n));if !is_ok(decoded){return -1;}return len(value(decoded));}
fn main()->i64{
 let inputs:vec<i64>=vec_new<i64>();push(inputs,100);push(inputs,2000);push(inputs,-99);
 let sizes:vec<i64>=parallel_map(inputs,job,2);
 if get(sizes,0)!=3||get(sizes,1)!=4||get(sizes,2)!=3{return 9;}
 if !eq(base64_encode("x"),"local:x"){return 8;}
 return 0;
}
''')
  for name,mode in [('ordinary',[]),('graph',['--edition','graph-v1'])]:
   cache=w/(name+'-cache')
   for i in range(2):
    z=run([portal,'compiler',*mode,'build',src,'-o',exe,'--cc',a.cc,'--incremental-dir',cache,'--allow-effects','mutable_collection,tasks'])
    receipt=json.loads(z.stdout.splitlines()[0]);assert bool(receipt['compiled'])==(i==0),receipt
    assert run([exe]).stdout==b''
   print(name,'import, shadow, worker, incremental twice',flush=True)
  pure='fn main()->i64{let r:result<str>=hex_decode(hex_encode("abc"));if !is_ok(r){return 1;}return len(value(r))-3;}'
  for mode in ([],['--callables'],['--edition','graph-v1']):
   src.write_text(pure);native(mode,src,exe,['--allow-effects','none']);run([exe])
   for bad in ('hex_encode(1)','hex_decode()','base64_encode("x","y")','base64_decode(false)'):
    src.write_text('fn main()->i64{let x:str='+bad+';return 0;}')
    z=run([portal,'compiler',*mode,'check',src],1);assert b'argument' in z.stderr or b'expected str' in z.stderr,z.stderr
  for name in ('hex_encode','hex_decode','base64_encode','base64_decode'):
   for mode in ([],['--callables']):
    z=run([portal,'api','--builtin','--format','compact',*mode,name]);row=json.loads(z.stdout)['matches'][0]
    assert row['parameters']==['str'] and row['returns']==('str' if name.endswith('encode') else 'result<str>') and row['effect_classification']=='no-category'
    assert row['source']['sha256']==hashlib.sha256((portal.parent.parent/row['source']['path']).read_bytes()).hexdigest()
  print('pure effects, argument errors and exact catalog passed')
if __name__=='__main__':main()
