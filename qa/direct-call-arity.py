#!/usr/bin/env python3
"""Actual ordinary, typed and graph direct-call arity qualification."""
import argparse,hashlib,json,pathlib,re,subprocess,tempfile
p=argparse.ArgumentParser();p.add_argument('portal',type=pathlib.Path);p.add_argument('--baseline',type=pathlib.Path,required=True);p.add_argument('--cc',required=True);a=p.parse_args();P=a.portal.resolve();B=a.baseline.resolve();rows=[]
def run(portal,mode,cmd,d,*extra):
 q=subprocess.run([portal,'compiler',*mode,cmd,d/'main.portal','--source-root',d,'--cc',a.cc,*extra],capture_output=True,text=True,timeout=90)
 assert 'Traceback' not in q.stderr
 return q
def checkloc(stderr,d,expected):
 assert '__m_' not in stderr,stderr
 for file,word,arity in expected:
  matches=[l for l in stderr.splitlines() if f'{d/file}:' in l and f'{word}: wrong argument count' in l]
  assert len(matches)==1,matches
  m=re.search(re.escape(str(d/file))+r':(\d+):(\d+): ',matches[0]);assert m
  s=(d/file).read_text().splitlines()[int(m[1])-1]
  assert s[int(m[2])-1:].startswith(word.split('::')[-1]),(s,m.groups(),word)
  assert arity in matches[0],matches
for mode in [[],['--callables'],['--edition','graph-v1']]:
 with tempfile.TemporaryDirectory(prefix='portal-call-arity-') as td:
  d=pathlib.Path(td)
  a_src='pub fn cost(x:i64,y:i64)->i64{return x+y;}\npub fn local()->i64{return cost(1,2);}'
  b_src='pub fn cost(x:i64)->i64{return x*2;}'
  main_src='use "a.portal" as alpha;use "b.portal" as beta;\nfn main()->i64{print("é");print_i64(alpha::cost(1,2)+beta::cost(2)+alpha::local());return 0;}'
  (d/'a.portal').write_text(a_src);(d/'b.portal').write_text(b_src);(d/'main.portal').write_text(main_src)
  prior=d/'prior';now=d/'now'
  stock=run(B,mode,'emit-c',d);cand=run(P,mode,'emit-c',d)
  assert stock.returncode==cand.returncode==0 and stock.stdout==cand.stdout
  assert run(B,mode,'build',d,'-o',prior).returncode==run(P,mode,'build',d,'-o',now).returncode==0
  assert prior.read_bytes()==now.read_bytes()
  actual=subprocess.run([now],capture_output=True,text=True,timeout=20);assert (actual.returncode,actual.stdout,actual.stderr)==(0,'é10','')
  before=now.read_bytes()
  (d/'a.portal').write_text(a_src.replace('cost(1,2)','cost(1)'));(d/'main.portal').write_text(main_src.replace('alpha::cost(1,2)','alpha::cost(1)'))
  for command in ['check','build']:
   q=run(P,mode,command,d,*(['-o',now] if command=='build' else []));assert q.returncode!=0 and not q.stdout and now.read_bytes()==before
   checkloc(q.stderr,d,[('a.portal','cost','expected 2, got 1'),('main.portal','alpha::cost','expected 2, got 1')]);assert 'beta::cost' not in q.stderr
   assert 'additional direct-call arity errors' in q.stderr
  (d/'a.portal').write_text(a_src.replace('x:i64','x:Unknown'));q=run(P,mode,'check',d)
  assert q.returncode!=0 and 'additional direct-call arity' not in q.stderr
  (d/'a.portal').write_text(a_src)
  q=subprocess.run([P,'assist',*mode,'--compact','--source-root',d,d/'main.portal'],capture_output=True,text=True,timeout=60)
  assert q.returncode==1 and 'Traceback' not in q.stderr
  err=json.loads(q.stdout)['error'];assert err['code']=='call.arity' and err['expected']==2 and err['actual']==1 and err['call']['name']=='alpha::cost',err
  assert (d/'main.portal').read_bytes()[slice(*err['span'])]==b'cost'
  rows.append({'mode':mode,'exact_c_sha256':hashlib.sha256(stock.stdout.encode()).hexdigest(),'exact_binary_sha256':hashlib.sha256(before).hexdigest(),'native':'é10','invalid_check_build_retained':True,'invalid_declaration_no_secondary':True,'assist_primary':True})
print(json.dumps(rows));print('direct-call arity controls PASS',len(rows))
