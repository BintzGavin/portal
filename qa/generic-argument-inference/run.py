"""Real native generic argument inference qualification using two independent app oracles."""
import argparse, hashlib, json, pathlib as P, subprocess as S, tempfile
p=argparse.ArgumentParser();p.add_argument('--portal',type=P.Path,required=True);p.add_argument('--baseline',type=P.Path);p.add_argument('--cc',default='gcc');a=p.parse_args()
cli=a.portal.resolve();base=a.baseline.resolve() if a.baseline else None;data=json.loads(P.Path(__file__).with_name('fixtures.json').read_text())
def run(args,good=True):
 q=S.run([str(x)for x in args],capture_output=True,timeout=120)
 assert (q.returncode==0)==good,(args,q.returncode,q.stderr[-3000:]);return q
def command(portal,mode,action,source,*flags):
 opts={'ordinary':[],'typed':['--callables'],'graph':['--edition','graph-v1'],'graph-typed':['--edition','graph-v1']}[mode]
 return [portal,'compiler',*opts,action,source,*flags]
def materialize(root,files):
 root.mkdir(parents=True,exist_ok=True)
 for name,source in files.items():(root/name).write_text(source)
 return root/'main.portal'
def expanded(files,edits):
 out=dict(files)
 for n,pairs in edits.items():
  for x,y in pairs:
   assert out[n].count(x)==1,(n,x);out[n]=out[n].replace(x,y)
 return out
def emit(portal,mode,source):return run(command(portal,mode,'emit-c',source)).stdout
with tempfile.TemporaryDirectory(prefix='portal-generic-infer-') as tmp:
 d=P.Path(tmp);rows=[]
 for app in data['apps']:
  for mode in ['ordinary','typed','graph','graph-typed']:
   typed=mode in ('typed','graph-typed');files=app['typed_files'] if typed else app['files'];edits=app['typed_explicit'] if typed else app['explicit']
   explicit=expanded(files,edits);folder=d/app['name']/mode
   inf=materialize(folder/'inferred',files);ex=materialize(folder/'explicit',explicit)
   before=emit(cli,mode,ex);after=emit(cli,mode,inf);assert before==after,(app['name'],mode,'different generated C')
   if base:
    assert emit(base,mode,ex)==before
    q=run(command(base,mode,'check',inf),False);assert b'explicit ::<Type>' in q.stderr
   out=folder/'app';run(command(cli,mode,'build',inf,'--cc',a.cc,'-o',out))
   for arg,expected in app['cases']:
    q=run([out,arg]);assert q.stdout==expected.encode() and not q.stderr,(app['name'],mode,arg,q.stdout,q.stderr)
   rows.append({'app':app['name'],'mode':mode,'generated_c_sha256':hashlib.sha256(after).hexdigest(),'explicit_source_bytes':sum(len(x.encode()) for x in explicit.values()),'inferred_source_bytes':sum(len(x.encode()) for x in files.values())})
 for ctl in data['controls']:
  folder=d/'controls'/ctl['name'];src=materialize(folder,{'main.portal':ctl['source']})
  modes=['typed','graph'] if ctl.get('typed') else ['ordinary','graph']
  for mode in modes:
   if 'bad' in ctl:
    q=run(command(cli,mode,'check',src),False);assert ctl['bad'].encode() in q.stderr,(ctl['name'],mode,q.stderr)
   elif ctl.get('effect'):
    q=run(command(cli,mode,'check',src,'--allow-effects','none'),False);assert b'stdio' in q.stderr
   else:
    out=folder/('app-'+mode);run(command(cli,mode,'build',src,'--cc',a.cc,'-o',out));q=run([out]);assert not q.stdout and not q.stderr
 ctl=data['alias_conflict'];src=materialize(d/'alias-conflict',ctl['files'])
 for mode in ['ordinary','graph']:
  q=run(command(cli,mode,'check',src),False);assert ctl['bad'].encode() in q.stderr
 # A non-generic ordinary program must not change code or load the inference path.
 plain=materialize(d/'legacy',{'main.portal':'record Row{v:i64;}fn main()->i64{var total:i64=0;for i in range(0,5){let r:Row=Row(i);total=total+r.v;}return total-10;}'})
 if base:
  for mode in ['ordinary','graph']:assert emit(cli,mode,plain)==emit(base,mode,plain)
 print(json.dumps({'native_applications':rows,'controls':len(data['controls'])+1,'baseline_compared':bool(base)},sort_keys=True))
