"""Independent packed sensor-row oracle; no native struct wire serialization."""
import argparse,pathlib,random,struct,subprocess,tempfile
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('portal',type=pathlib.Path);p.add_argument('--cc',default='gcc')
args=p.parse_args();cli=args.portal.resolve();root=pathlib.Path(__file__).parent.resolve()
def run(argv,expect=0):
 r=subprocess.run(list(map(str,argv)),capture_output=True,timeout=90)
 assert r.returncode==expect,(r.args,r.returncode,r.stdout[:1000],r.stderr)
 return r.stdout
rnd=random.Random(1884)
rows=[(0,-32768,0,0,0),(65535,32767,255,2**32-1,2**64-1)]
rows.extend((rnd.randrange(65536),rnd.randrange(-32768,32768),rnd.randrange(256),rnd.randrange(2**32),rnd.randrange(2**64)) for _ in range(5000))
raw=b''.join(struct.pack('<HhBIQ',*r) for r in rows)
expected=''.join(' '.join(map(str,r))+'\n' for r in rows).encode()
with tempfile.TemporaryDirectory(prefix='portal-sensor-width-') as d:
 w=pathlib.Path(d);f=w/'sensor.bin';exe=w/'sensor';f.write_bytes(raw)
 run([cli,'compiler','build',root/'main.portal','--cc',args.cc,'-o',exe]);assert run([exe,f])==expected
 f.write_bytes(raw[:-1]);run([exe,f],3)
 obj=w/'abi.o'
 for name in ('abi.portal','abi.c','abi.h'):(w/name).write_bytes((root/name).read_bytes())
 run([args.cc,'-c',w/'abi.c','-o',obj])
 run([cli,'compiler','build',w/'abi.portal','--cc',args.cc,'--local-header',w/'abi.h','--local-object',obj,'-o',exe]);assert run([exe])==b'24'
 bad=w/'abi-bad.h';bad.write_text((w/'abi.h').read_text().replace('uint8_t flags;','int8_t flags;'))
 r=subprocess.run([str(cli),'compiler','build',str(w/'abi.portal'),'--cc',args.cc,'--local-header',str(bad),'--local-object',str(obj),'-o',str(w/'bad')],capture_output=True,timeout=90)
 assert r.returncode!=0 and b'local C POD field type mismatch: Reading.flags' in r.stderr
 print('5002 packed records matched Python struct oracle; truncation and local ABI signedness refusal passed')
