"""Actual structured generic inference evidence and manifest-order project grouping."""
import argparse,hashlib,json,pathlib as P,subprocess as S,tempfile
p=argparse.ArgumentParser();p.add_argument('--portal',type=P.Path,required=True);p.add_argument('--baseline',type=P.Path);p.add_argument('--cc',default='gcc');a=p.parse_args()
cli=a.portal.resolve();baseline=a.baseline.resolve() if a.baseline else None;fixtures=json.loads(P.Path(__file__).with_name('fixtures.json').read_text())
def run(args,status=0):
 q=S.run([str(x) for x in args],capture_output=True,timeout=120)
 assert q.returncode==status,(args,q.returncode,q.stdout[-2500:],q.stderr[-2500:]);return q
def materialize(root,files):
 root.mkdir()
 for n,src in files.items():(root/n).write_bytes(src.encode())
def snap(root):return {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob('*') if p.is_file() and p.suffix in ('.portal','.json')}
def assist(root,entry,callee,mode):
 path=root/entry;before=snap(root);opts={'ordinary':[],'graph':['--edition','graph-v1'],'typed':['--callables']}[mode]
 args=[cli,'assist',*opts,'--source-root',root,'--cc',a.cc]
 full=json.loads(run([*args,path],1).stdout);compact=json.loads(run([*args,'--compact',path],1).stdout)
 assert not full['ok'] and full['repair'] is None and full['checks']==1
 assert not compact['ok'] and 'patch' not in compact
 f=full['diagnostics'][0];c=compact['error'];g=c['generic']
 assert f['code']==c['code']=='generic.inference' and g['schema']=='portal.generic-inference/1'
 assert P.Path(f['path']).relative_to(root).as_posix()==c['file']
 assert [f['startByte'],f['endByte']]==c['span'] and f['precision']=='token'
 assert (root/c['file']).read_bytes()[slice(*c['span'])]==callee.encode()
 decl=dict(f['generic']['declaration']);decl['file']=str(P.Path(decl.pop('path')).relative_to(root))
 assert g=={**f['generic'],'declaration':decl}
 assert snap(root)==before
 return c
def group(root,names):
 (root/'portal.json').write_text(json.dumps({'name':'generic-evidence','edition':'graph-v1','entry':names[0],'tests':names[1:]}));before=snap(root)
 args=['--project',root,'check','--diagnostics','json','--cc',a.cc]
 serial=run([cli,*args],1);parallel=run([cli,'fast','--roots','4',*args],1)
 assert (serial.stdout,serial.stderr)==(parallel.stdout,parallel.stderr)
 q=json.loads(serial.stdout);assert not q['ok'] and [x['file'] for x in q['roots']]==names
 assert snap(root)==before
 return q
with tempfile.TemporaryDirectory(prefix='portal-generic-evidence-') as tmp:
 d=P.Path(tmp);shared=d/'shared';materialize(shared,fixtures['shared'])
 err=assist(shared,'main.portal','choose','ordinary');e=err['generic']
 assert err['file']=='inventory.portal' and e['declaration']['file']=='common.portal' and e['callee']=='common::choose'
 assert e['reason']=='conflict' and e['typeParameter']=='T' and e['priorArgument']==1 and e['argument']==2
 assert e['priorType']=='i64' and e['actualType']=='str' and e['arguments'][2]['status']=='unchecked'
 assert e['bindings']==[{'parameter':'T','type':'i64','argument':1}] and e['enclosingTypeArguments']==[]
 q=group(shared,['main.portal','test.portal','healthy.portal'])
 assert len(q['diagnostics'])==1 and [x.get('cause') for x in q['roots']]==[0,0,None]
 assert q['roots'][-1]['ok'] and q['diagnostics'][0]['generic']==e and q['diagnostics'][0]['span']==err['span']
 distinct=d/'distinct';materialize(distinct,fixtures['distinct'])
 i=assist(distinct,'alpha.portal','choose','graph');s=assist(distinct,'beta.portal','choose','graph')
 assert i['file']==s['file']=='shop.portal' and i['span']==s['span']
 assert i['generic']['priorType']=='i64' and s['generic']['priorType']=='str'
 assert i['generic']['enclosingTypeArguments']==[{'parameter':'U','type':'i64'}]
 assert s['generic']['enclosingTypeArguments']==[{'parameter':'U','type':'str'}]
 q=group(distinct,['alpha.portal','beta.portal','gamma.portal','delta.portal'])
 assert len(q['diagnostics'])==2 and [x.get('cause') for x in q['roots']]==[0,1,0,None] and q['roots'][-1]['ok']
 assert q['diagnostics'][0]['generic']==i['generic'] and q['diagnostics'][1]['generic']==s['generic']
 truncated=d/'truncated';materialize(truncated,fixtures['truncated'])
 q=group(truncated,['alpha.portal','beta.portal'])
 assert len(q['diagnostics'])==2 and [x['cause'] for x in q['roots']]==[0,1]
 assert all(x['generic']['truncated'] and x['generic']['argument']==20 for x in q['diagnostics'])
 for f in fixtures['controls']:
  root=d/f['name'];materialize(root,f['files'])
  for mode in (['typed','graph'] if f.get('typed') else ['ordinary','graph']):
   g=assist(root,'main.portal',f['callee'],mode)['generic'];assert g['reason']==f['reason']
   assert g['declaration']['file']=='base.portal'
   if f['name']=='missing':assert g['arguments']==[{'index':1,'status':'notNeeded','type':None}] and g['missingTypeParameters']==['T'] and g['returnType']=='result<T>'
   if f['name']=='unknown':assert g['arguments']==[{'index':1,'status':'unknown','type':None}]
   if f['name']=='shape':assert g['formalType']=='vec<T>' and g['actualType']=='i64' and g['argument']==1
   if f['name']=='arity':assert g['expectedArgumentCount']==2 and g['actualArgumentCount']==1 and g['arguments'][0]['status']=='unchecked'
   if f['name']=='nominal':assert g['priorType'].endswith('_Task') and g['actualType'].endswith('_Task') and g['priorType']!=g['actualType']
   if f['name']=='bounded':assert g['truncated'] and len(g['arguments'])==16 and g['argument']==20 and g['priorArgument']==1 and g['actualType']=='str'
   if f['name']=='typed_callable':
    assert g['parameters'][0]['displayType']=='fn(T)->U' and g['arguments'][0]['displayType']=='fn(i64)->str'
    assert g['bindings']==[{'parameter':'T','type':'i64','argument':1},{'parameter':'U','type':'str','argument':1}]
 # Existing diagnostics: direct check signature and verified typo unchanged.
 old=d/'old';materialize(old,{'main.portal':'fn main()->i64{print(7);return 0;}'})
 r=json.loads(run([cli,'assist','--compact',old/'main.portal'],1).stdout)['error']
 assert r['code']=='type.mismatch' and r['call']['name']=='print' and 'generic' not in r
 (old/'main.portal').write_text('fn main()->i64{pritn("ok");return 0;}')
 r=json.loads(run([cli,'assist','--compact',old/'main.portal'],1).stdout)
 assert r['verified']=='check' and r['patch']['main.portal']['edits'][0]['new']=='print'
 # Actual checked and native corrected ordinary workflows, no optimizer/runtime changes.
 for name,files,module,original,corrected,entry,expected in [
  ('inventory-good',fixtures['shared'],'inventory.portal','common::choose(n,"wrong",true)','common::choose(n,4,true)','use "inventory.portal" as inv;fn main()->i64{print_i64(inv::total(3));return 0;}','é3'),
  ('shop-good',fixtures['distinct'],'shop.portal','choices::choose(x,1u8)','choices::choose(x,x)','use "shop.portal" as shop;fn main()->i64{let x:str=shop::process("ready");print(x);return 0;}','ready')]:
  root=d/name;f=dict(files);f[module]=f[module].replace(original,corrected);f['main.portal']=entry;materialize(root,f)
  src=root/'main.portal';args=['compiler','--edition','graph-v1','emit-c',src,'--source-root',root]
  new=run([cli,*args]).stdout
  if baseline:assert run([baseline,*args]).stdout==new
  out=root/'app';run([cli,'compiler','--edition','graph-v1','build',src,'--source-root',root,'--cc',a.cc,'-o',out])
  assert run([out]).stdout==expected.encode()
 print('Structured generic evidence: full/compact, genuine typed callable, exact shared/different roots and no truncation grouping, existing diagnostic/repair and corrected native applications PASS')
