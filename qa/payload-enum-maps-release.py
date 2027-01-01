#!/usr/bin/env python3
"""Installed native owning enum map lifecycle, public synthetic fixtures only."""
import argparse,hashlib,json,os,pathlib,re,subprocess,tempfile,time
R=pathlib.Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('--kit',type=pathlib.Path,default=R/'kit');p.add_argument('--baseline-kit',type=pathlib.Path,required=True);p.add_argument('--python',type=pathlib.Path,required=True);p.add_argument('--cc',type=pathlib.Path,action='append',required=True);p.add_argument('--out',type=pathlib.Path,required=True);a=p.parse_args()
kit=a.kit.resolve();baseline=a.baseline_kit.resolve();py=a.python.resolve();drivers=[x.resolve() for x in a.cc];out=a.out.resolve()
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
version='1.22.0-rc.55';manifest=sha(kit/'compiler/bundle/SHA256SUMS')
report={'schema':1,'scope':'Installed direct nominal payload enum maps; native local source and image','version':version,'source_manifest_sha256':manifest,'cohorts':[]}
def save():out.write_text(json.dumps(report,indent=2)+'\n')
with tempfile.TemporaryDirectory(prefix='portal-rc55-release-') as td:
 w=pathlib.Path(td);env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1');env.pop('PORTAL_INCREMENTAL_PROTOTYPES',None);env.pop('PORTAL_INCREMENTAL_HEADER',None);shim=w/'bin';shim.mkdir();(shim/'python3').symlink_to(py);env['PATH']=str(shim)+os.pathsep+env['PATH']
 def run(*args,failed=False,e=None):
  q=subprocess.run(list(map(str,args)),cwd=w,env=e or env,capture_output=True,timeout=120)
  assert (q.returncode!=0)==failed and b'Traceback' not in q.stderr,(args,q.returncode,q.stderr[-1400:],q.stdout[-400:])
  return q
 def j(*args):return json.loads(run(*args).stdout)
 def comp(portal,mode,op,src,*args,**kw):return run(portal,'compiler',*mode,op,src,'--source-root',src.parent,*args,**kw)
 home=w/'managed';run(py,'-B',baseline/'install.py',home,'--doctor');old=(home/'current').resolve();stock=old/'bin/portal';oldidentity=j(stock,'--version','--json');run(py,'-B',kit/'install.py',home,'--upgrade','--doctor');run(py,'-B',kit/'install.py',home,'--verify');new=(home/'current').resolve()
 image=w/'image';run(py,'-B',kit/'install.py',image,'--precompile','--doctor');run(py,'-B',kit/'install.py',image,'--verify')
 src=R/'qa/payload-map-fixtures/churn.portal'
 legacy=w/'legacy.portal';legacy.write_text('record Entry{x:str;n:i64;}fn main()->i64{let m:map<Entry>=map_new<Entry>();map_store(m,"x",Entry("a",3));print(value(map_find(m,"x")).x);return 0;}')
 neg={'nested-record':'record R{e:E;}fn main()->i64{let m:map<R>=map_new<R>();return 0;}','nested-wrapper':'fn main()->i64{let m:map<result<E>>=map_new<result<E>>();return 0;}','nominal':'enum F{A;B(str);}fn main()->i64{let m:map<E>=map_new<E>();map_store(m,"a",F::B("x"));return 0;}','accumulator':'fn plus(a:E,b:i64)->E{return a;}fn main()->i64{let m:map<E>=map_new<E>();map_accumulate(m,"a",E::A,2,plus);return 0;}','escape':'fn get()->map<E>{arena{return map_new<E>();}}fn main()->i64{return 0;}'}
 modes={'ordinary':[],'typed':['--callables'],'graph':['--edition','graph-v1']}
 for profile,h in [('source',home),('image',image)]:
  portal=h/'current/bin/portal';identity=j(portal,'--version','--json');assert identity['compiler']==identity['kit']==version and identity['source_sha256']==manifest and identity['image_present']==(profile=='image')
  for cc in drivers:
   t=time.monotonic();support=j(portal,'support','--cc',cc);assert support['ok'] and all(support[k]=='pass' for k in ['doctor','inventory','matrix']);doctor=j(portal,'doctor','--cc',cc);assert doctor['ordinary_native']==doctor['typed_callable_native']=='passed'
   d=w/(profile+'-'+support['driver']['family']);d.mkdir();exe=d/'app';checked={}
   for name,mode in modes.items():
    comp(portal,mode,'build',src,'--cc',cc,'-o',exe)
    for n in [100,5000]:
     z=run(exe,n);assert z.stdout==b'ok' and not z.stderr
    c=d/(name+'.c');c.write_bytes(comp(portal,mode,'emit-c',src).stdout);track=d/(name+'-track');run(cc,'-O2','-DLT_TRACK','-I',h/'current/lib',c,'-o',track,'-lm','-pthread')
    peaks=[]
    for n in [100,5000]:
     z=run(track,n);assert z.stdout==b'ok';m=re.search(rb'tracked blocks=0 readers=0 peak_blocks=(\d+) allocation_calls=(\d+)',z.stderr);assert m,z.stderr;peaks.append([int(m[1]),int(m[2])])
    assert peaks[1][0]==peaks[0][0],peaks
    oldc=comp(stock,mode,'emit-c',legacy).stdout;assert oldc==comp(portal,mode,'emit-c',legacy).stdout
    binary=sha(exe)
    for k,code in neg.items():
     q=d/(name+'-'+k+'.portal');q.write_text('enum E{A;B(str);}'+code)
     comp(portal,mode,'build',q,'--cc',cc,'-o',exe,failed=True);assert sha(exe)==binary
    comp(stock,mode,'build',src,'--cc',cc,'-o',exe,failed=True);assert sha(exe)==binary
    checked[name]={'native_100_5000':'passed','tracked':peaks,'old_generated_c_identical':True,'negative_preserve_binary':len(neg)+1}
   # Imported enum layout changes invalidate old map storage ABI; cache/no output change on bad edit.
   s=d/'module';s.mkdir();state=s/'state.portal';main=s/'main.portal'
   state.write_text('pub record Row{x:str;}pub enum E{A;B(Row);}');main.write_text('use "state.portal" as s;fn main()->i64{let m:map<i64,s::E>=map_new<i64,s::E>();arena{map_store(m,1,s::E::B(s::Row(concat("old","-text"))));}let v:result<s::E>=map_find(m,1);map_store(m,1,s::E::A);match value(v){s::E::A{return 1;}s::E::B(r){print(r.x);return 0;}}}')
   e=dict(env,PORTAL_INCREMENTAL_PROTOTYPES='reachable');cache=d/'cache';args=['--incremental-dir',cache,'--cc',cc,'-o',exe];modes_run={}
   for mode_name in ['ordinary','graph']:
    mode=modes[mode_name];orig_state=state.read_text();orig_main=main.read_text();mc=d/('cache-'+mode_name);args=['--incremental-dir',mc,'--cc',cc,'-o',exe]
    cold=json.loads(comp(portal,mode,'build',main,*args,e=e).stdout);warm=json.loads(comp(portal,mode,'build',main,*args,e=e).stdout);assert len(cold['compiled'])>=1 and not warm['compiled'];assert run(exe).stdout==b'old-text'
    state.write_text(orig_state.replace('x:str;','x:str;n:i64;'));prev=sha(exe);comp(portal,mode,'build',main,*args,e=e,failed=True);assert sha(exe)==prev
    main.write_text(orig_main.replace('concat("old","-text")))','concat("old","-text"),4))'));layout=json.loads(comp(portal,mode,'build',main,*args,e=e).stdout);assert set(layout['compiled'])==set(cold['compiled']) and run(exe).stdout==b'old-text'
    state.write_text(orig_state);main.write_text(orig_main);modes_run[mode_name]={'cold':cold['compiled'],'warm':warm['compiled'],'layout':layout['compiled']}
   run(py,'-B',kit/'install.py',h,'--verify')
   report['cohorts'].append({'profile':profile,'identity':identity,'support':support,'driver':cc.name,'modes':checked,'incremental':modes_run,'seconds':round(time.monotonic()-t,3),'inventory_after_use':'pass'});save();print(profile,support['driver']['family'],'passed',flush=True)
 exe=w/'life-app';cc=drivers[0];pnew=home/'current/bin/portal';comp(pnew,[],'build',src,'--cc',cc,'-o',exe);before=sha(exe);assert run(exe,100).stdout==b'ok'
 run(py,'-B',kit/'install.py',home,'--rollback',old.name);run(py,'-B',kit/'install.py',home,'--verify');assert j(home/'current/bin/portal','--version','--json')==oldidentity;comp(home/'current/bin/portal',[],'build',src,'--cc',cc,'-o',exe,failed=True);assert sha(exe)==before and run(exe,100).stdout==b'ok'
 run(py,'-B',kit/'install.py',home,'--use',new.name);run(py,'-B',kit/'install.py',home,'--verify');comp(home/'current/bin/portal',[],'build',src,'--cc',cc,'-o',exe);assert sha(exe)==before
 report['managed_lifecycle']='upgrade/rollback/reselect passed; exact executable preserved';save();print('managed lifecycle passed',flush=True)
