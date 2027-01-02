import argparse,json,pathlib as P,subprocess as S,tempfile,sys
p=argparse.ArgumentParser();p.add_argument('--portal',type=P.Path,required=True);p.add_argument('--cc',default='gcc');a=p.parse_args();cli=a.portal.resolve();prefix=[sys.executable,'-B',str(cli)] if cli.suffix=='.py' else [str(cli),'compiler']
fixtures=json.loads((P.Path(__file__).parent/'fixtures.json').read_text())
def invoke(args):
 q=S.run([*prefix,*map(str,args)],capture_output=True,timeout=180);assert q.returncode==0,(args,q.returncode,q.stderr[-2500:]);return q.stdout
def native(exe,args):
 q=S.run([str(exe),*map(str,args)],capture_output=True,timeout=10);assert q.returncode==0,(q.returncode,q.stderr);return q.stdout.decode().rstrip('\n')
with tempfile.TemporaryDirectory(prefix='portal-map-results-')as t:
 root=P.Path(t);count=0
 for app,data in fixtures.items():
  for mode,flags in [('ordinary',[]),('typed',['--callables']),('graph',['--edition','graph-v1'])]:
   d=root/(app+'-'+mode);d.mkdir()
   for path,src in data['files'].items():(d/path).write_text(src)
   exe=d/'native';args=[*flags,'build',d/'main.live','-o',exe,'--cc',a.cc]
   if mode!='typed':args+=['--incremental-dir',d/'cache']
   invoke(args)
   for value,out in data['cases']:
    assert native(exe,[value])==out,(app,mode,value,native(exe,[value]),out);count+=1
   if mode!='typed': # reselect emitted groups by an actual source edit
    p=next(x for x in d.glob('*.live')if x.name!='main.live');s=p.read_text();assert 'duplicate:' in s;p.write_text(s.replace('duplicate:','dupe:'));e2=d/'native2';args[args.index(exe)]=e2;invoke(args);assert native(e2,['duplicate'])==data['cases'][1][1].replace('duplicate:','dupe:');count+=1
   print(app,mode,'native exact',flush=True)
 print('native outcomes',count,flush=True)
