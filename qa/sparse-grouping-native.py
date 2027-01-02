"""Installed local grouping package: pin, snapshot ownership, limits and reuse."""
from pathlib import Path
import argparse, os, subprocess, tempfile, shutil, json
a=argparse.ArgumentParser();a.add_argument('--candidate',required=True,type=Path);a.add_argument('--baseline',required=True,type=Path);args=a.parse_args()
candidate=args.candidate.resolve();baseline=args.baseline.resolve();fixture=Path(__file__).resolve().parent/'sparse-grouping.portal'
env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1')
for x in ['CPATH','C_INCLUDE_PATH','CPLUS_INCLUDE_PATH','PORTAL_INCREMENTAL_FUNCTION_SHARDS']:env.pop(x,None)
def run(*cmd,cwd=None,expected=None):
 p=subprocess.run([str(x) for x in cmd],cwd=cwd,env=env,capture_output=True,timeout=120)
 assert p.returncode==0,(cmd,p.stderr,p.stdout)
 if expected is not None:assert p.stdout==expected,(cmd,p.stdout,p.stderr)
 return p.stdout
with tempfile.TemporaryDirectory(prefix='portal-sparse-grouping-')as td:
 d=Path(td)
 old=run(baseline,'stdlib').decode().splitlines();new=run(candidate,'stdlib').decode().splitlines()
 assert [x for x in new if 'grouping' not in x]==old and len([x for x in new if 'grouping' in x])==1,(old,new)
 app=d/'app';app.mkdir();(app/'src').mkdir()
 (app/'portal.json').write_text(json.dumps(dict(name='grouping-control',entry='src/main.portal',tests=[],edition='graph-v1')))
 shutil.copyfile(fixture,app/'src/main.portal')
 run(candidate,'add-stdlib','grouping@0.1.0','--alias','groups',cwd=app);run(candidate,'package-check',cwd=app)
 lock=json.loads((app/'portal.lock.json').read_text())['packages']['groups']
 assert lock['sha256']=='98753584b085777686ba691b8a02bdc77b7b597d1c368713bdca594a01b80299' and lock['files_sha256']['lib/api.portal']=='4ff0cec752747e242631f06907a8872d4069343c5ef76bb178358f1eab31c44b'
 run(candidate,'build','--incremental',cwd=app)
 exe=app/'.portal/bin/grouping-control';run(exe,expected=b'ownership ok\n');run(exe,'limit',expected=b'limit ok\n')
 run(candidate,'build','--incremental',cwd=app);run(exe,expected=b'ownership ok\n')
 print('PASS installed pinned grouping: catalog, package check, immutable ownership, bounds and repeat build')
