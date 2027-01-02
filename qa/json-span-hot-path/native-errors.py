"""Exact RC95/native candidate JSON error offsets, bytes and old frozen schemas."""
import argparse,pathlib,subprocess,tempfile,json,hashlib,sys
sys.dont_write_bytecode=True
p=argparse.ArgumentParser();p.add_argument('--stock',type=pathlib.Path,required=True);p.add_argument('--portal',type=pathlib.Path,required=True);p.add_argument('--prior-qa',type=pathlib.Path,required=True);p.add_argument('--cc',default='gcc');p.add_argument('--out',type=pathlib.Path);a=p.parse_args()
stock=a.stock.resolve();portal=a.portal.resolve();src=pathlib.Path(__file__).resolve().parent;prior=a.prior_qa.resolve();results=[]
sys.path.insert(0,str(prior/'f32-json-frozen'));from oracle import encoded
def run(args,**kw):return subprocess.run([str(x)for x in args],capture_output=True,timeout=90,**kw)
def build(p,mode,s,e):
 z=run([p,'compiler',*mode,'build',s,'--source-root',s.parent,'--cc',a.cc,'-o',e]);assert z.returncode==0,(z.stderr,z.stdout)
def compare(exes,args,expected_exit=None,expected=None):
 old,new=[run([e,*args])for e in exes]
 assert (old.returncode,old.stdout,old.stderr)==(new.returncode,new.stdout,new.stderr),(args,old.returncode,old.stdout[:120],old.stderr[:120],new.returncode,new.stdout[:120],new.stderr[:120])
 if expected_exit is not None:assert old.returncode==expected_exit,(args,old.returncode,old.stderr)
 if expected is not None:assert old.stdout==expected
 return old
valid=[b'""',b'"abc"',b'"\\uD83D\\uDE00"',b'"\\u0000"',b'"a\\\\b\\/c\\\"d"', '"日本語 café 🙂"'.encode(),b'"\\b\\f\\n\\r\\t"']
invalid=[b'"',b'"abc',b'"\\',b'"\\u"',b'"\\u00G0"',b'"\\uD800"',b'"\\uDC00"',b'"\\uD800\\uD800"',b'"\\uD800\\u0000"',b'"\\x"',b'"raw\x00byte"',b'"raw\x1fbyte"',b'"raw\xffbyte"',b'"raw\xc0\x80byte"',b'"x"junk',b'"a\\nlast\\u123"']
for n in (1,7,8,15,16,31,32,63,64,127,128,255,256,511,512,1023):
 prefix=b'a'*n
 valid.extend([b'"'+prefix+b'"',b'"'+prefix+b'\\n'+prefix+b'"',b'"'+prefix+b'\\uD83D\\uDE00'+prefix+b'"'])
 invalid.extend([b'"'+prefix+b'\x00"',b'"'+prefix+b'\\u0X00"',b'"'+prefix+b'\\',b'"'+prefix+b'\\n'+prefix,b'"'+prefix+b'\\uD800\\uDBFF"'])
with tempfile.TemporaryDirectory(prefix='portal-json-errors-')as d:
 root=pathlib.Path(d);string=root/'string.portal';fixture=root/'case.json'
 string.write_text('fn main()->i64{let t:result<str>=json_decode<str>(read_file(arg(1)));if !is_ok(t){eprint(error(t));return 2;}print(value(json_encode<str>(value(t))));return 0;}')
 for name,mode in [('ordinary',[]),('typed',['--callables']),('graph',['--edition','graph-v1'])]:
  count=0
  for flavor,source in [('typed-string',string),('dom',src/'roundtrip-dom.portal')]:
   exes=[root/(name+'-'+flavor+'-'+str(i))for i in range(2)]
   for sdk,exe in zip((stock,portal),exes):build(sdk,mode,source,exe)
   for raw in valid:
    fixture.write_bytes(raw);expected=json.dumps(json.loads(raw),ensure_ascii=False,separators=(',',':')).encode()
    compare(exes,[fixture],0,expected);count+=1
   for raw in invalid:
    fixture.write_bytes(raw);compare(exes,[fixture],2);count+=1
   if flavor=='dom':
    for raw in (b'{"a":1,"a":2}',b'{"a":1,"\\u0061":2}',b'[1,]',b'{"a":1,}',b'['*258+b'0'+b']'*258):
     fixture.write_bytes(raw);compare(exes,[fixture],2);count+=1
  # Prior independent width/f32 fixture oracles are unchanged; pair exact native outputs and errors.
  for folder,apps,key in [('width-json-frozen',('envelope','batch'),'application'),('f32-json-frozen',('scalar','profile','batch'),'app')]:
   f=prior/folder;cases=json.loads((f/'oracles.json').read_text())
   for app in apps:
    exes=[root/(name+'-'+folder+'-'+app+'-'+str(i))for i in range(2)]
    for sdk,exe in zip((stock,portal),exes):build(sdk,mode,f/(app+'.portal'),exe)
    for case in (x for x in cases if x[key]==app):
     z=compare(exes,[f/case['file']],0 if case['valid']else 2)
     if case['valid'] and folder=='width-json-frozen':assert json.loads(z.stdout)==case['expected']
     if case['valid'] and folder=='f32-json-frozen':assert encoded(app,z.stdout)==case['expected']
     if not case['valid']:assert b'JSON byte 'in z.stdout and b' at $'in z.stdout
     count+=1
  results.append({'mode':name,'exact_native_pairs':count});print(name,count,'exact native pairs, malformed offsets and frozen width/f32 controls',flush=True)
# Previous fixture schemas are already frozen source/user evidence; no reconstruction of missing inputs.
if a.out:a.out.write_text(json.dumps({'compiler':subprocess.check_output([a.cc,'--version'],text=True).splitlines()[0],'modes':results},indent=2)+'\n')
