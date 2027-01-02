import argparse,pathlib as P,subprocess as S,tempfile,sys
p=argparse.ArgumentParser();p.add_argument('--portal',type=P.Path,required=True);p.add_argument('--cc',default='gcc');a=p.parse_args();cli=a.portal.resolve();prefix=[sys.executable,'-B',str(cli)] if cli.suffix=='.py' else [str(cli),'compiler']
sdk=cli.parent.parent;lib=sdk/'stdlib/fault/lib/api.portal';assert lib.is_file(),lib
src='use "fault.live" as fault; fn verify(n:i64)->result<void>{arena{if n<0{fault::reject::<i64>(91,concat("bad:",i64_text(n)))?;} return ok<void>();}} fn f(n:i64)->result<i64>{verify(n)?;return ok<i64>(n);} fn main()->i64{let r:result<i64>=f(value(parse_i64(arg(1)))); print_i64(fault::number(r)); if !is_ok(r){print(error(r));}return 0;}'
def invoke(args):
 q=S.run([*prefix,*map(str,args)],capture_output=True,timeout=180);assert q.returncode==0,(args,q.returncode,q.stderr[-2500:]);return q.stdout
def native(e,v):
 q=S.run([str(e),v],capture_output=True,timeout=10);assert q.returncode==0;return q.stdout.decode().rstrip('\n')
with tempfile.TemporaryDirectory(prefix='portal-void-fault-') as t:
 root=P.Path(t)
 for name,flags in [('ordinary',[]),('typed',['--callables']),('graph',['--edition','graph-v1'])]:
  d=root/name;d.mkdir();(d/'main.live').write_text(src);(d/'fault.live').write_bytes(lib.read_bytes());e=d/'app'
  args=[*flags,'build',d/'main.live','-o',e,'--cc',a.cc]
  if name!='typed':args+=['--incremental-dir',d/'cache']
  invoke(args)
  assert native(e,'-7')=='91bad:-7';assert native(e,'3')=='0'
  if name!='typed':
   # Edit a real error result. New executable and cached groups must agree.
   (d/'main.live').write_text(src.replace('91,concat','92,concat'));e2=d/'app2';args[args.index(e)]=e2;invoke(args);assert native(e2,'-7')=='92bad:-7';assert native(e2,'3')=='0'
  print(name,'fault metadata and actual output exact',flush=True)
