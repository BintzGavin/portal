"""Native full-range unsigned wire I/O and independent byte-oracle controls."""
import argparse,hashlib,pathlib,random,subprocess,sys,tempfile,json
ROOT=pathlib.Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser()
parser.add_argument('--portal',type=pathlib.Path,default=ROOT/'kit/compiler/bundle/bin/portal')
parser.add_argument('--cc',default='gcc')
parser.add_argument('--rows',type=int,default=40010)
parser.add_argument('--sanitizer',action='store_true',help='add undefined-behavior checks with both native and portable reads; caller toolchain must support UBSan')
parser.add_argument('--report',type=pathlib.Path)
args=parser.parse_args()
if args.rows<3:parser.error('--rows must be at least three')
P=args.portal.resolve();LIB=P.parents[1]/'lib'
with tempfile.TemporaryDirectory(prefix='portal-unsigned-wire-') as tmp:
 D=pathlib.Path(tmp)
 (D/'wire-control.portal').write_text('fn mutate(b:buffer)->i64{buffer_clear(b);buffer_append(b,"abcdefgh");return 0;}\nfn main()->i64{\n let op:str=arg(1);\n if eq(op,"snapshot"){\n  let b:buffer=buffer_new();buffer_append(b,"ABCDEFGH");\n  let r:result<u64>=read_u64_le(buffer_value(b),mutate(b));if !is_ok(r){return 2;}\n  print(u64_text(value(r)));print("|");print(buffer_value(b));return 0;\n }\n if eq(op,"decode")||eq(op,"legacy"){\n  let data:str=read_file(arg(2));let p:result<i64>=parse_i64(arg(3));if !is_ok(p){return 1;}\n  if eq(op,"legacy"){\n   var r:result<i64>=read_i64_le(data,value(p));\n   if eq(arg(4),"be"){r=read_i64_be(data,value(p));}\n   if !is_ok(r){print(error(r));return 2;}\n   print_i64(value(r));return 0;\n  }\n  var r:result<u64>=read_u64_le(data,value(p));\n  if eq(arg(4),"be"){r=read_u64_be(data,value(p));}\n  if !is_ok(r){print(error(r));return 2;}\n  print(u64_text(value(r)));return 0;\n }\n let w:result<i64>=parse_i64(arg(3));if !is_ok(w){return 1;}\n let b:buffer=buffer_new();buffer_append(b,"prefix");\n var written:result<i64>=err<i64>("bad command");\n if eq(op,"write") {\n  let x:result<u64>=parse_u64(arg(2));if !is_ok(x){return 1;}\n  written=buffer_write_u64(b,value(x),value(w),eq(arg(4),"be"));\n }else{\n  let x:result<i64>=parse_i64(arg(2));if !is_ok(x){return 1;}\n  written=buffer_write_int(b,value(x),value(w),eq(arg(4),"be"),eq(op,"legacy-signed"));\n }\n if !is_ok(written){print(error(written));print("|");print(buffer_value(b));return 3;}\n if value(written)!=value(w){return 4;}\n print(buffer_value(b));return 0;\n}\n')
 (D/'ledger-transcode.portal').write_text((ROOT/'examples/archive-index/main.portal').read_text())
 MAX=(1<<64)-1;MINI=-(1<<63);MAXI=(1<<63)-1
 def run(argv,expect=0,stdout=None):
  r=subprocess.run(list(map(str,argv)),capture_output=True,timeout=90)
  assert r.returncode==expect,(r.args,r.returncode,r.stdout,r.stderr)
  assert b'runtime error:' not in r.stderr,(r.args,r.stderr)
  if stdout is not None:assert r.stdout==stdout,(r.args,r.stdout[:200],stdout[:200],len(r.stdout),len(stdout))
  return r
 def build(cmd,src,dst,cc):
  run([*cmd,'build',src,'--cc',cc,'-o',dst])
 def cbuild(cmd,src,dst,cc,flags):
  c=dst.with_suffix('.c');c.write_bytes(run([*cmd,'emit-c',src]).stdout)
  run([cc,'-std=c11','-O2','-I',LIB,*flags,c,'-o',dst])
 rng=random.Random(9201053)
 rows=[(0,0,0,0),(MAX,MAX,2**32-1,2**32-1),(1<<63,MAXI,0,2**31)]+[(rng.randrange(1<<64),rng.randrange(1<<64),rng.randrange(1<<32),rng.randrange(1<<32)) for _ in range(args.rows-3)]
 archive=D/'archive-index.bin';expected=b''.join(a.to_bytes(8,'little')+b.to_bytes(8,'big')+c.to_bytes(4,'little')+d.to_bytes(4,'big') for a,b,c,d in rows)
 wire=b''.join(a.to_bytes(8,'big')+b.to_bytes(8,'little')+c.to_bytes(4,'big')+d.to_bytes(4,'little') for a,b,c,d in rows);archive.write_bytes(wire)
 trunc=D/'archive-truncated.bin';trunc.write_bytes(wire[:-1]);empty=D/'empty.bin';empty.write_bytes(b'')
 records=[]
 modes=[
  ('ordinary',[P,'compiler'],args.cc,None),
  ('graph',[P,'compiler','--edition','graph-v1'],args.cc,None),
  ('typed',[sys.executable,'-B',LIB/'portal.py','--callables'],args.cc,None),
 ]
 if args.sanitizer:
  modes += [
   ('ubsan-native',[P,'compiler'],args.cc,['-fsanitize=undefined','-fno-sanitize-recover=all']),
   ('ubsan-portable',[P,'compiler'],args.cc,['-DLT_PORTABLE_READS','-fsanitize=undefined','-fno-sanitize-recover=all']),
  ]
 for name,cmd,cc,flags in modes:
  exe=D/f'control-{name}';app=D/f'archive-{name}'
  for src,dst in [(D/'wire-control.portal',exe),(D/'ledger-transcode.portal',app)]:
   if flags is None:build(cmd,src,dst,cc)
   else:cbuild(cmd,src,dst,cc,flags)
  n=0
  def call(args,e=0,expected=None):
   global n
   r=run([exe,*args],e,expected);n+=1;return r
  probe=D/'decode.bin'
  vals=[0,1,255,256,65535,65536,(1<<32)-1,1<<32,MAXI,1<<63,MAX]+[rng.randrange(1<<64) for _ in range(16)]
  for v in vals:
   for endian in ('little','big'):
    flag='le' if endian=='little' else 'be'
    # Leading/trailing data includes binary zero and unaligned positions.
    for pos in (0,1,3,9):
     probe.write_bytes(b'\x00'*pos+v.to_bytes(8,endian)+b'\xff\x00')
     call(['decode',probe,pos,flag],expected=str(v).encode())
     s=v if v<=MAXI else v-(1<<64)
     call(['legacy',probe,pos,flag],expected=str(s).encode())
    call(['write',v,8,flag],expected=b'prefix'+v.to_bytes(8,endian))
  for size in range(8):
   probe.write_bytes(bytes(size))
   for offset in (MINI,-1,0,1,MAXI):
    for flag in ('le','be'):call(['decode',probe,offset,flag],2,b'binary read bounds')
  probe.write_bytes(bytes(range(20)))
  for offset in (-1,MINI,13,20,MAXI):
   for flag in ('le','be'):call(['decode',probe,offset,flag],2,b'binary read bounds')
  for width in (1,2,4,8):
   maxw=(1<<(8*width))-1;minw=-(1<<(8*width-1));maxs=(1<<(8*width-1))-1
   for endian in ('little','big'):
    flag='le' if endian=='little' else 'be'
    for v in (0,1,maxw-1,maxw):call(['write',v,width,flag],expected=b'prefix'+v.to_bytes(width,endian))
    if width<8:
     for v in (maxw+1,MAX):call(['write',v,width,flag],3,b'integer out of range|prefix')
    for v in (minw,minw+1,-1,0,maxs):
     call(['legacy-signed',v,width,flag],expected=b'prefix'+v.to_bytes(width,endian,signed=True))
    if width<8:
     for v in (minw-1,maxs+1):call(['legacy-signed',v,width,flag],3,b'integer out of range|prefix')
    for v in (0,1,min(maxw,MAXI)):
     call(['legacy-unsigned',v,width,flag],expected=b'prefix'+v.to_bytes(width,endian))
    call(['legacy-unsigned',-1,width,flag],3,b'integer out of range|prefix')
  for w in (-9223372036854775808,-1,0,3,5,7,9,9223372036854775807):
   call(['write',MAX,w,'le'],3,b'invalid integer width|prefix')
  for v in ('-1',str(MAX+1),'bad'):call(['write',v,8,'le'],1,b'')
  # Borrowed buffer optimization must snapshot if later argument may mutate.
  call(['snapshot'],expected=str(int.from_bytes(b'ABCDEFGH','little')).encode()+b'|abcdefgh')
  # Real held-out multi-record application.
  out=run([app,archive],stdout=expected).stdout
  run([app,trunc],2,b'');run([app,empty],stdout=b'')
  records.append({'mode':name,'control_cases':n,'wire_rows':len(rows),'wire_bytes':len(wire),'output_sha256':hashlib.sha256(out).hexdigest()})
  print(name,n,'native controls;',len(rows),'archive records byte-identical',flush=True)
 if args.report:args.report.write_text(json.dumps(records,indent=2)+'\n')
 print('all candidate oracle controls matched; applications verified against independent Python bytes',flush=True)
