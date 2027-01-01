from pathlib import Path
import argparse,hashlib,json,subprocess,tempfile,time,statistics
p=argparse.ArgumentParser();p.add_argument('portal',type=Path);p.add_argument('--baseline',type=Path,required=True);a=p.parse_args();P=a.portal.resolve();B=a.baseline.resolve();r=Path(__file__).resolve().parents[1]
def run(cmd,expected=None):
 q=subprocess.run(list(map(str,cmd)),capture_output=True,timeout=90)
 if expected is not None:assert q.returncode==expected,(cmd,q.returncode,q.stderr[-1000:])
 return q
def request(p,proj,*opts,format='compact'):return run([p,'callers','--project',proj,'--format',format,*opts])
def snapshot(proj):return {str(f.relative_to(proj)):hashlib.sha256(f.read_bytes()).hexdigest()for f in proj.rglob('*')if f.is_file()}
def check(proj,names,module=None):
 opts=['--module',module] if module else [];before=snapshot(proj)
 individual=[];rcs=[]
 for n in names:
  old=request(B,proj,*opts,n);new=request(P,proj,*opts,n)
  assert old.returncode==new.returncode and old.stdout==new.stdout and old.returncode in (0,2),(proj,n,old.stderr,new.stderr)
  assert request(B,proj,*opts,n,format='text').stdout==request(P,proj,*opts,n,format='text').stdout
  individual.append(json.loads(old.stdout));rcs.append(old.returncode)
 q=request(P,proj,*opts,'--batch',*names);out=json.loads(q.stdout)
 assert q.returncode==(2 if 2 in rcs else 0) and out['schema']=='portal-callers-batch-1' and out['results']==individual
 assert len(out['revision'])==64 and out==json.loads(request(P,proj,*opts,'--batch',*names).stdout)
 assert snapshot(proj)==before
 for row in individual:
  if row['status']=='ok':
   for call in row['calls']:
    data=(proj/call['path']).read_bytes();assert hashlib.sha256(data).hexdigest()==call['sha256'] and data[call['startByte']:call['endByte']].decode()==row['name']
 return out
for proj,names in [(r/'examples/routing',['solve','offer','poll','main','missing']), (r/'examples/time-window',['counts','lower_bound','stable_sorted','stamp','before','reading_before','missing'])]:
 d=check(proj,names);print(proj.name,len(names),'exact standalone equivalence, shared revision',flush=True)
with tempfile.TemporaryDirectory(prefix='portal-callers-batch-') as td:
 w=Path(td);(w/'src').mkdir();(w/'tests').mkdir()
 (w/'portal.json').write_text(json.dumps(dict(name='payroll',edition='graph-v1',entry='src/main.portal',tests=['tests/calc.portal'])))
 (w/'src/calc.portal').write_text('pub fn make(x:i64)->i64{return x*2;}\n')
 (w/'src/extra.portal').write_text('pub fn make(x:i64)->i64{return x+1;}\n')
 (w/'src/main.portal').write_text('use "calc.portal" as a;use "extra.portal" as b;\nfn format(x:i64)->i64{return x+1;}\nfn main()->i64{let f:fn(i64)->i64=format;let y:i64=a::make(4);return f(y)+b::make(1);}\n')
 (w/'tests/calc.portal').write_text('use "../src/calc.portal" as a;\nfn main()->i64{return a::make(5);}\n')
 out=check(w,['make','main','format','missing']);rows={r['name']:r for r in out['results']}
 assert rows['make']['status']==rows['main']['status']=='ambiguous' and rows['format']['status']=='ok' and not rows['format']['calls']
 out2=check(w,['make','format'],'src/calc.portal');row=out2['results'][0];assert row['status']=='ok' and len(row['calls'])==2 and {x['path']for x in row['calls']}=={'src/main.portal','tests/calc.portal'}
 old=out['revision'];(w/'src/calc.portal').write_text('pub fn make(x:i64)->i64{return x*3;}\n')
 out3=check(w,['make','main','format','missing']);assert out3['revision']!=old
 for opts in [[],['--batch'],['make','--batch','format'],['--batch','make','make'],['--batch','missing\nok fake.portal:4 counterfeit'],['--batch','a\tb'],['--batch','a::b'],['--batch','x'*257],['--batch',*[f'n{i}' for i in range(33)]]]:
  q=request(P,w,*opts);assert q.returncode==2 and not q.stdout
 q=request(P,w,'--module','src/calc.portal','--batch','make');assert q.returncode==0
 (w/'portal.json').write_text('{')
 q=request(P,w,'--batch','make','main');assert q.returncode==1 and not q.stdout
 print('multi-root shadow/alias, callback value, revision, CLI validation PASS',flush=True)
