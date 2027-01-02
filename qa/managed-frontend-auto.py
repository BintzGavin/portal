#!/usr/bin/env python3
"""Exercise the managed installer profiles on the local supported CPython host."""
import json, os, pathlib, shutil, subprocess, sys, tempfile
ROOT = pathlib.Path(__file__).resolve().parents[1]
KIT = ROOT / 'kit'
APP = ROOT / 'examples/durable-queue/main.portal'
ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
for key in ('PYTHONOPTIMIZE','PYTHONDEVMODE','PYTHONNODEBUGRANGES'):
    ENV.pop(key, None)
DEV = dict(ENV, PYTHONDEVMODE='1')

def run(args, env=ENV, success=True):
    p = subprocess.run(list(map(str,args)), env=env, capture_output=True)
    assert (p.returncode == 0) == success, (p.returncode,p.stderr.decode())
    return p

def manage(home,*flags,env=ENV,success=True):
    return run([sys.executable,'-B',KIT/'install.py',home,*flags],env,success)

def cli(home,*args,env=ENV,success=True):
    return run([home/'current/bin/portal',*args],env,success)

def identity(home,env=ENV):
    return json.loads(cli(home,'--version','--json',env=env).stdout)

with tempfile.TemporaryDirectory(prefix='portal-managed-auto-') as temp:
    w=pathlib.Path(temp); image=w/'image'; source=w/'source'; strict=w/'strict'; fallback=w/'fallback'
    manage(image);manage(source,'--source-only');manage(strict,'--precompile');manage(fallback,env=DEV)
    a,b,c,d=(identity(p) for p in (image,source,strict,fallback))
    assert a==c and b==d and a['image_present'] and not b['image_present']
    assert a['source_sha256']==b['source_sha256'] and a['installation_sha256']!=b['installation_sha256']
    for home in (image,source,strict,fallback):manage(home,'--verify')
    for mode in ([],['--callables'],['--edition','graph-v1']):
        emitted=[cli(home,'compiler',*mode,'emit-c',APP).stdout for home in (image,source)]
        assert emitted[0]==emitted[1]
        assert cli(image,'compiler',*mode,'emit-c',APP,env=DEV).stdout==emitted[0]
    image_slot=(image/'current').resolve()
    manage(image,'--upgrade','--precompile',env=DEV,success=False)
    assert (image/'current').resolve()==image_slot
    manage(image,'--upgrade','--source-only'); source_slot=(image/'current').resolve()
    assert identity(image)==b and source_slot!=image_slot
    manage(image,'--use',image_slot.name);assert identity(image)==a
    manage(image,'--use',source_slot.name);assert identity(image)==b
    damaged=w/'damaged';shutil.copytree(image_slot,damaged)
    f=damaged/'FRONTEND.bin';data=bytearray(f.read_bytes());data[-1]^=1;f.write_bytes(data)
    bad=run([damaged/'bin/portal','compiler','check',APP],success=False)
    assert b'frontend image checksum mismatch' in bad.stderr
print('managed default, explicit source, strict image, incompatible fallback, exact emitted C, slot selection and corruption controls passed')
