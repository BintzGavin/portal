"""Real map range ownership, independent raw-byte oracle and compiler effect controls."""
import argparse,hashlib,json,pathlib,shutil,subprocess,sys,tempfile
root=pathlib.Path(__file__).resolve().parent
ap=argparse.ArgumentParser();ap.add_argument('portal',type=pathlib.Path);ap.add_argument('--baseline',type=pathlib.Path);ap.add_argument('--cc',default='gcc');a=ap.parse_args()
P=str(a.portal.resolve());base=str(a.baseline.resolve()) if a.baseline else None
def run(args,code=0):
 p=subprocess.run(list(map(str,args)),capture_output=True,timeout=60);assert p.returncode==code,(args,p.returncode,p.stderr[-1500:]);return p
with tempfile.TemporaryDirectory(prefix='portal-map-range-')as td:
 w=pathlib.Path(td)
 for f in (root/'map-range-fixtures').iterdir():shutil.copy(f,w/f.name)
 run([sys.executable,'-B',w/'make-random.py'])
 oracle=(w/'randomized.want').read_bytes();meta=json.loads((w/'randomized.json').read_text())
 assert meta['ops']==3386 and meta['queries']==705 and len(oracle)==11218894 and hashlib.sha256(oracle).hexdigest()=='39f12aa603d43dad34dd8f4067ea47994ba50bb6f4afe36c448524fdf4d6a205'
 for label,flags in [('ordinary',[]),('graph',['--edition','graph-v1']),('typed',['--callables'])]:
  for name,inputfile,expected in [('ownership','binary-key',b'range ownership PASS\n'),('randomized','randomized.in',oracle)]:
   exe=w/(name+'-'+label);q=run([P,'compiler',*flags,'build',w/(name+'.portal'),'--cc',a.cc,'-o',exe]);assert not q.stderr,q.stderr
   q=run([exe,w/inputfile]);assert q.stdout==expected and not q.stderr,(label,name,len(q.stdout),q.stderr)
  q=run([P,'compiler',*flags,'check',w/'worker.portal'],1);assert b'forbidden effect' in q.stderr,q.stderr
  exe=w/('shadow-'+label);run([P,'compiler',*flags,'build',w/'shadow.portal','--cc',a.cc,'-o',exe]);assert run([exe]).stdout.strip()==b'42'
  if base:
   aa=run([base,'compiler',*flags,'emit-c',w/'shadow.portal']).stdout;bb=run([P,'compiler',*flags,'emit-c',w/'shadow.portal']).stdout;assert aa and aa==bb
  print(label,'ownership, randomized, worker refusal and shadow PASS',flush=True)
 q=run([P,'api','--builtin','--format','json','map_range_keys']);api=json.loads(q.stdout);assert api['matches'][0]['effect_categories']==['mutable_collection']
 q=run([P,'compiler','effects',w/'ownership.portal']);effects=json.loads(q.stdout);assert 'mutable_collection' in json.dumps(effects) and 'map_range_keys' in json.dumps(effects)
 print('effect and API discovery PASS')

 # Imported range use changes the shared map layout; warm caches must detect it.
 for label,flags in [('ordinary',[]),('graph',['--edition','graph-v1'])]:
  project=w/('incremental-'+label);project.mkdir()
  entry=project/'main.portal';helper=project/'report.portal';exe=project/'app';cache=project/'cache'
  entry.write_text('use "report.portal" as report; fn main()->i64{let m:map<i64>=map_new<i64>();map_store(m,"b",2);map_store(m,"a",1);let first:i64=report::report(m);let removed:bool=map_erase(m,"a");map_store(m,"a",10);let second:i64=report::report(m);if !removed||first!=2||second!=2{return 1;}return 0;}')
  helper.write_text(r'pub fn report(m:map<i64>)->i64{let keys:vec<str>=map_range_keys(m,"a","c");var i:i64=0;while i<length(keys){let k:str=get(keys,i);print(k);print_i64(value(map_find(m,k)));print("\n");i=i+1;}return i;}')
  args=[P,'compiler',*flags,'build',entry,'--source-root',project,'--cc',a.cc,'-o',exe,'--incremental-dir',cache]
  first=json.loads(run(args).stdout.splitlines()[0]);assert {'main.portal','report.portal'}<=set(first['compiled']),first
  expected=b'a1\nb2\na10\nb2\n';assert run([exe]).stdout==expected
  warm=json.loads(run(args).stdout.splitlines()[0]);assert not warm['compiled'],warm
  helper.write_text(helper.read_text().replace('map_range_keys(m,"a","c")','map_keys(m)'))
  changed=json.loads(run(args).stdout.splitlines()[0]);assert set(changed['compiled'])==set(first['compiled']),changed
  assert run([exe]).stdout==expected
  print(label,'incremental reuse and layout invalidation PASS',flush=True)
