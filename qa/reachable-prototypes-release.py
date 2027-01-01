#!/usr/bin/env python3
"""Focused installed RC53 opt-in prototype optimization and managed rollback."""
import argparse,hashlib,json,os,pathlib,subprocess,tempfile,time
R=pathlib.Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--kit',type=pathlib.Path,required=True);p.add_argument('--baseline-kit',type=pathlib.Path,required=True);p.add_argument('--python',type=pathlib.Path,required=True);p.add_argument('--cc',type=pathlib.Path,action='append',required=True);p.add_argument('--out',type=pathlib.Path,required=True);a=p.parse_args()
 kit=a.kit.resolve(strict=True);baseline=a.baseline_kit.resolve(strict=True);py=a.python.resolve(strict=True);drivers=[c.resolve(strict=True) for c in a.cc];assert not a.out.exists()
 version=json.loads((kit/'DEPENDENCIES.json').read_text())['kit'];assert version=='1.22.0-rc.53';manifest=sha(kit/'compiler/bundle/SHA256SUMS');assert manifest==sha(R/'kit/compiler/bundle/SHA256SUMS')
 report={'schema':1,'scope':'Focused RC53 installed reachable prototype opt-in source/image, ordinary and graph-v1, normal managed rollback; no held-out inputs','source_manifest_sha256':manifest,'cohorts':[]}
 def save():a.out.write_text(json.dumps(report,indent=2)+'\n')
 with tempfile.TemporaryDirectory(prefix='portal-rc53-release-') as td:
  w=pathlib.Path(td);env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1');env.pop('PORTAL_INCREMENTAL_PROTOTYPES',None)
  shim=w/'bin';shim.mkdir();(shim/'python3').symlink_to(py);env['PATH']=str(shim)+os.pathsep+env['PATH']
  def run(*args,mode=False,cwd=w,failed=False):
   q=dict(env);q.update({'PORTAL_INCREMENTAL_PROTOTYPES':'reachable'} if mode else {})
   z=subprocess.run(list(map(str,args)),cwd=cwd,env=q,capture_output=True,text=True,timeout=120)
   assert (z.returncode!=0)==failed,(args,z.returncode,z.stdout[-1500:],z.stderr[-2000:])
   return z
  def jsonrun(*args):return json.loads(run(*args).stdout)
  def receipt(z):
   return next(json.loads(l) for l in z.stdout.splitlines() if l.startswith('{') and 'compiled' in l)
  def write(d,files):
   d.mkdir(parents=True,exist_ok=True)
   for n,s in files.items():
    f=d/n
    if not f.exists() or f.read_text()!=s:f.write_text(s)
  def objects(cache):return {x.name:sha(x) for x in sorted(cache.glob('*.o'))}
  def native(exe,expect,cwd):
   z=run(exe,cwd=cwd);assert z.stdout==expect and not z.stderr
   return sha(exe)
  # This open, ordinary development application is independent of the private
  # evaluator; its arithmetic is explicit and all inputs are in this script.
  t={'model.portal':'record Ticket{units:i64;}\nfn make_ticket(n:i64)->Ticket{return Ticket(n);}\n',
     'calc.portal':'use "model.portal";\nfn rate(n:i64)->i64{return n*3;}\nfn quote(t:Ticket)->i64{return rate(t.units)+1;}\n',
     'account.portal':'use "calc.portal";\nfn account(n:i64)->i64{return quote(make_ticket(n))+4;}\n',
     'flags.portal':'fn flags(n:i64)->i64{return n%7;}\n',
     'audit.portal':'fn audit(n:i64)->i64{return n*2+9;}\n',
     'main.portal':'use "account.portal";\nuse "flags.portal";\nuse "audit.portal";\nfn main()->i64{let n:i64=11;print_i64(account(n)+flags(n)+audit(n));return 0;}\n'}
  local=dict(t);local['calc.portal']=local['calc.portal'].replace('rate(n:i64)','rate(n:i64,m:i64)').replace('n*3','n*m').replace('rate(t.units)','rate(t.units,3)')
  export=dict(local);export['calc.portal']=export['calc.portal'].replace('quote(t:Ticket)','quote(t:Ticket,fee:i64)').replace('rate(t.units,3)+1','rate(t.units,3)+fee');export['account.portal']=export['account.portal'].replace('quote(make_ticket(n))','quote(make_ticket(n),1)')
  layout=dict(export);layout['model.portal']=layout['model.portal'].replace('units:i64;','units:i64;priority:i64;').replace('Ticket(n)','Ticket(n,0)')
  bad=dict(layout);bad['account.portal']=bad['account.portal'].replace('quote(make_ticket(n),1)','quote(make_ticket(n))')
  g={'work.portal':'fn lift(n:i64)->i64{return n+2;}\npub fn square(n:i64)->i64{return lift(n)*lift(n);}\n',
     'fold.portal':'use "work.portal" as work;\npub fn folded()->i64{let v:vec<i64>=vec_new<i64>();push(v,1);push(v,3);push(v,4);let out:vec<i64>=parallel_map(v,work::square,2);return get(out,0)+get(out,1)+get(out,2);}\n',
     'other.portal':'pub fn surcharge(n:i64)->i64{return n*2;}\n',
     'main.portal':'use "fold.portal" as fold;\nuse "other.portal" as other;\nfn main()->i64{print_i64(fold::folded()+other::surcharge(5));return 0;}\n',
     'portal.json':'{"name":"workers","edition":"graph-v1","entry":"main.portal","tests":[]}\n'}
  g2=dict(g);g2['work.portal']=g2['work.portal'].replace('lift(n:i64)','lift(n:i64,extra:i64)').replace('n+2','n+extra').replace('lift(n)','lift(n,2)')
  # Install stock source first; keep its exact slot path across upgrade.
  home=w/'managed';run(py,'-B',baseline/'install.py',home,'--doctor');old=(home/'current').resolve();stock=old/'bin/portal';old_id=old.name
  old_identity=jsonrun(stock,'--version','--json');assert old_identity['compiler']=='1.22.0-rc.52'
  run(py,'-B',kit/'install.py',home,'--upgrade','--doctor');run(py,'-B',kit/'install.py',home,'--verify');new=(home/'current').resolve();new_id=new.name
  image=w/'image';run(py,'-B',kit/'install.py',image,'--doctor','--precompile');run(py,'-B',kit/'install.py',image,'--verify')
  for profile,h in [('source',home),('image',image)]:
   portal=h/'current/bin/portal';identity=jsonrun(portal,'--version','--json');assert identity['compiler']==identity['kit']==version and identity['source_sha256']==manifest and identity['image_present']==(profile=='image')
   for cc in drivers:
    start=time.monotonic();support=jsonrun(portal,'support','--cc',cc);assert support['ok'] and all(support[k]=='pass' for k in ['doctor','inventory','matrix'])
    doctor=jsonrun(portal,'doctor','--cc',cc);assert doctor['ordinary_native']==doctor['typed_callable_native']=='passed'
    d=w/(profile+'-'+support['driver']['family']);d.mkdir();s=d/'tickets';write(s,t)
    def ordinary(p,cache,exe,mode=False,failed=False):return run(p,'compiler','build',s/'main.portal','--source-root',s,'--incremental-dir',cache,'-o',exe,'--cc',cc,mode=mode,failed=failed,cwd=s)
    b=d/'stock';base_receipt=receipt(ordinary(stock,d/'stock-cache',b));base_hash=native(b,'73',s)
    exe=d/'default';default_receipt=receipt(ordinary(portal,d/'default-cache',exe));assert 'prototype_mode' not in default_receipt and native(exe,'73',s)==base_hash and objects(d/'default-cache')==objects(d/'stock-cache')
    exe=d/'reachable';cache=d/'reachable-cache';r0=receipt(ordinary(portal,cache,exe,True));assert r0['prototype_mode']=='reachable' and len(r0['compiled'])==7 and native(exe,'73',s)==base_hash
    warm=receipt(ordinary(portal,cache,exe,True));assert not warm['compiled'] and len(warm['reused'])==7
    write(s,local);r1=receipt(ordinary(portal,cache,exe,True));assert r1['compiled']==['calc.portal'] and native(exe,'73',s)==base_hash
    write(s,export);r2=receipt(ordinary(portal,cache,exe,True));assert set(r2['compiled'])=={'calc.portal','account.portal'};export_hash=native(exe,'73',s);sx=d/'stock-export';ordinary(stock,d/'stock-export-cache',sx);assert native(sx,'73',s)==export_hash
    write(s,layout);r3=receipt(ordinary(portal,cache,exe,True));assert len(r3['compiled'])==7
    last=native(exe,'73',s);prior=objects(cache);write(s,bad);ordinary(portal,cache,exe,True,True);assert sha(exe)==last and objects(cache)==prior
    write(s,layout);restored=receipt(ordinary(portal,cache,exe,True));assert not restored['compiled'] and native(exe,'73',s)==last
    gs=d/'graph-serial';gp=d/'graph-parallel';write(gs,g);write(gp,g)
    def graph(p,src,jobs,mode=True):return receipt(run(p,'--project',src,'build','--incremental','--jobs',jobs,'--cc',cc,mode=mode,cwd=src))
    r4=graph(portal,gs,1);r5=graph(portal,gp,2);assert r4['prototype_headers']==r5['prototype_headers'] and objects(gs/'.portal/graph-incremental')==objects(gp/'.portal/graph-incremental')
    gh=native(gs/'.portal/bin/workers','80',gs);assert native(gp/'.portal/bin/workers','80',gp)==gh
    # Worker callback declaration is in the common helper and remains usable
    # in both serial and concurrent native compilation.
    write(gs,g2);write(gp,g2);r6=graph(portal,gs,1);r7=graph(portal,gp,2);assert r6['compiled']==r7['compiled']==['work.portal'] and r6['prototype_headers']==r7['prototype_headers'] and objects(gs/'.portal/graph-incremental')==objects(gp/'.portal/graph-incremental') and native(gs/'.portal/bin/workers','80',gs)==native(gp/'.portal/bin/workers','80',gp)
    run(py,'-B',kit/'install.py',h,'--verify')
    report['cohorts'].append({'frontend':profile,'identity':identity,'support':support,'ordinary':{'default_exact_prior_keys_and_binary':True,'cold':len(r0['compiled']),'warm':len(warm['compiled']),'local':len(r1['compiled']),'exported':len(r2['compiled']),'layout':len(r3['compiled']),'bad_call_exact_retention':True},'graph':{'serial_parallel_exact_header_object_binary':True,'cold':len(r4['compiled']),'local':len(r6['compiled']),'callback_native_output':'80'},'installed_inventory_after_use':'pass','seconds':round(time.monotonic()-start,3)});save();print(profile,support['driver']['family'],'passed',flush=True)
  # Managed rollback on exact source home, prior RC52 ignores opt-in env.
  s=w/'lifecycle';write(s,t);exe=w/'life-bin';cache=w/'life-cache';cc=drivers[0]
  args=['compiler','build',s/'main.portal','--source-root',s,'--incremental-dir',cache,'-o',exe,'--cc',cc]
  first=receipt(run(home/'current/bin/portal',*args,mode=True,cwd=s));assert first['prototype_mode']=='reachable';prior=native(exe,'73',s);reachable_keys=objects(cache)
  run(py,'-B',kit/'install.py',home,'--rollback',old_id);run(py,'-B',kit/'install.py',home,'--verify');assert jsonrun(home/'current/bin/portal','--version','--json')==old_identity
  back=receipt(run(home/'current/bin/portal',*args,mode=True,cwd=s));assert 'prototype_mode' not in back and native(exe,'73',s)==prior and set(reachable_keys)<=set(objects(cache))
  run(py,'-B',kit/'install.py',home,'--use',new_id);run(py,'-B',kit/'install.py',home,'--verify');again=receipt(run(home/'current/bin/portal',*args,mode=True,cwd=s));assert again['prototype_mode']=='reachable' and not again['compiled'] and native(exe,'73',s)==prior and jsonrun(home/'current/bin/portal','--version','--json')['source_sha256']==manifest
  report['managed_lifecycle']={'prior':'1.22.0-rc.52','new':version,'upgrade_rollback_reselect':'passed','same_native_binary':True,'distinct_profile_keys':True,'candidate_reselect_warm_reuse':True};save();print('managed lifecycle passed',flush=True)
if __name__=='__main__':main()
