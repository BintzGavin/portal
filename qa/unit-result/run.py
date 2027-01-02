import argparse,json,pathlib as P,subprocess as S,tempfile,sys
p=argparse.ArgumentParser();p.add_argument('--portal',type=P.Path,required=True);p.add_argument('--cc',default='gcc');a=p.parse_args();cli=a.portal.resolve();prefix=[sys.executable,'-B',str(cli)] if cli.suffix=='.py' else [str(cli),'compiler']
fixtures=json.loads((P.Path(__file__).parent/'fixtures.json').read_text())
def invoke(args,expected=0):
 q=S.run([*prefix,*map(str,args)],capture_output=True,timeout=180);assert q.returncode==expected,(args,q.returncode,q.stderr[-2500:]);return q.stdout
def native(exe,args):
 q=S.run([str(exe),*map(str,args)],capture_output=True,timeout=10);assert q.returncode==0,(q.returncode,q.stderr);return q.stdout.decode().rstrip('\n')
with tempfile.TemporaryDirectory(prefix='portal-unit-result-')as t:
 root=P.Path(t);count=0
 for app,data in fixtures.items():
  for mode,flags in [('ordinary',[]),('typed',['--callables']),('graph',['--edition','graph-v1'])]:
   d=root/(app+'-'+mode);d.mkdir()
   for path,src in data['files'].items():
    if mode=='typed' and app=='validation' and path=='main.live':src=src.replace('return ok<i64>(n*2);','let double:fn(i64)->i64=lambda()(v:i64)->i64{return v*2;}; return ok<i64>(double(n));')
    (d/path).write_text(src)
   exe=d/'native';invoke([*flags,'build',d/'main.live','-o',exe,'--cc',a.cc])
   for case in data['cases']:
    if isinstance(case,list):
     value,out=case;assert native(exe,[value])==out,(app,mode,value,native(exe,[value]),out)
    else:
     name,value=case['args'];path=d/name
     if name=='existing-path' and not path.exists():path.write_bytes(b'ORIGINAL')
     got=native(exe,[path,value]);assert got==case['stdout'],(app,mode,got,case['stdout']);assert path.read_text()==case['bytes']
    count+=1
   print(app,mode,'native exact',flush=True)
 print('native outcomes',count,flush=True)
