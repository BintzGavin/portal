import pathlib,json,subprocess,time,hashlib,os,gzip,tempfile,statistics,random
from variants import variants
from projects import PROJECTS
import argparse
p=argparse.ArgumentParser()
p.add_argument("--baseline",required=True,type=pathlib.Path)
p.add_argument("--candidate",required=True,type=pathlib.Path)
p.add_argument("--cc",action="append",default=[])
p.add_argument("--receipt",type=pathlib.Path,default=pathlib.Path("generated-reuse-receipt.json"))
a=p.parse_args();here=pathlib.Path(__file__).resolve().parent;repo=here.parents[1]
baseline=a.baseline.resolve();candidate=a.candidate.resolve();work=tempfile.TemporaryDirectory(prefix="portal-generated-reuse-")
root=pathlib.Path(work.name);env=os.environ.copy()
sources={"catalog":repo/"benchmarks/ordinary-adoption/portal/catalog.portal","worker":repo/"benchmarks/ordinary-adoption/portal/worker.portal","gzip":repo/"qa/gzip-encoder/binary.portal","quota":here/"quota.portal"}
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def check(exe,name,live=False):
 with tempfile.TemporaryDirectory(prefix='portal-native-oracle-')as temp:
  d=pathlib.Path(temp)
  if name=='catalog':
   (d/'old').write_text('a\tOld\t12\nb\tKeep\t7\n');(d/'new').write_text('a\tNew\t13\nc\tAdded\t2\n')
   args=[d,'old','new'];expect=b'a\tchanged\tOld\t12\tNew\t13\nb\tremoved\tKeep\t7\t\t\nc\tadded\t\t\tAdded\t2\nsummary\t1\t1\t1\t0\n';stdin=None
  elif name=='worker':
   args=[];stdin=b'{"op":"put","key":"a","rev":0,"value":"x"}\n{"op":"get","key":"a","rev":0,"value":""}\n';expect=[{'status':'ok','revision':1,'value':'x'}]*2
  elif name=='gzip':
   args=[d/'input',d/'output','32768','3'];(d/'input').write_bytes(bytes(range(256))*137);stdin=None;expect=(d/'input').read_bytes()
  elif name=='quota':
   args=['100','a:8','b:4','a:-3'];stdin=None;expect=b'ok total=9\na=5\nb=4\n'
  else:
   for argv,expected in PROJECTS[name]['inputs']:
    p=subprocess.run([exe,*argv],capture_output=True,env=env,timeout=10)
    if live:expected=(str(int(expected)+1)+'\n').encode() if name=='invoice' else expected.replace(b'long',b'extended')
    assert p.returncode==0 and p.stdout==expected and not p.stderr,(name,argv,p)
   return
  p=subprocess.run([exe,*map(str,args)],input=stdin,capture_output=True,env=env,timeout=10)
  assert p.returncode==(1 if live else 0) and not p.stderr,(name,p)
  if name=='worker':assert [json.loads(x)for x in p.stdout.splitlines()]==expect,p
  elif name=='gzip':assert not p.stdout and gzip.decompress((d/'output').read_bytes())==expect
  else:assert p.stdout==expect,(name,p.stdout,expect)
def ask(proc,request):
 t=time.perf_counter();proc.stdin.write(json.dumps(request)+'\n');proc.stdin.flush();line=proc.stdout.readline();ms=(time.perf_counter()-t)*1000
 assert line,(proc.poll(),proc.stderr.read());return json.loads(line),ms
def make(name,d):
 d.mkdir(parents=True,exist_ok=False)
 (d/'portal.json').write_text(json.dumps({'name':name,'edition':'graph-v1','entry':'main.portal','tests':[]}))
 if name in PROJECTS:
  p=PROJECTS[name];files={k:v for k,v in p.items() if k.endswith('.portal')}
 else:files={'main.portal':sources[name].read_text()}
 for k,v in files.items():(d/k).write_text(v)
 if name not in PROJECTS:
  v=variants(files['main.portal']);return [(key,{'main.portal':v[key]}) for key in ('original','comment','whitespace','add_dead','edit_dead','invalid_dead','original','live_change')]
 p=PROJECTS[name];f=p['edit_file'];o=files[f]
 return [('original',files),('comment',{**files,'main.portal':'// revised docs\n'+files['main.portal']}),('whitespace',{**files,'main.portal':'\n'+files['main.portal']+'\n'}),('edit_dead',{**files,f:o.replace(p['dead_old'],p['dead_new'])}),('invalid_dead',{**files,f:o.replace(p['dead_old'],'"bad"')}),('original',files),('live_change',{**files,f:o.replace(p['live_old'],p['live_new'])})]
rows=[]
for cc in (a.cc or ['gcc']):
 for name in ['catalog','worker','gzip','quota','invoice','route']:
  for mode in ('base','candidate'):
   w=root/(pathlib.Path(cc).name+'-'+name+'-'+mode);w.mkdir();d=w/name;edits=make(name,d);exe=d/'.portal/preview'/name;cli=baseline if mode=='base' else candidate
   proc=subprocess.Popen([str(cli),'build-session','--workspace',str(w),'--graph-full','--preview','--cc',cc]+(['--generated-reuse']if mode=='candidate'else[]),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,env=env)
   baseHash=None;prior=None;generated=0
   try:
    for i,(edit,files) in enumerate(edits):
     for k,v in files.items():(d/k).write_text(v)
     res,ms=ask(proc,{'id':i+1,'project':name,'opt':'O2'})
     if edit=='invalid_dead':
      assert res['status']!='ok' and digest(exe)==prior,(name,mode,res)
     else:
      assert res['status']=='ok',(name,mode,edit,res)
      h=digest(exe)
      if baseHash is None:baseHash=h
      if edit!='live_change':assert h==baseHash,(name,mode,edit,h,baseHash)
      else:assert h!=baseHash,(name,mode)
      check(exe,name,edit=='live_change');prior=h
     hit=res.get('cache',{}).get('generated_hits',0)
     delta=hit-generated;generated=hit
     if mode=='candidate' and edit in ('comment','whitespace','add_dead','edit_dead'):assert delta==1,(name,edit,res)
     if mode=='candidate' and edit in ('live_change','invalid_dead'):assert delta==0,(name,edit,res)
     rows.append(dict(cc=pathlib.Path(cc).name,app=name,mode=mode,edit=edit,ms=ms,generated=delta,status=res['status'],sha=digest(exe) if exe.exists() else None))
    # Actual same-source result and output integrity miss on altered binary.
    res,_=ask(proc,{'id':90,'project':name,'opt':'O2'});assert res['status']=='ok' and res['cache']['executable_reused'];h=digest(exe)
    b=bytearray(exe.read_bytes());b[-1]^=1;exe.write_bytes(b)
    # equivalent source edit after corrupt previous output must rebuild
    p=d/'main.portal';p.write_text('// artifact integrity control\n'+p.read_text())
    before=generated;res,_=ask(proc,{'id':91,'project':name,'opt':'O2'});assert res['status']=='ok' and digest(exe)==h and not res['cache']['executable_reused'] and res.get('cache',{}).get('generated_hits',0)==before,(name,res)
    # Changed native optimization flags must not be a generated hit.
    res,_=ask(proc,{'id':92,'project':name,'opt':'O1'});assert res['status']=='ok' and not res['cache']['executable_reused'];check(exe,name,True)
    print(pathlib.Path(cc).name,name,mode,'ok generated',generated,flush=True)
   finally:
    try:ask(proc,{'quit':True})
    except Exception:pass
    proc.wait(timeout=10)
a.receipt.write_text(json.dumps(rows,indent=2))
for cc in sorted({a['cc']for a in rows}):
 for mode in ('base','candidate'):
  x=[a['ms']for a in rows if a['cc']==cc and a['mode']==mode and a['edit'] in ('comment','whitespace','add_dead','edit_dead')]
  print(cc,mode,len(x),'equivalent edit median',statistics.median(x))
