"""Checked typed JSON contract export and native document semantics."""
import argparse,hashlib,json,pathlib as P,subprocess as S,tempfile,math
p=argparse.ArgumentParser();p.add_argument('--portal',type=P.Path,required=True);p.add_argument('--baseline',type=P.Path);p.add_argument('--cc',default='gcc');a=p.parse_args()
cli=a.portal.resolve();baseline=a.baseline.resolve() if a.baseline else None;apps=json.loads(P.Path(__file__).with_name('fixtures.json').read_text())
def run(args,status=0):
 q=S.run([str(x)for x in args],capture_output=True,timeout=120)
 assert q.returncode==status,(args,q.returncode,q.stdout[-2500:],q.stderr[-2500:]);return q
def digest(raw):return hashlib.sha256(raw).hexdigest()
def fingerprint(x):return digest(json.dumps(x,sort_keys=True,separators=(',',':')).encode())
def source_pins(root):return {p.name:digest(p.read_bytes()) for p in root.iterdir() if p.suffix=='.portal' or p.name=='portal.json'}
def materialize(root,app):
 root.mkdir()
 for n,src in app['files'].items():(root/n).write_text(src)
 (root/'portal.json').write_text(json.dumps({'name':app['name'],'edition':'graph-v1','entry':'main.portal','tests':['test.portal']}))
def report(root,*extra,status=0):return json.loads(run([cli,'api','--json-contracts','--project',root,'--format','compact',*extra],status).stdout)
def payload(c):
 return c['schema']['items'] if c['wireKind']=='batch' else c['schema']
def key(c):
 d=payload(c)['x-portal-declaration'];return (d['module'],d['name'],c['wireKind'])
def integer(s,lo,hi,signed):
 assert s['type']=='integer' and s['minimum']==lo and s['maximum']==hi
 assert s['x-portal-integerToken']['minimumDecimal']==str(lo) and s['x-portal-integerToken']['maximumDecimal']==str(hi)
 assert s['x-portal-integerToken']['negativeZero']==('accepted as zero' if signed else 'rejected')
def structural(s,v):
 # Independent small value-shape oracle for these fixture schemas, not the Portal wire parser.
 if 'anyOf' in s:return any(structural(x,v) for x in s['anyOf'])
 t=s.get('type')
 if t=='object':
  if not isinstance(v,dict):return False
  props=s['properties']
  return set(s['required'])<=set(v)<=set(props) and all(structural(props[k],x) for k,x in v.items())
 if t=='array':return isinstance(v,list) and len(v)<=s['maxItems'] and all(structural(s['items'],x) for x in v)
 if t=='integer':return type(v) in (int,float) and (type(v)==int or v.is_integer()) and s['minimum']<=v<=s['maximum']
 if t=='number':return type(v) in (int,float) and (type(v)==int or math.isfinite(v))
 if t=='boolean':return type(v)==bool
 if t=='string':return isinstance(v,str) and ('enum' not in s or v in s['enum'])
 if t=='null':return v is None
 return False
with tempfile.TemporaryDirectory(prefix='portal-json-contracts-') as tmp:
 d=P.Path(tmp)
 for app in apps:
  root=d/app['name'];materialize(root,app);pins=source_pins(root)
  q=report(root);assert q['schema']=='portal-json-contracts-1' and q['revision']==fingerprint(pins) and q['mode']=='graph-v1'
  assert [x['root'] for x in q['roots']]==['main.portal','test.portal']
  main,test=q['roots'];assert main['sha256']==pins['main.portal'] and test['sha256']==pins['test.portal']
  assert {x['path']:x['sha256'] for x in main['inputs']}=={k:v for k,v in pins.items() if k.endswith('.portal') and k!='test.portal'}
  assert test['inputs']==[{'path':'test.portal','sha256':pins['test.portal']}]
  assert len(test['contracts'])==1 and test['contracts'][0]['typeIdentity']==('u8' if app['name']=='inventory' else 'bool')
  assert test['contracts'][0]['operations']==[{'name':'json_decode','document':'input'}]
  observed={key(c):c for c in main['contracts']}
  assert set(observed)=={(c['module'],c['name'],c['kind']) for c in app['contracts']}
  for c in app['contracts']:
   actual=observed[(c['module'],c['name'],c['kind'])]
   assert [x['name'] for x in actual['operations']]==c['ops']
   assert actual['schemaDigest']==fingerprint(actual['schema'])
   assert actual['schema']['$schema']=='https://json-schema.org/draft/2020-12/schema'
   assert payload(actual)['x-portal-typeIdentity']==actual['typeIdentity']
   assert payload(actual)['additionalProperties']==False
   for op in actual['operations']:assert op['document']==('input' if op['name'] in ('json_decode','json_append') else 'output')
  if app['name']=='inventory':
   item=payload(observed[('stock.portal','Item','batch')]);props=item['properties']
   assert item['required']==['id','count','state'];integer(props['id'],0,2**64-1,False);integer(props['count'],-32768,32767,True)
   assert props['state']['enum']==['Ready','Held'] and props['note']['anyOf'][0]=={'type':'null'} and props['note']['anyOf'][1]['type']=='string'
   shipment=observed[('stock.portal','Shipment','value')]['schema']
   assert shipment['required']==['items','active'] and shipment['properties']['items']['items']==item and shipment['properties']['items']['maxItems']==262144
   audit=payload(observed[('audit.portal','Item','value')]);integer(audit['properties']['code'],0,65535,False)
   assert audit['x-portal-typeIdentity']!=item['x-portal-typeIdentity']
   assert 'Unused' not in json.dumps(q) and 'secret' not in json.dumps(q)
   wire={'shipment':shipment,'audit':observed[('audit.portal','Item','value')]['schema'],'batch':observed[('stock.portal','Item','batch')]['schema']}
  else:
   reading=payload(observed[('sensor.portal','Reading','batch')]);props=reading['properties']
   assert reading['required']==['sensor','value'];integer(props['sensor'],0,2**32-1,False)
   assert props['value']['x-portal-float']['representation']=='binary32';integer(props['quality']['anyOf'][1],0,255,False)
   frame=observed[('sensor.portal','Frame','value')]['schema'];integer(frame['properties']['timestamp'],-2**63,2**63-1,True)
   assert frame['properties']['ratio']['x-portal-float']['representation']=='binary64' and frame['properties']['readings']['items']==reading
   wire={'frame':frame,'batch':observed[('sensor.portal','Reading','batch')]['schema']}
  # The actual source-only report cannot discover input samples or data files.
  sample=root/'unrelated-input.json';sample.write_bytes(b'\x00private fixture not compiler input\xff')
  assert report(root)==q and source_pins(root)==pins
  single=report(root,'--module','test.portal');assert single['revision']==q['revision'] and single['roots']==[test]
  command=[cli,'api','--json-contracts','--project',root,'--module','not-a-root.portal']
  run(command,1)
  args=['api','--project',root,'--format','compact']
  if baseline:assert run([baseline,*args]).stdout==run([cli,*args]).stdout
  # Existing native behavior unchanged. Actual lexical counterexamples illustrate structural-only guarantee.
  src=root/'main.portal';cmd=['compiler','--edition','graph-v1','emit-c',src,'--source-root',root]
  generated=run([cli,*cmd]).stdout
  if baseline:assert run([baseline,*cmd]).stdout==generated
  out=root/'app';run([cli,'compiler','--edition','graph-v1','build',src,'--source-root',root,'--cc',a.cc,'-o',out])
  for case in app['cases']:
   sample.write_text(case['raw'],encoding='utf-8')
   structural_result=structural(wire[case['mode']],json.loads(case['raw']))
   got=run([out,case['mode'],sample],0 if 'expect' in case else 2)
   if 'expect' in case:
    assert structural_result and json.dumps(json.loads(got.stdout),sort_keys=True)==json.dumps(json.loads(case['expect']),sort_keys=True)
   else:
    assert got.stdout.startswith(b'JSON byte '),(case,got.stdout)
    if '1e0' in case['raw'] or '"id":1,"id":2' in case['raw'] or ':-0' in case['raw'] or '1.0' in case['raw']:
     assert structural_result,case
  assert source_pins(root)==pins
 # No observed operation means no contract, not a fabricated schema for every declaration.
 root=d/'plain';materialize(root,{'name':'plain','files':{'main.portal':'record Unused{value:i64;}fn main()->i64{return 0;}','test.portal':'fn main()->i64{return 0;}'}})
 assert all(not row['contracts'] for row in report(root)['roots'])
 run([cli,'api','--json-contracts','--builtin'],1)
 # Unsupported actual codec must fail through the compiler, not export a guessed schema.
 (root/'main.portal').write_text('enum Bad{A(i64);} fn main()->i64{let v:result<Bad>=json_decode<Bad>("null");return 0;}')
 q=run([cli,'api','--json-contracts','--project',root],1);assert b'payload enum JSON codec is not supported' in q.stderr
 print('Actual checked JSON contract schemas, exact native integer/optional/enum/float/array outcomes, no sample tracking and existing API/C parity PASS')
