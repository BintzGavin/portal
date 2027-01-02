"""Actual stock/observed native programs with independent entry count and output oracles."""
import argparse,hashlib,json,subprocess,tempfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--portal',required=True,type=Path);p.add_argument('--cc',default='gcc');p.add_argument('--stock',type=Path);p.add_argument('--receipt',type=Path);a=p.parse_args()
portal=a.portal.resolve();stock=(a.stock or a.portal).resolve()
def sha(b):return hashlib.sha256(b).hexdigest()
def run(cmd,want=0,timeout=120):
 r=subprocess.run([str(x) for x in cmd],capture_output=True,timeout=timeout)
 assert r.returncode==want,(cmd,r.returncode,r.stdout[-500:],r.stderr[-2000:])
 return r
fixtures={
 'riff':('use "parse.portal" as parse; fn main()->i64{let r:result<i64>=parse::header(arg(1));if is_ok(r){print_i64(value(r));}else{print(error(r));}return 0;}','parse.portal','fn magic(s:str)->bool{if len(s)<4{return false;}return eq(slice(s,0,4),"RIFF");}\npub fn header(s:str)->result<i64>{if !magic(s){return err<i64>("bad");}return ok<i64>(len(s));}\npub fn dormant()->i64{return 9;}',[('good','RIFFabcd','8'),('short','x','bad'),('other','WAVE','bad')]),
 'fulfill':('use "policy.portal" as p; fn main()->i64{let r:result<i64>=p::dispatch(value(parse_i64(arg(1))));if is_ok(r){print_i64(value(r));}else{print(error(r));}return 0;}','policy.portal','fn budget(n:i64)->i64{return n*2;}\npub fn dispatch(n:i64)->result<i64>{if n<0{return err<i64>("invalid");}if n==0{return ok<i64>(0);}return ok<i64>(budget(n));}\npub fn dormant()->i64{return 9;}',[('positive','7','14'),('zero','0','0'),('negative','-1','invalid')])}
generic='fn echo<T>(v:T)->T{return v;}\nfn recurse(n:i64)->i64{if n<=0{return 1;}return n*recurse(n-1);}\nfn double(n:i64)->i64{return n*2;}\nfn main()->i64{let f:fn(i64)->i64=double;let x:i64=echo(f(3));let okay:bool=echo(true);if okay{print_i64(recurse(x));}return 0;}'
failure='fn main()->i64{if eq(arg(1),"panic"){let n:i64=value(err<i64>("bad"));return n;}if eq(arg(1),"hang"){while true { } }return 7;}'
receipts=[];counts=0
with tempfile.TemporaryDirectory(prefix='portal-observe-qa-')as td:
 root=Path(td)
 def make(name,mode,source,modules,cases):
  d=root/(name+'-'+mode);d.mkdir()
  manifest={'name':name,'entry':'main.portal','tests':[]}
  if mode=='graph':manifest['edition']='graph-v1'
  (d/'portal.json').write_text(json.dumps(manifest));(d/'main.portal').write_text(source)
  for filename,code in modules.items():(d/filename).write_text(code)
  (d/'cases.json').write_text(json.dumps({'version':1,'cases':cases}));return d
 def observed(d,mode,code=0):
  r=run([portal,'observe','--project',d,'--mode',mode,'--cc',a.cc,'--cases','cases.json'],code)
  j=json.loads(r.stdout);body=dict(j);digest=body.pop('digest')
  assert digest==sha(json.dumps(body,sort_keys=True,separators=(',',':')).encode())
  plan={k:j[k] for k in ('schema','entry','mode','sourceSHA256','files','casePath','caseSHA256','sdkManifestSHA256','driverSHA256','opt','functions','omittedGeneratedOrUnlocated')}
  assert j['planSHA256']==sha(json.dumps(plan,sort_keys=True,separators=(',',':')).encode())
  receipts.append(j);return j
 def stock_pair(d,mode,j,cases):
  flags=[] if mode=='ordinary' else ['--callables'] if mode=='typed' else ['--edition','graph-v1']
  src=d/'main.portal';exe=d/'stock'
  opts=[*flags,'emit-c',src,'--source-root',d]
  assert run([stock,'compiler',*opts]).stdout==run([portal,'compiler',*opts]).stdout
  run([stock,'compiler',*flags,'build',src,'--source-root',d,'--cc',a.cc,'-o',exe])
  for r,c in zip(j['cases'],cases):
   z=run([exe,*c['args']],c['exit'])
   assert z.stdout.decode()==c['stdout'] and z.stderr.decode()==c['stderr']
   assert sha(z.stdout)==r['stdoutSHA256'] and sha(z.stderr)==r['stderrSHA256'] and z.returncode==r['exit']
 for app,(main,module,source,inputs) in fixtures.items():
  for mode in ('ordinary','typed','graph'):
   cases=[{'name':n,'args':[v],'exit':0,'stdout':out,'stderr':''}for n,v,out in inputs]
   d=make(app,mode,main,{module:source},cases);j=observed(d,mode);stock_pair(d,mode,j,cases)
   assert len(j['functions'])==4
   for r,c in zip(j['cases'],cases):
    v={f['identity'].split('_')[-1]:r['counts'][f['index']]for f in j['functions']}
    expected={'magic':1,'header':1,'dormant':0,'main':1}if app=='riff'else {'budget':int(c['name']=='positive'),'dispatch':1,'dormant':0,'main':1}
    assert v==expected and r['oracleMatch'] and r['evidence']=='complete',(app,mode,v)
    counts+=1
   # Actual revision change must change plan, not confuse old evidence.
   if mode=='ordinary' and app=='riff':
    src=d/module;src.write_text(source.replace('return 9;','return 8;'))
    next=observed(d,mode);assert next['planSHA256']!=j['planSHA256'] and next['sourceSHA256']!=j['sourceSHA256']
    assert [r['counts']for r in next['cases']]==[r['counts']for r in j['cases']]
   print(app,mode,'native counts and stock output exact')
 for mode in ('typed','graph'):
  cases=[{'name':'recursion','args':[],'exit':0,'stdout':'720','stderr':''}]
  d=make('generic',mode,generic,{},cases);j=observed(d,mode);stock_pair(d,mode,j,cases)
  r=j['cases'][0];byline={}
  for f in j['functions']:byline.setdefault(f['line'],[]).append(r['counts'][f['index']])
  assert byline=={2:[7],3:[1],4:[1],1:[1,1]} and r['oracleMatch'] and r['evidence']=='complete';assert j['omittedGeneratedOrUnlocated']>=2
  counts+=1;print(mode,'recursive, named callable and generic native counts exact')
 cases=[{'name':'authored-prefix','args':[],'exit':0,'stdout':'42','stderr':''}]
 d=make('prefix','ordinary','fn __pc_user()->i64{return 42;} fn main()->i64{print_i64(__pc_user());return 0;}\n',{},cases)
 j=observed(d,'ordinary');stock_pair(d,'ordinary',j,cases)
 assert {f['identity']:j['cases'][0]['counts'][f['index']]for f in j['functions']}=={'__pc_user':1,'main':1}
 assert j['omittedGeneratedOrUnlocated']==0 and j['cases'][0]['evidence']=='complete'
 counts+=1;print('ordinary authored __pc_user is not omitted')
 cases=[{'name':'normal','args':['ordinary'],'exit':7,'stdout':'','stderr':''},{'name':'panic','args':['panic'],'exit':1,'stdout':'','stderr':'invalid result accessor\n'},{'name':'timeout','args':['hang'],'exit':0,'stdout':'','stderr':'','timeout_ms':50}]
 d=make('failure','ordinary',failure,{},cases);j=observed(d,'ordinary',1)
 r,p,t=j['cases'];assert r['evidence']=='complete' and r['counts']==[1] and r['exit']==7 and r['oracleMatch']
 assert p['oracleMatch'] and p['evidence']=='incomplete' and p['counts']is None
 assert t['problem']=='timeout' and t['evidence']=='incomplete' and t['counts']is None
 print('normal nonzero complete; panic/timeout incomplete; no fabricated zero counts')
 print(counts,'matched stock/native case outcomes plus 3 revision and 3 incomplete/nonzero controls')
if a.receipt:a.receipt.write_text(json.dumps(receipts,indent=2)+'\n')
