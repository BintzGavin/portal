#!/usr/bin/env python3
"""Installed RC56 disposable native PCH, public synthetic applications only."""
import argparse,hashlib,json,os,pathlib,subprocess,tempfile,time
R=pathlib.Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--kit',type=pathlib.Path,required=True);p.add_argument('--baseline-kit',type=pathlib.Path,required=True);p.add_argument('--python',type=pathlib.Path,required=True);p.add_argument('--cc',type=pathlib.Path,action='append',required=True);p.add_argument('--out',type=pathlib.Path,required=True);a=p.parse_args()
 kit=a.kit.resolve(strict=True);baseline=a.baseline_kit.resolve(strict=True);py=a.python.resolve(strict=True);drivers=[x.resolve(strict=True) for x in a.cc];assert not a.out.exists()
 version='1.22.0-rc.56';manifest=sha(kit/'compiler/bundle/SHA256SUMS');assert manifest==sha(R/'kit/compiler/bundle/SHA256SUMS')
 report={'schema':1,'scope':'Installed RC56 fresh native common header; public application, source/image, real serial and ordinary parallel fallback, managed rollback','version':version,'source_manifest_sha256':manifest,'cohorts':[]}
 def save():a.out.write_text(json.dumps(report,indent=2)+'\n')
 # An ordinary multi-module order settlement with a direct imported map
 # capability retained from RC55. No private evaluator source or data.
 base={
  'main.portal':'use "service.portal" as service;use "rules.portal" as rules;fn main()->i64{print_i64(service::invoice(7,15)+rules::fee(7));return 0;}\n',
  'model.portal':'pub record Sale{qty:i64;unit:i64;}pub fn sale(q:i64,p:i64)->Sale{return Sale(q,p);}\n',
  'catalog.portal':'use "model.portal" as model;pub fn gross(s:model::Sale)->i64{return s.qty*s.unit;}\n',
  'discount.portal':'pub fn discount(q:i64)->i64{if q>=5{return 12;}return 0;}\n',
  'shipping.portal':'pub fn shipping(q:i64)->i64{return q*2;}\n',
  'ledger.portal':'enum Entry{Empty;Old(str);}pub fn adjustment()->i64{let m:map<i64,Entry>=map_new<i64,Entry>();arena{map_store(m,1,Entry::Old(concat("o","ld")));}let v:result<Entry>=map_find(m,1);map_store(m,1,Entry::Empty);match value(v){Entry::Empty{return 0;}Entry::Old(s){if eq(s,"old"){return 3;}return 0;}}}\n',
  'service.portal':'use "model.portal" as model;use "catalog.portal" as catalog;use "discount.portal" as discount;use "shipping.portal" as shipping;use "ledger.portal" as ledger;pub fn invoice(q:i64,p:i64)->i64{let net:i64=catalog::gross(model::sale(q,p))-discount::discount(q);return net+net/10+shipping::shipping(q)+ledger::adjustment();}\n',
  'rules.portal':'pub fn fee(n:i64)->i64{return n%3;}\n',
  'portal.json':'{"name":"orders","edition":"graph-v1","entry":"main.portal","tests":[]}\n'}
 body=dict(base);body['shipping.portal']=body['shipping.portal'].replace('q*2','q*3')
 layout=dict(body);layout['model.portal']=layout['model.portal'].replace('unit:i64;','unit:i64;category:i64;').replace('Sale(q,p)','Sale(q,p,0)')
 bad=dict(layout);bad['service.portal']=bad['service.portal'].replace('discount::discount(q)','discount::discount(true)')
 expected=lambda ship:str(105-12+(105-12)//10+7*ship+3+7%3)
 with tempfile.TemporaryDirectory(prefix='portal-rc56-release-') as td:
  w=pathlib.Path(td);env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1');env.pop('PORTAL_INCREMENTAL_HEADER',None);env.pop('PORTAL_INCREMENTAL_PROTOTYPES',None)
  shim=w/'bin';shim.mkdir();(shim/'python3').symlink_to(py);env['PATH']=str(shim)+os.pathsep+env['PATH']
  def run(*args,mode=False,cwd=w,failed=False):
   e=dict(env);e.update({'PORTAL_INCREMENTAL_HEADER':'pch'} if mode else {})
   q=subprocess.run(list(map(str,args)),cwd=cwd,env=e,capture_output=True,text=True,timeout=120)
   assert (q.returncode!=0)==failed and 'Traceback' not in q.stderr,(args,q.returncode,q.stderr[-1400:],q.stdout[-800:])
   return q
  def j(*args):return json.loads(run(*args).stdout)
  def receipt(q):return next(json.loads(l) for l in q.stdout.splitlines() if l.startswith('{') and 'compiled' in l)
  def write(d,files):
   d.mkdir(parents=True,exist_ok=True)
   for n,s in files.items():
    f=d/n
    if not f.exists() or f.read_text()!=s:f.write_text(s)
  def objects(cache):return {x.name:sha(x) for x in sorted(cache.glob('*.o'))}
  def native(exe,expect,cwd):
   q=run(exe,cwd=cwd);assert q.stdout==expect and not q.stderr,(q.stdout,q.stderr);return sha(exe)
  def verify_profile(q,n):
   assert q['pch_profile']=='fresh' and len(q['compiled'])==n
   assert len(q['pch_used'])==n and not q['pch_retry'] and 0<q['pch_bytes']<=32*1024*1024,q
  home=w/'managed';run(py,'-B',baseline/'install.py',home,'--doctor');old=(home/'current').resolve();stock=old/'bin/portal';old_id=j(stock,'--version','--json');assert old_id['compiler']=='1.22.0-rc.55'
  run(py,'-B',kit/'install.py',home,'--upgrade','--doctor');run(py,'-B',kit/'install.py',home,'--verify');new=(home/'current').resolve()
  image=w/'image';run(py,'-B',kit/'install.py',image,'--precompile','--doctor');run(py,'-B',kit/'install.py',image,'--verify')
  for profile,h in [('source',home),('image',image)]:
   portal=h/'current/bin/portal';identity=j(portal,'--version','--json');assert identity['compiler']==identity['kit']==version and identity['source_sha256']==manifest and identity['image_present']==(profile=='image')
   for cc in drivers:
    start=time.monotonic();support=j(portal,'support','--cc',cc);assert support['ok'] and all(support[k]=='pass' for k in ('doctor','inventory','matrix'))
    doctor=j(portal,'doctor','--cc',cc);assert doctor['ordinary_native']==doctor['typed_callable_native']=='passed'
    d=w/(profile+'-'+support['driver']['family']);d.mkdir()
    # Prior RC55 direct owning map generated C and native behavior retained.
    map_src=R/'qa/payload-map-fixtures/churn.portal';map_exe=d/'map'
    assert run(stock,'compiler','emit-c',map_src).stdout==run(portal,'compiler','emit-c',map_src).stdout
    run(portal,'compiler','build',map_src,'--cc',cc,'-o',map_exe);assert run(map_exe,100).stdout=='ok'
    modes={}
    for edition in ('ordinary','graph'):
     paths={x:d/(edition+'-'+x) for x in ('stock','default','pch')}
     for s in paths.values():write(s,base)
     def build(p,s,mode=False,failed=False,jobs=1):
      if edition=='ordinary':
       args=[p,'compiler','build',s/'main.portal','--source-root',s,'--incremental-dir',s/'objects','-o',s/'program','--cc',cc]
      else:
       args=[p,'--project',s,'build','--incremental','--jobs',jobs,'--cc',cc]
      q=run(*args,mode=mode,cwd=s,failed=failed)
      return None if failed else receipt(q)
     def exe(s):return s/'program' if edition=='ordinary' else s/'.portal/bin/orders'
     def cache(s):return s/'objects' if edition=='ordinary' else s/'.portal/graph-incremental'
     s0,sd,sp=(paths[x] for x in ('stock','default','pch'))
     prior=build(stock,s0);normal=build(portal,sd);n=len(prior['compiled']);assert n>=4 and 'pch_profile' not in normal
     assert native(exe(s0),expected(2),s0)==native(exe(sd),expected(2),sd) and objects(cache(s0))==objects(cache(sd))
     cold=build(portal,sp,True);verify_profile(cold,n)
     assert native(exe(sp),expected(2),sp)==native(exe(s0),expected(2),s0)
     assert sorted(objects(cache(sp)).values())==sorted(objects(cache(s0)).values()) and set(objects(cache(sp))).isdisjoint(objects(cache(s0)))
     warm=build(portal,sp,True);assert not warm['compiled'] and len(warm['reused'])==n and warm['pch_fallback']=='fewer-than-four-missing'
     for s in (s0,sp):write(s,body)
     b0=build(stock,s0);b1=build(portal,sp,True);assert b0['compiled']==b1['compiled']==['shipping.portal'] and b1['pch_fallback']=='fewer-than-four-missing'
     assert native(exe(s0),expected(3),s0)==native(exe(sp),expected(3),sp) and sorted(objects(cache(s0)).values())==sorted(objects(cache(sp)).values())
     for s in (s0,sp):write(s,layout)
     l0=build(stock,s0);l1=build(portal,sp,True);verify_profile(l1,n);assert len(l0['compiled'])==n
     last=native(exe(sp),expected(3),sp);last_objects=objects(cache(sp));assert last==native(exe(s0),expected(3),s0) and sorted(objects(cache(s0)).values())==sorted(last_objects.values())
     write(sp,bad);build(portal,sp,True,True);assert sha(exe(sp))==last and objects(cache(sp))==last_objects
     write(sp,layout);restore=build(portal,sp,True);assert not restore['compiled'] and native(exe(sp),expected(3),sp)==last
     write(sp,base);back=build(portal,sp,True);assert not back['compiled'] and native(exe(sp),expected(2),sp)==native(exe(sd),expected(2),sd)
     assert not list(cache(sp).rglob('*.gch')) and not list(cache(sp).rglob('*.pch'))
     mode_report={'default_prior_keys_binary_exact':True,'cold_objects':n,'actual_pch_cold':len(cold['pch_used']),'cold_pch_bytes':cold['pch_bytes'],'warm_reused':len(warm['reused']),'body_objects':len(b1['compiled']),'body_no_pch':True,'layout_actual_pch':len(l1['pch_used']),'layout_pch_bytes':l1['pch_bytes'],'bad_exact_binary_cache_retained':True,'restored_layout_reused':len(restore['reused']),'restored_original_reused':len(back['reused']),'all_native_and_complete_object_bytes_exact':True,'disposable_only':True}
     if edition=='graph':
      par=build(portal,sd,True,jobs=2);assert par['pch_profile']=='ordinary-fallback' and not par['compiled'] and len(par['reused'])==n and native(exe(sd),expected(2),sd)==native(exe(sp),expected(2),sp)
      mode_report['jobs2_existing_ordinary_cache_reused']=len(par['reused'])
     modes[edition]=mode_report
    run(py,'-B',kit/'install.py',h,'--verify');report['cohorts'].append({'profile':profile,'identity':identity,'support':support,'map_prior_generated_c_and_native':'pass','modes':modes,'inventory_after_use':'pass','seconds':round(time.monotonic()-start,3)});save();print(profile,support['driver']['family'],'passed',flush=True)
  life=w/'lifecycle';write(life,base);exe=life/'program';cache=life/'objects';cc=drivers[0];args=['compiler','build',life/'main.portal','--source-root',life,'--incremental-dir',cache,'-o',exe,'--cc',cc]
  first=receipt(run(home/'current/bin/portal',*args,mode=True,cwd=life));verify_profile(first,len(first['compiled']));prior=native(exe,expected(2),life);pch_objects=objects(cache)
  run(py,'-B',kit/'install.py',home,'--rollback',old.name);run(py,'-B',kit/'install.py',home,'--verify');assert j(home/'current/bin/portal','--version','--json')==old_id
  oldrun=receipt(run(home/'current/bin/portal',*args,mode=True,cwd=life));assert 'pch_profile' not in oldrun and native(exe,expected(2),life)==prior and set(pch_objects)<=set(objects(cache))
  run(py,'-B',kit/'install.py',home,'--use',new.name);run(py,'-B',kit/'install.py',home,'--verify');again=receipt(run(home/'current/bin/portal',*args,mode=True,cwd=life));assert again['pch_profile']=='fresh' and not again['compiled'] and native(exe,expected(2),life)==prior and j(home/'current/bin/portal','--version','--json')['source_sha256']==manifest
  report['managed_lifecycle']={'prior':'1.22.0-rc.55','new':version,'upgrade_rollback_reselect':'pass','same_native_binary':True,'distinct_profile_keys':True,'candidate_reselect_warm_reuse':len(again['reused'])};save();print('managed lifecycle passed',flush=True)
if __name__=='__main__':main()
