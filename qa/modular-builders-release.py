#!/usr/bin/env python3
"""Installed ordinary, typed and graph native modular-builder controls."""
import argparse,json,pathlib,subprocess,tempfile,hashlib,os
p=argparse.ArgumentParser();p.add_argument('--portal',required=True,type=pathlib.Path);p.add_argument('--cc',default='gcc');a=p.parse_args()
portal=a.portal.resolve();f=pathlib.Path(__file__).resolve().parent/'modular-builders'
expected={'old-direct':'direct 7 14\n','growth-arena':'ok\n','escaped-alias':'alias','local-alias':'local','recursive':'AAAAA','multiple-alias':'xx','consume':'take','typed-capture':'7'}
def run(args,code=0,cwd=None,env=None):
 q=subprocess.run(list(map(str,args)),capture_output=True,timeout=150,cwd=cwd,env=env)
 assert q.returncode==code,(q.returncode,q.stderr[-1200:]);return q
with tempfile.TemporaryDirectory(prefix='portal-modular-builders-') as temp:
 w=pathlib.Path(temp);run(['python3','-B',f/'generate.py'],cwd=w)
 man=json.loads((f/'noescape-fixtures.sha.json').read_text());assert json.loads((w/'noescape-fixtures.sha.json').read_text())==man
 for case in man:
  for p,h in case['files'].items():assert hashlib.sha256((w/'noescape-fixtures'/case['case']/p).read_bytes()).hexdigest()==h
 n=0
 for mode in ((),('--callables',),('--edition','graph-v1')):
  for app in ['text-report','sensor-import',*expected]:
   src=f/(app+'.portal')
   if app=='typed-capture':
    if not mode:continue
    if mode==('--edition','graph-v1'):
     q=run([portal,'compiler',*mode,'emit-c',src],code=1);assert b'local closure candidate requires immutable scalar/string or plain nominal record captures' in q.stderr;continue
   exe=w/'app';run([portal,'compiler',*mode,'build',src,'--cc',a.cc,'-o',exe])
   if app in expected:assert run([exe]).stdout==expected[app].encode();n+=1
   else:
    for case in man:
     d=w/'noescape-fixtures'/case['case'];key='report' if app=='text-report' else 'sensor'
     assert run([exe,d/(key+'.bin')]).stdout==(d/(key+'.expected')).read_bytes();n+=1
 print(n,'native application/control outputs exact; original graph capture refusal preserved')
 # Real multi-unit named helper with stack growth inside callee arena.
 import shutil
 sh=w/'shards';shutil.copytree(f/'shards',sh)
 env={**os.environ,'PORTAL_INCREMENTAL_FUNCTION_SHARDS':'1','PYTHONDONTWRITEBYTECODE':'1'}
 want=b'row:lot=42|'+b'x'*160+b'\n40 1605 1 84\n'
 def build():
  q=run([portal,'build','--incremental','--jobs','4','--cc',a.cc],cwd=sh,env=env)
  r=json.loads(q.stdout.splitlines()[0]);assert r['function_shards'] and not r.get('function_shard_fallback')
  assert run([sh/'.portal/bin/modular-shards']).stdout==want
  return r
 first=build();warm=build();assert len(first['compiled'])==5 and not warm['compiled'] and len(warm['reused'])==5
 print('Active cross-TU stack growth and five-object warm reuse passed.')
