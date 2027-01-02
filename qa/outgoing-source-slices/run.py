"""Actual source-resolved dependency slices on two ordinary multi-module projects."""
import argparse,hashlib,json,pathlib as P,subprocess as S,tempfile
p=argparse.ArgumentParser();p.add_argument('--portal',type=P.Path,required=True);p.add_argument('--baseline',type=P.Path);p.add_argument('--cc',default='gcc');a=p.parse_args()
cli=a.portal.resolve();baseline=a.baseline.resolve() if a.baseline else None;apps=json.loads(P.Path(__file__).with_name('fixtures.json').read_text())
def run(args,status=0):
 q=S.run([str(x)for x in args],capture_output=True,timeout=120)
 assert q.returncode==status,(args,q.returncode,q.stdout[-2000:],q.stderr[-2000:]);return q
def digest(raw):return hashlib.sha256(raw).hexdigest()
def project(root,name,files,roots=('main.portal','test.portal')):
 root.mkdir()
 for n,src in files.items():(root/n).write_bytes(src.encode())
 (root/'portal.json').write_text(json.dumps({'name':name,'edition':'graph-v1','entry':roots[0],'tests':list(roots[1:])}))
def pins(root):return {p.name:digest(p.read_bytes()) for p in root.iterdir() if p.suffix=='.portal' or p.name=='portal.json'}
def report(root,name,*opts,status=0):
 return json.loads(run([cli,'callers','--project',root,'--outgoing',name,'--format','compact',*opts],status).stdout)
with tempfile.TemporaryDirectory(prefix='portal-outgoing-') as tmp:
 d=P.Path(tmp)
 for a0 in apps:
  root=d/a0['name'];project(root,a0['name'],a0['files'])
  before=pins(root);q=report(root,a0['target'],'--module',a0['module'],'--depth','2','--include-source')
  assert q['schema']=='portal-outgoing-1' and q['status']=='ok' and q['root']==0 and not q['truncated'] and not q['frontier']
  assert q['revision']==digest(json.dumps(before,sort_keys=True,separators=(',',':')).encode())
  nodes={n['id']:n['path']+'::'+n['name'] for n in q['nodes']};assert set(nodes.values())==set(a0['declarations'])
  for n in q['nodes']:
   key=nodes[n['id']];span=n['declaration'];raw=(root/n['path']).read_bytes()
   assert raw[span['startByte']:span['endByte']].decode()==a0['declarations'][key]==n['source']
   assert n['sha256']==before[n['path']] and n['roots']==['main.portal','test.portal'] and n['rootCount']==2
  def site_names(e):return tuple(sorted(s['spelling'] for s in e['sites']))
  assert {(nodes[e['fromNode']],nodes[e['toNode']],e['kind'],site_names(e)) for e in q['edges']}=={(x,y,k,tuple(sorted(z))) for x,y,k,z in a0['edges']}
  assert {(nodes[e['fromNode']],e['kind'],e['symbol'],site_names(e)) for e in q['boundaries']}=={(x,k,y,tuple(sorted(z))) for x,k,y,z in a0['boundaries']}
  for e in q['edges']+q['boundaries']:
   path=q['nodes'][e['fromNode']]['path'];raw=(root/path).read_bytes()
   assert e['siteCount']==len(e['sites'])
   for s in e['sites']:
    assert raw[s['startByte']:s['endByte']].decode()==s['spelling'].split('::')[-1]
    assert s['roots']==['main.portal','test.portal'] and s['rootCount']==2
  no_source=report(root,a0['target'],'--depth','0');assert len(no_source['nodes'])==1 and 'source' not in no_source['nodes'][0] and not no_source['edges'] and no_source['frontier'][0]['distinctTargets']==3
  ambiguous='rate' if a0['name']=='inventory' else 'transform'
  q=report(root,ambiguous,status=2);assert q['status']=='ambiguous' and len(q['definitions'])==2
  chosen='retail.portal' if a0['name']=='inventory' else 'north.portal'
  q=report(root,ambiguous,'--module',chosen,'--depth','1');assert q['status']=='ok' and q['nodes'][0]['path']==chosen
  assert report(root,'next_missing_function',status=2)['status']=='not-found'
  assert report(root,a0['target'],'--module',a0['module'],'--depth','2','--include-source')==report(root,a0['target'],'--module',a0['module'],'--depth','2','--include-source')
  if baseline:
   opts=['callers','--project',root,'--format','compact']
   for rest,status in [([ambiguous],2),(['--module',chosen,ambiguous],0),(['--batch',a0['target'],'positive' if a0['name']=='inventory' else 'offset','retain' if a0['name']=='inventory' else 'apply'],0)]:
    old=run([baseline,*opts,*rest],status);new=run([cli,*opts,*rest],status);assert (old.stdout,old.stderr)==(new.stdout,new.stderr)
  assert pins(root)==before
  src=root/'main.portal';cmd=['compiler','--edition','graph-v1','emit-c',src,'--source-root',root]
  c=run([cli,*cmd]).stdout
  if baseline:assert run([baseline,*cmd]).stdout==c
  bin=root/'native';run([cli,'compiler','--edition','graph-v1','build',src,'--source-root',root,'--cc',a.cc,'-o',bin]);assert run([bin]).stdout==a0['oracle'].encode()
 # Depth/body/sites/node/root preview limits are explicit, never hidden.
 root=d/'too-many-nodes';source='\n'.join('fn f'+str(i)+'()->i64{return 0;}' for i in range(130))+'\nfn main()->i64{'+''.join('let x'+str(i)+':i64=f'+str(i)+'();' for i in range(130))+'return 0;}'
 project(root,'node-bounds',{'main.portal':source},('main.portal',));q=report(root,'main','--depth','1')
 assert len(q['nodes'])==128 and q['truncated'] and q['omissions']['nodeLimit'] and q['frontier'][0]['distinctTargets']==3
 root=d/'too-many-sites';source='fn f()->i64{return 0;}\nfn main()->i64{'+''.join('let x'+str(i)+':i64=f();' for i in range(600))+'return 0;}'
 project(root,'site-bounds',{'main.portal':source},('main.portal',));q=report(root,'main','--depth','1')
 assert q['truncated'] and q['edges'][0]['siteCount']==600 and len(q['edges'][0]['sites'])==512 and q['omissions']['sites']==88
 root=d/'too-much-source';source='fn main()->i64{\n//'+('a'*70000)+'\nreturn 0;}'
 project(root,'body-bounds',{'main.portal':source},('main.portal',));q=report(root,'main','--depth','0','--include-source')
 assert q['truncated'] and q['nodes'][0]['sourceOmitted'] and 'source' not in q['nodes'][0] and q['nodes'][0]['declaration']['endByte']==len(source.encode())
 root=d/'many-roots';files={'lib.portal':'pub fn f()->i64{return 0;}'}
 roots=[f'root{i}.portal' for i in range(17)];files.update({n:'use "lib.portal" as lib;fn main()->i64{return lib::f();}' for n in roots})
 project(root,'root-bounds',files,roots);q=report(root,'f','--depth','0')
 assert q['truncated'] and q['nodes'][0]['rootCount']==17 and len(q['nodes'][0]['roots'])==16
 # Invalid query options must fail, without silently changing ordinary callers.
 run([cli,'callers','--project',root,'--outgoing','--batch','f'],2)
 run([cli,'callers','--project',root,'--depth','1','f'],2)
 run([cli,'callers','--project',root,'--outgoing','f','--depth','5'],2)
 print('Outgoing source slices: exact declaration/site/identity oracle, lexical callback boundary, deterministic revision, bounded preview, old callers parity and two native programs PASS')
