#!/usr/bin/env python3
"""Reproduce native argv parsing in two ordinary utilities and grouped controls."""
import argparse,json,pathlib,tempfile,subprocess
p=argparse.ArgumentParser();p.add_argument('--portal',required=True,type=pathlib.Path);p.add_argument('--cc',default='gcc');a=p.parse_args()
portal=a.portal.resolve();here=pathlib.Path(__file__).resolve().parent
def ok(args):
 r=subprocess.run(list(map(str,args)),capture_output=True,timeout=120);assert r.returncode==0,(args,r.returncode,r.stdout[-300:],r.stderr[-500:]);return r.stdout
with tempfile.TemporaryDirectory(prefix='portal-cli-qa-') as td:
 root=pathlib.Path(td);exes={}
 for name in ('controls','inventory','measurement'):
  app=root/name
  cmd=[portal,'new',app] if name=='controls' else [portal,'--edition','graph-v1','new',app]
  ok(cmd);ok([portal,'--project',app,'add-stdlib','cli@0.1.0','--alias','cli'])
  lock=(app/'portal.lock.json').read_text();assert '413e3e893c34064ada3a480551f3e921ad530c60ea154ea40a93f0a1f79ee0b5' in lock
  (app/'src/main.portal').write_bytes((here/f'cli-{name}.portal').read_bytes())
  ok([portal,'--project',app,'build','--cc',a.cc]);exes[name]=app/'.portal/bin'/name
 assert ok([exes['controls']])==b'ok\n'
 cases=json.loads((here/'cli-cases.json').read_text())
 for i,r in enumerate(cases):
  result=subprocess.run([str(exes[r['app']]),*r['args']],capture_output=True,timeout=15)
  assert (result.returncode,result.stdout,result.stderr)==(r['rc'],r['stdout'].encode(),r.get('stderr','').encode()),(i,r,result.returncode,result.stdout,result.stderr)
 print(f'PASS {len(cases)} real argv cases + grouped ownership/validation controls via {a.cc}')
