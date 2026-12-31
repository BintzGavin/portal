"""Opt-in static PIE for trusted, local x86-64 GNU/Linux graph projects."""
import os
import platform
import re
import shutil
import subprocess


def check_target(target, features, emitter):
    if ((target.os,target.libc) != ('linux','gnu') or
            not target.triple.startswith('x86_64-') or platform.machine() != 'x86_64'):
        raise ValueError('--static-pie requires x86-64 GNU/Linux')
    if (features.intersection({'http','foreign'}) or emitter.process_used
            or emitter.sqlite_used or emitter.policy_used or emitter.local_foreign):
        raise ValueError('--static-pie excludes network, process, database, policy and foreign APIs')


def validate(output):
    # Read the actual program headers before the normal publish transaction.
    # No execution of the candidate or dependence on ldd wording.
    result = subprocess.run(['readelf','-h','-l','-d','-W',str(output)],
                            capture_output=True, text=True, check=True,
                            env=dict(os.environ, LC_ALL='C'))
    text = result.stdout
    needed = ('Class: ELF64', 'Machine: Advanced Micro Devices X86-64', 'Type: DYN ')
    normalized = ' '.join(text.split())
    loads = [line.split() for line in text.splitlines() if line.lstrip().startswith('LOAD ')]
    flags = {''.join(line[6:-1]) for line in loads}
    if (result.stderr or not all(p in normalized for p in needed)
            or not re.search(r'\(FLAGS_1\).*\bPIE\b', text)
            or re.search(r'\(NEEDED\)|\bINTERP\b', text)
            or 'RE' not in flags or 'RW' not in flags or flags - {'R','RE','RW'}
            or 'GNU_RELRO' not in text or not re.search(r'GNU_STACK .* RW ',text)):
        raise ValueError('static PIE output failed ELF verification')


def link(base, flags, output, links, source, target):
    if set(links) - {'-lm','-lz'}:
        raise ValueError('unsupported static PIE link dependencies')
    if not shutil.which('readelf'):
        raise ValueError('--static-pie requires GNU readelf on PATH')
    subprocess.run([*base,*flags,'-fPIE','-static-pie','-Wl,-z,relro,-z,now,-z,noexecstack',
                    '-o',str(output),*links],check=True)
    validate(output)


link.check_target = check_target
