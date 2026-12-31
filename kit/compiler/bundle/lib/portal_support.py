"""Private release identification and host triage for offline Portal recipients."""
import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROFILE = json.loads((ROOT/'support.json').read_bytes())


def source_id():
    # Installation adds this generated, interpreter-specific entry. Only omit
    # that one line for source equivalence. The actual SDK check includes it.
    data = (ROOT/'SHA256SUMS').read_bytes()
    return hashlib.sha256(b''.join(line for line in data.splitlines(keepends=True)
                                   if not line.endswith(b'  FRONTEND.bin\n'))).hexdigest()


def identity(version):
    return dict(schema='portal-version-1', compiler=version,
                kit=PROFILE['kit'], interfaces=PROFILE['interfaces'],
                source_sha256=source_id(),
                installation_sha256=hashlib.sha256((ROOT/'SHA256SUMS').read_bytes()).hexdigest(),
                image_present=(ROOT/'FRONTEND.bin').is_file())


def support(version, args):
    parser = argparse.ArgumentParser(prog='portal support', description=__doc__)
    parser.add_argument('--cc', default='gcc', help='trusted C driver on PATH')
    opts = parser.parse_args(args)
    result = dict(schema='portal-support-1', version=None, ok=False,
                  inventory='not_run', doctor='not_run', matrix='not_run')
    try:
        result['inventory'] = 'fail'
        result['version'] = identity(version)
        from portal_dist import verified_sdk
        digest,_ = verified_sdk()
        if digest != result['version']['installation_sha256']:
            raise ValueError('SDK changed during verification')
        if ROOT.parent.name=='versions' and len(ROOT.name)==64 and ROOT.name!=digest:
            raise ValueError('managed version ID differs from installed manifest')
        result['inventory'] = 'pass'
        host = dict(system=platform.system(), machine=platform.machine(),
                    python=platform.python_implementation()+' '+platform.python_version(),
                    libc=os.confstr('CS_GNU_LIBC_VERSION') if sys.platform=='linux' else None)
        result['host'] = host
        cc = shutil.which(opts.cc)
        if not cc:
            raise ValueError('C driver unavailable. Use --cc with an installed GCC or Clang path.')
        def probe(flag):
            return subprocess.check_output([cc,flag],text=True,timeout=10,
                                           stderr=subprocess.STDOUT).strip()
        text = probe('--version').splitlines()[0]
        family = 'clang' if 'clang version' in text else 'gcc' if 'gcc' in text.lower() else 'other'
        # Debian GCC identifies itself as "cc" when invoked through alternatives.
        # Only infer this family for the identical driver. Still probe and run
        # doctor through the requested path, with the original matrix checks.
        if family=='other' and Path(cc).name=='cc':
            gcc = shutil.which('gcc')
            if gcc and Path(cc).resolve(strict=True)==Path(gcc).resolve(strict=True):
                family = 'gcc'
        driver = dict(family=family,target=probe('-dumpmachine'),
                      version=probe('-dumpfullversion' if family=='gcc' else '-dumpversion'))
        result['driver'] = driver
        result['matrix'] = 'pass' if (driver in PROFILE['drivers'] and
            all(value in PROFILE['host'][key] for key,value in host.items())) else 'fail'
        if result['matrix']!='pass':
            raise ValueError('Outside the recorded host matrix. See docs/SUPPORT.md. Use portal doctor for a separate local probe.')
        result['doctor'] = 'fail'
        proc = subprocess.run([sys.executable,'-B',ROOT/'bin/portal','doctor','--cc',cc],
                              capture_output=True,text=True,timeout=100)
        if proc.returncode:
            raise ValueError(proc.stderr.strip() or 'portal doctor failed')
        report = json.loads(proc.stdout)
        if not all(report[k]=='passed' for k in ('ordinary_native','typed_callable_native')):
            raise ValueError('incomplete native probe')
        if verified_sdk()[0]!=digest:
            raise ValueError('SDK changed during doctor')
        result.update(ok=True,doctor='pass')
    except (OSError,ValueError,KeyError,IndexError,subprocess.SubprocessError) as error:
        result['error'] = str(error)
    print(json.dumps(result,sort_keys=True,separators=(',',':')))
    return int(not result['ok'])
