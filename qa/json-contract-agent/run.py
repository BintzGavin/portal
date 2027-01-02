"""Lossless compact table for actual checked JSON contracts, not schema validation."""
import argparse,copy,gzip,hashlib,json,pathlib as P,subprocess as S,tempfile
p=argparse.ArgumentParser();p.add_argument('--portal',type=P.Path,required=True);p.add_argument('--baseline',type=P.Path);p.add_argument('--cc',default='gcc');a=p.parse_args()
cli=a.portal.resolve();baseline=a.baseline.resolve() if a.baseline else None
apps=json.loads((P.Path(__file__).resolve().parents[1]/'json-contracts/fixtures.json').read_text())
def run(args,status=0):
 q=S.run([str(x)for x in args],capture_output=True,timeout=120);assert q.returncode==status,(args,q.returncode,q.stderr[-2500:]);return q.stdout
def fp(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def unpack(packet):
 assert packet['schema']=='portal-json-contracts-agent-1'
 def schema(i):
  assert type(i)==int and 0<=i<len(packet['schemaNodes'])
  n=copy.deepcopy(packet['schemaNodes'][i])
  if 'properties' in n:n['properties']={k:schema(v) for k,v in n['properties'].items()}
  if 'items'in n:n['items']=schema(n['items'])
  if 'anyOf'in n:n['anyOf']=[schema(j) for j in n['anyOf']]
  return n
 def contract(i):
  c=copy.deepcopy(packet['contracts'][i]);c['schema']=schema(c.pop('schemaNode'))
  assert c['schemaDigest']==fp(c['schema'])
  return c
 r=copy.deepcopy(packet['report']);r['roots']=[]
 for row in packet['roots']:
  f=packet['files'][row['root']]
  r['roots'].append({'root':f['path'],'sha256':f['sha256'],'inputs':[packet['files'][i] for i in row['inputs']],'contracts':[contract(i) for i in row['contracts']]})
 assert packet['reportDigest']==fp(r)
 return r
with tempfile.TemporaryDirectory(prefix='portal-json-agent-format-') as tmp:
 d=P.Path(tmp);measurements=[]
 for app in apps:
  root=d/app['name'];root.mkdir()
  for n,src in app['files'].items():(root/n).write_text(src)
  (root/'clone.portal').write_text(app['files']['main.portal'])
  (root/'portal.json').write_text(json.dumps({'name':app['name'],'edition':'graph-v1','entry':'main.portal','tests':['test.portal','clone.portal']}))
  for scope,extra in [('all',[]),('entry',['--module','main.portal'])]:
   args=['api','--json-contracts','--project',root,*extra,'--format']
   compact=run([cli,*args,'compact']);packed=run([cli,*args,'agent'])
   full=json.loads(compact);packet=json.loads(packed)
   assert unpack(packet)==full and run([cli,*args,'agent'])==packed
   assert len(packed)<len(compact),(app['name'],scope,len(compact),len(packed))
   if scope=='all':assert len(packet['contracts'])<sum(len(x['contracts']) for x in full['roots'])
   if baseline:
    previous=json.loads(run([baseline,*args,'compact']))
    assert {k:v for k,v in previous.items() if k!='sdkManifestSha256'}=={k:v for k,v in full.items() if k!='sdkManifestSha256'}
   measurements.append({'app':app['name'],'scope':scope,'compactBytes':len(compact),'agentBytes':len(packed),'gzipCompactBytes':len(gzip.compress(compact,mtime=0)),'gzipAgentBytes':len(gzip.compress(packed,mtime=0)),'schemaNodes':len(packet['schemaNodes'])})
 # Empty reports still roundtrip; the indexed format is optional, not always shorter.
 root=d/'empty';root.mkdir();(root/'main.portal').write_text('fn main()->i64{return 0;}')
 (root/'portal.json').write_text(json.dumps({'name':'empty','edition':'graph-v1','entry':'main.portal','tests':[]}))
 args=['api','--json-contracts','--project',root,'--format'];full=json.loads(run([cli,*args,'compact']));packet=json.loads(run([cli,*args,'agent']))
 assert unpack(packet)==full and not packet['contracts'] and not packet['schemaNodes']
 # The same exact nominal shape may occur across roots, but distinct source identities never collapse.
 for row in measurements:print(json.dumps(row,sort_keys=True))
