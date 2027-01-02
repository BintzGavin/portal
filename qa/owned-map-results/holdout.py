import argparse,pathlib as P,subprocess as S,tempfile,sys
p=argparse.ArgumentParser();p.add_argument('--portal',type=P.Path,required=True);p.add_argument('--cc',default='gcc');a=p.parse_args();cli=a.portal.resolve();prefix=[sys.executable,'-B',str(cli)] if cli.suffix=='.py' else [str(cli),'compiler'];lib=cli.parent if cli.suffix=='.py' else cli.parent.parent/'lib'
src='''record Entry {label:str;count:i64;}
fn load(n:i64)->result<map<Entry>> {arena {let m:map<Entry>=map_new<Entry>();var i:i64=0;while i<n {map_store(m,concat("key:",i64_text(i)),Entry(concat("value:",i64_text(i)),i));i=i+1;}var j:i64=0;while j<n {let removed:bool=map_erase(m,concat("key:",i64_text(j)));if !removed{return err<map<Entry>>("erase");}j=j+3;}return ok<map<Entry>>(m);}}
fn main()->i64 {let size:i64=value(parse_i64(arg(1)));let r:result<map<Entry>>=load(size);if !is_ok(r){print(error(r));return 1;}let m:map<Entry>=value(r);var i:i64=0;var sum:i64=0;while i<size {let found:result<Entry>=map_find(m,concat("key:",i64_text(i)));if is_ok(found){sum=sum+value(found).count;}i=i+1;}print_i64(map_length(m));print("|");print_i64(sum);return 0;}'''
def run(args,expected=0):
 q=S.run([str(x)for x in args],capture_output=True,timeout=180);assert q.returncode==expected,(args,q.returncode,q.stderr[-2500:]);return q
with tempfile.TemporaryDirectory(prefix='portal-map-holdout-') as t:
 d=P.Path(t);f=d/'main.live';f.write_text(src)
 for name,flags in [('ordinary',[]),('typed',['--callables']),('graph',['--edition','graph-v1'])]:
  c=d/(name+'.c');e=d/name;c.write_bytes(run([*prefix,*flags,'emit-c',f]).stdout);run([a.cc,'-D_GNU_SOURCE','-std=c11','-O2','-DLT_TRACK','-I',lib,c,'-lm','-pthread','-o',e]);
  for n in [0,1,9,257,1031]:
   rows=[i for i in range(n)if i%3];q=run([e,str(n)]);assert q.stdout.decode().rstrip('\n')==f'{len(rows)}|{sum(rows)}',(name,n,q.stdout,q.stderr);assert b'tracked blocks=0 readers=0' in q.stderr,(name,n,q.stderr)
  print(name,'five independently calculated growth/erase cases, tracked blocks=0',flush=True)
