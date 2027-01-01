#!/usr/bin/env python3
"""Focused installed RC54 nominal payload-record composition and lifecycle."""
import argparse,hashlib,json,os,pathlib,subprocess,tempfile,time
R=pathlib.Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--kit',type=pathlib.Path,required=True);p.add_argument('--baseline-kit',type=pathlib.Path,required=True);p.add_argument('--python',type=pathlib.Path,required=True);p.add_argument('--cc',type=pathlib.Path,action='append',required=True);p.add_argument('--out',type=pathlib.Path,required=True);a=p.parse_args()
 kit=a.kit.resolve(strict=True);baseline=a.baseline_kit.resolve(strict=True);py=a.python.resolve(strict=True);drivers=[c.resolve(strict=True) for c in a.cc];assert not a.out.exists()
 version=json.loads((kit/'DEPENDENCIES.json').read_text())['kit'];assert version=='1.22.0-rc.54';manifest=sha(kit/'compiler/bundle/SHA256SUMS');assert manifest==sha(R/'kit/compiler/bundle/SHA256SUMS')
 report={'schema':1,'scope':'Focused installed RC54 ordinary record fields of payload enums across public modules, source/image and native managed rollback; no held-out inputs','source_manifest_sha256':manifest,'cohorts':[]}
 def save():a.out.write_text(json.dumps(report,indent=2)+'\n')
 modes={'ordinary':[],'typed':['--callables'],'graph':['--edition','graph-v1']}
 with tempfile.TemporaryDirectory(prefix='portal-rc54-release-') as td:
  w=pathlib.Path(td);env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1');env.pop('PORTAL_INCREMENTAL_PROTOTYPES',None)
  shim=w/'bin';shim.mkdir();(shim/'python3').symlink_to(py);env['PATH']=str(shim)+os.pathsep+env['PATH']
  def run(*args,cwd=w,failed=False,optin=False):
   e=dict(env);e.update({'PORTAL_INCREMENTAL_PROTOTYPES':'reachable'} if optin else {})
   q=subprocess.run(list(map(str,args)),cwd=cwd,env=e,capture_output=True,text=True,timeout=120)
   assert (q.returncode!=0)==failed and 'Traceback' not in q.stderr,(args,q.returncode,q.stdout[-1200:],q.stderr[-2000:])
   return q
  def jsonrun(*args):return json.loads(run(*args).stdout)
  def compiler(portal,mode,command,src,*args,**kwargs):
   return run(portal,'compiler',*modes[mode],command,src,'--source-root',src.parent,*args,**kwargs)
  def native(exe,expect):
   q=run(exe);assert q.stdout==expect and not q.stderr
   return sha(exe)
  def write(d,files):
   d.mkdir(parents=True,exist_ok=True)
   for n,s in files.items():
    f=d/n
    if not f.exists() or f.read_text()!=s:f.write_text(s)
  # Public release-owned application, arithmetic/text oracle visible here.
  shared='pub record Details{sku:str;count:i64;}pub enum Event{Idle;Failed(str);Ready(Details);}pub fn make(n:i64)->Event{arena{return Event::Ready(Details(concat("crate-",i64_text(n)),n));}}pub fn label(event:Event)->str{match event{Event::Idle{return "idle";}Event::Failed(s){return s;}Event::Ready(r){return r.sku;}}}'
  work='use "state.portal" as state;pub record Work{id:i64;event:state::Event;}pub record Envelope{work:Work;trace:str;}pub fn open_work(n:i64)->Envelope{arena{return Envelope(Work(n,state::make(n)),concat("trace-",i64_text(n)));}}pub fn checked(n:i64)->result<Envelope>{if n<0{return err<Envelope>("invalid");}arena{return ok<Envelope>(Envelope(Work(n,state::Event::Failed(concat("bad-",i64_text(n)))),"trace-failed"));}}pub fn active(n:i64)->state::Event{arena{let x:Envelope=open_work(n);return x.work.event;}}'
  entry='use "state.portal" as state;use "work.portal" as work;use "work.portal" as same;fn main()->i64{let original:same::Envelope=work::open_work(7);var copy:work::Envelope=original;copy.work.event=state::Event::Failed("replaced");print(state::label(original.work.event));print(":");print(original.trace);print(":");print(state::label(copy.work.event));print(":");let result:result<work::Envelope>=work::checked(9);if !is_ok(result){return 1;}print(state::label(value(result).work.event));print(":");print(value(result).trace);print(":");print(state::label(work::active(13)));let rejected:result<work::Envelope>=work::checked(-1);if is_ok(rejected){return 2;}print(":");print(error(rejected));return 0;}'
  expected='crate-7:trace-7:replaced:bad-9:trace-failed:crate-13:invalid'
  oldentry='use "state.portal" as state;use "state.portal" as same;fn main()->i64{let e:same::Event=state::make(7);print(state::label(e));let v:vec<state::Event>=vec_new<state::Event>();push(v,same::Event::Failed("bad"));print(":");print(state::label(value(try_pop(v))));return 0;}'
  def typed(s):return s.replace('fn main()->i64{','fn add(k:i64)->fn(i64)->i64{return lambda(k)(n:i64)->i64{return k+n;};}fn main()->i64{let transform:fn(i64)->i64=add(0);').replace('make(7)','make(transform(7))').replace('open_work(7)','open_work(transform(7))')
  home=w/'managed';run(py,'-B',baseline/'install.py',home,'--doctor');old=(home/'current').resolve();stock=old/'bin/portal';old_id=old.name;old_identity=jsonrun(stock,'--version','--json');assert old_identity['compiler']=='1.22.0-rc.53'
  run(py,'-B',kit/'install.py',home,'--upgrade','--doctor');run(py,'-B',kit/'install.py',home,'--verify');new=(home/'current').resolve()
  image=w/'image';run(py,'-B',kit/'install.py',image,'--precompile','--doctor');run(py,'-B',kit/'install.py',image,'--verify')
  for profile,h in [('source',home),('image',image)]:
   portal=h/'current/bin/portal';identity=jsonrun(portal,'--version','--json');assert identity['compiler']==identity['kit']==version and identity['source_sha256']==manifest and identity['image_present']==(profile=='image')
   for cc in drivers:
    start=time.monotonic();support=jsonrun(portal,'support','--cc',cc);assert support['ok'] and all(support[k]=='pass' for k in ['doctor','inventory','matrix'])
    doctor=jsonrun(portal,'doctor','--cc',cc);assert doctor['ordinary_native']==doctor['typed_callable_native']=='passed'
    d=w/(profile+'-'+support['driver']['family']);d.mkdir();exe=d/'app';counts={}
    for mode in modes:
     s=d/(mode+'-new');write(s,{'state.portal':shared,'work.portal':work,'main.portal':typed(entry) if mode=='typed' else entry});src=s/'main.portal'
     compiler(portal,mode,'build',src,'--cc',cc,'-o',exe);native(exe,expected)
     o=d/(mode+'-legacy');write(o,{'state.portal':shared,'main.portal':typed(oldentry) if mode=='typed' else oldentry});legacy=o/'main.portal'
     assert compiler(stock,mode,'emit-c',legacy).stdout==compiler(portal,mode,'emit-c',legacy).stdout
     compiler(stock,mode,'build',legacy,'--cc',cc,'-o',exe);old_binary=native(exe,'crate-7:bad')
     compiler(portal,mode,'build',legacy,'--cc',cc,'-o',exe);assert native(exe,'crate-7:bad')==old_binary
     negative={'cycle':'record R{e:E;}enum E{A;B(R);}fn main()->i64{return 0;}','record-container':'enum E{A;B(str);}record R{e:E;}fn main()->i64{let v:vec<R>=vec_new<R>();return 0;}','outer-arena':'enum E{A;B(str);}record R{e:E;}fn main()->i64{var r:R=R(E::A);arena{r.e=E::B(concat("bad","escape"));}return 0;}','worker':'enum E{A;B(str);}record R{e:E;}fn worker(n:i64)->i64{let r:R=R(E::B(i64_text(n)));return n;}fn main()->i64{let v:vec<i64>=vec_new<i64>();push(v,1);let out:vec<i64>=parallel_map(v,worker,2);return 0;}'}
     for name,code in negative.items():
      q=d/(mode+'-'+name+'.portal');q.write_text(code);before=sha(exe);compiler(portal,mode,'build',q,'--cc',cc,'-o',exe,failed=True);assert sha(exe)==before
     counts[mode]={'new_native':'pass','prior_C_and_binary_identical':True,'negative_preserved_binary':len(negative)}
    # Current RC53 prototype optimizer must retain common layout invalidation.
    s=d/'incremental';write(s,{'state.portal':shared,'work.portal':work,'main.portal':entry});src=s/'main.portal';cache=d/'objects'
    def inc():return json.loads(compiler(portal,'graph','build',src,'--incremental-dir',cache,'--cc',cc,'-o',exe,optin=True).stdout)
    cold=inc();warm=inc();assert cold['prototype_mode']==warm['prototype_mode']=='reachable' and len(cold['compiled'])==3 and not warm['compiled']
    (s/'state.portal').write_text(shared.replace('sku:str;count:i64;','sku:str;count:i64;urgent:i64;').replace('i64_text(n)),n)','i64_text(n)),n,0)'))
    layout=inc();assert len(layout['compiled'])==3;native(exe,expected)
    run(py,'-B',kit/'install.py',h,'--verify')
    report['cohorts'].append({'frontend':profile,'identity':identity,'support':support,'modes':counts,'incremental_reachable_common_layout':{'cold':3,'warm':0,'layout':3},'inventory_after_use':'pass','seconds':round(time.monotonic()-start,3)});save();print(profile,support['driver']['family'],'passed',flush=True)
  # Managed rollback must refuse new composition before replacing prior output.
  s=w/'lifecycle';write(s,{'state.portal':shared,'work.portal':work,'main.portal':entry});exe=w/'life-app';src=s/'main.portal';cc=drivers[0]
  compiler(home/'current/bin/portal','ordinary','build',src,'--cc',cc,'-o',exe);before=native(exe,expected)
  run(py,'-B',kit/'install.py',home,'--rollback',old_id);run(py,'-B',kit/'install.py',home,'--verify');assert jsonrun(home/'current/bin/portal','--version','--json')==old_identity
  compiler(home/'current/bin/portal','ordinary','build',src,'--cc',cc,'-o',exe,failed=True);assert sha(exe)==before and native(exe,expected)==before
  run(py,'-B',kit/'install.py',home,'--use',new.name);run(py,'-B',kit/'install.py',home,'--verify');compiler(home/'current/bin/portal','ordinary','build',src,'--cc',cc,'-o',exe);assert native(exe,expected)==before
  report['managed_lifecycle']={'prior':'1.22.0-rc.53','new':version,'upgrade_rollback_reselect':'passed','prior_rejects_new_source_preserves_exact_artifact':True,'reselect_exact_native_binary':True};save();print('managed lifecycle passed',flush=True)
if __name__=='__main__':main()
