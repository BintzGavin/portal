from pathlib import Path
import argparse,hashlib,json,subprocess,tempfile
ap=argparse.ArgumentParser();ap.add_argument('portal',type=Path);ap.add_argument('--baseline',type=Path,required=True);ap.add_argument('--cc',default='gcc');a=ap.parse_args();P=a.portal.resolve();B=a.baseline.resolve()
STOCK='''pub enum Status { Invalid; Backorder; Fulfilled; }
enum Gate { Bad; Ready; }
fn gate(request:i64,stock:i64)->Gate{if request<1||stock<0{return Gate::Bad;}return Gate::Ready;}
pub fn classify(request:i64,stock:i64)->Status{
 match gate(request,stock){Gate::Bad{return Status::Invalid;}Gate::Ready{if stock<request{return Status::Backorder;}return Status::Fulfilled;}}
}
pub fn label(s:Status)->str{match s{Status::Invalid{return "invalid";}Status::Backorder{return "backorder";}Status::Fulfilled{return "fulfilled";}}}
'''
JOBS='''pub enum Status { Invalid; Queued; Retry; Exhausted; Done; }
pub fn classify(attempt:i64,limit:i64,success:i64)->Status{
 if attempt<0||limit<1||success<0||success>1{return Status::Invalid;}
 if success==1{return Status::Done;}if attempt==0{return Status::Queued;}if attempt>=limit{return Status::Exhausted;}return Status::Retry;
}
pub fn label(s:Status)->str{match s{Status::Invalid{return "invalid";}Status::Queued{return "queued";}Status::Retry{return "retry";}Status::Exhausted{return "exhausted";}Status::Done{return "done";}}}
'''
SM='''use "stock.portal" as stock;
fn main()->i64{let x:i64=value(parse_i64(arg(1)));let y:i64=value(parse_i64(arg(2)));let s:stock::Status=stock::classify(x,y);match s{stock::Status::Invalid{print("invalid");}stock::Status::Backorder{print("backorder");}stock::Status::Fulfilled{print("fulfilled");}}return 0;}
'''
JM='''use "jobs.portal" as jobs;
fn main()->i64{let x:i64=value(parse_i64(arg(1)));let y:i64=value(parse_i64(arg(2)));let z:i64=value(parse_i64(arg(3)));let s:jobs::Status=jobs::classify(x,y,z);match s{jobs::Status::Invalid{print("invalid");}jobs::Status::Queued{print("queued");}jobs::Status::Retry{print("retry");}jobs::Status::Exhausted{print("exhausted");}jobs::Status::Done{print("done");}}return 0;}
'''
CASES=[('stock',STOCK,SM,[((x,y),('invalid' if x<1 or y<0 else 'backorder' if y<x else 'fulfilled').encode())for x in (-4,0,1,3,100,99)for y in (-1,0,2,3,98,100)]),('jobs',JOBS,JM,[((x,y,z),('invalid' if x<0 or y<1 or z not in (0,1) else 'done' if z==1 else 'queued' if x==0 else 'exhausted' if x>=y else 'retry').encode())for x in (-1,0,1,2,3,8)for y in (0,1,3,7)for z in (0,1,2)])]
MODES=((),('--callables',),('--edition','graph-v1'))
with tempfile.TemporaryDirectory(prefix='portal-module-enums-') as td:
 w=Path(td)
 def run(cmd,code=0,cwd=w):
  r=subprocess.run(list(map(str,cmd)),cwd=cwd,capture_output=True,timeout=180);assert r.returncode==code,(cmd,r.returncode,r.stdout[-1000:],r.stderr[-2000:]);return r
 def cli(p,mode,cmd,f,*more,code=0):return run([p,'compiler',*mode,cmd,f,'--cc',a.cc,*more],code)
 def binary(exe,rows):
  for argv,want in rows:assert run([exe,*argv]).stdout==want,(argv,want)
 for tag,library,entry,rows in CASES:
  d=w/tag;d.mkdir();(d/(tag+'.portal')).write_text(library);main=d/'main.portal';main.write_text(entry);flat=d/'flat.portal';flat.write_text(library+entry.split('\n',1)[1].replace(tag+'::',''))
  for i,mode in enumerate(MODES):
   r=cli(B,mode,'check',main,code=1);assert b'enum declarations in aliased modules' in r.stderr or b'expected {, got ::' in r.stderr,r.stderr
   old_c=cli(B,mode,'emit-c',flat).stdout;new_c=cli(P,mode,'emit-c',flat).stdout;assert old_c==new_c
   old=d/f'old{i}';new=d/f'new{i}';cli(B,mode,'build',flat,'-o',old);cli(P,mode,'build',main,'-o',new);binary(old,rows);binary(new,rows)
  print(tag,len(rows),'independent status oracles across 3 modes, old flat C exact',flush=True)
 (w/'stock.portal').write_text(STOCK);(w/'jobs.portal').write_text(JOBS)
 main=w/'main.portal';prefix='use "stock.portal" as stock;use "jobs.portal" as jobs;use "stock.portal" as again;\n'
 good='fn main()->i64{let a:stock::Status=again::Status::Invalid;let b:jobs::Status=jobs::Status::Invalid;print(stock::label(a));print("|");print(jobs::label(b));return 0;}'
 main.write_text(prefix+good)
 for i,mode in enumerate(MODES):
  exe=w/f'dual{i}';cli(P,mode,'build',main,'-o',exe);assert run([exe]).stdout==b'invalid|invalid'
  for bad,needle in [
   ('let x:stock::Status=jobs::Status::Invalid;return 0;',b'expected'),
   ('let x:stock::Status=stock::Status::Bad;return 0;',b'unknown enum variant'),
   ('let x:stock::Gate=stock::Gate::Bad;return 0;',b'private or missing'),
   ('let x:stock::Status=stock::Status::Invalid;match x{stock::Status::Invalid{return 0;}}return 1;',b'non-exhaustive match'),
   ('let x:stock::Status=stock::Status::Invalid;match x{jobs::Status::Invalid{return 0;}stock::Status::Backorder{return 1;}stock::Status::Fulfilled{return 2;}}',b'expected'),
   ('let x:stock::Status=stock::Status::Invalid;match x{stock::Status::Invalid{return 0;}again::Status::Invalid{return 1;}stock::Status::Backorder{return 2;}stock::Status::Fulfilled{return 3;}}',b'duplicate match arm'),
   ('let x:stock::Status=stock::classify::Invalid;return 0;',b'not an enum')]:
   f=w/'bad.portal';f.write_text(prefix+'fn main()->i64{'+bad+'}');r=cli(P,mode,'check',f,code=1);assert needle in r.stderr,(bad,r.stderr)
 typed=w/'typed.portal';typed.write_text(prefix+'fn n(x:i64)->i64{return x+1;}fn main()->i64{let f:fn(i64)->i64=n;let s:stock::Status=stock::classify(f(1),3);match s{stock::Status::Invalid{return 2;}stock::Status::Backorder{return 3;}stock::Status::Fulfilled{return 0;}}}')
 cli(P,('--callables',),'build',typed,'-o',w/'typed');run([w/'typed'])
 for i,mode in enumerate(((),('--edition','graph-v1'))):
  exe=w/f'inc{i}';cache=w/f'cache{i}';args=('--incremental-dir',cache,'-o',exe)
  main.write_text(prefix+good);cli(P,mode,'build',main,*args);first=exe.read_bytes();r=cli(P,mode,'build',main,*args);assert not json.loads(r.stdout.splitlines()[0])['compiled'];assert exe.read_bytes()==first
  changed=STOCK.replace('Backorder; Fulfilled;','Backorder; Fulfilled; Hold;');(w/'stock.portal').write_text(changed)
  r=cli(P,mode,'build',main,*args,code=1);assert b'non-exhaustive match' in r.stderr;assert exe.read_bytes()==first
  changed=changed.replace('Status::Fulfilled{return "fulfilled";}}}', 'Status::Fulfilled{return "fulfilled";}Status::Hold{return "hold";}}}')
  (w/'stock.portal').write_text(changed);r=cli(P,mode,'build',main,*args);assert json.loads(r.stdout.splitlines()[0])['compiled'];assert run([exe]).stdout==b'invalid|invalid'
  (w/'stock.portal').write_text(STOCK)
 producer=w/'producer';run([P,'--edition','graph-v1','new',producer]);(producer/'src/status.portal').write_text(STOCK)
 package=w/'stock-pkg';run([P,'package','--project',producer,'--entry','src/status.portal','--version','1.0.0','--out',package])
 consumer=w/'consumer';run([P,'--edition','graph-v1','new',consumer]);run([P,'add',package,'--alias','stock'],cwd=consumer);run([P,'package-check'],cwd=consumer)
 cp=consumer/'src/main.portal';cp.write_text(SM.replace('"stock.portal"','"pkg:stock"'));run([P,'build','--incremental'],cwd=consumer);assert run([consumer/'.portal/bin/consumer',4,1]).stdout==b'backorder'
 r=json.loads(run([P,'api','--project',consumer,'--from','src/main.portal','stock::Status','--format','compact']).stdout);assert r['status']=='ok' and r['matches'][0]['kind']=='enum' and r['matches'][0]['provenance']['kind']=='project-lock'
 r=run([P,'api','--project',consumer,'--from','src/main.portal','stock::Gate','--format','compact'],2);assert json.loads(r.stdout)['status']=='not-found'
 # Transitive effect and private state exposure controls.
 (w/'stock.portal').write_text(STOCK+'pub fn leak()->Gate{return Gate::Ready;}')
 main.write_text(prefix+good)
 for mode in MODES:cli(P,mode,'check',main,code=1)
 (w/'stock.portal').write_text(STOCK+'pub fn noisy(x:i64)->i64{match classify(x,3){Status::Invalid{print("effect");return 0;}Status::Backorder{return 1;}Status::Fulfilled{return 2;}}}')
 main.write_text(prefix+'fn job(x:i64)->i64{return stock::noisy(x);}fn main()->i64{let v:vec<i64>=vec_new<i64>();push(v,1);let a:vec<i64>=parallel_map(v,job,1);return 0;}')
 for mode in MODES:cli(P,mode,'check',main,code=1)
 main.write_text(prefix+'fn main()->i64{return stock::noisy(1);}')
 for mode in MODES:
  r=cli(P,mode,'effects',main);assert 'stdio' in json.loads(r.stdout)['effects']
  cli(P,mode,'check',main,'--allow-effects','arguments',code=1)
 print('PASS nominal aliases, visibility, exhaustive negatives, actual typed callables, cached ABI and package API, transitive effects')
