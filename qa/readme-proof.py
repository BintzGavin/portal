"""Refresh or check the release qualification document against the current recorded install matrix.

Run only after the release qualification JSON is recorded. This checks receipt
identity and presentation, not the underlying native runs or source inventory.
"""
import argparse
import hashlib
import itertools
import json
from pathlib import Path
import re

START = '<!-- BEGIN CURRENT RELEASE PROOF -->'
END = '<!-- END CURRENT RELEASE PROOF -->'


def need(condition, message):
    if not condition:
        raise ValueError(message)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        need(key not in result, f'duplicate JSON key: {key}')
        result[key] = value
    return result


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=unique_object)


def safe_version(value):
    need(isinstance(value, str) and re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', value),
         'invalid toolchain version')
    return value


def section(root):
    version = read_json(root / 'kit/DEPENDENCIES.json')['kit']
    match = re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+-rc\.([1-9][0-9]*)', version)
    need(match, 'unsupported kit version')
    rc = match[1]
    link = f'qa/release-qualification-rc{rc}.json'
    receipt = read_json(root / link)
    manifest = hashlib.sha256((root / 'kit/compiler/bundle/SHA256SUMS').read_bytes()).hexdigest()
    need(type(receipt['schema']) is int and receipt['schema'] == 1, 'unknown qualification schema')
    need(receipt['source_manifest_sha256'] == manifest, 'source bundle manifest mismatch')
    rows = receipt['cohorts']
    need(isinstance(rows, list) and rows, 'no qualified cohorts')
    keys = set()
    checks = None
    for row in rows:
        py, frontend = safe_version(row['python']), row['frontend']
        identity, support = row['identity'], row['support']
        need(frontend in ('source', 'image'), 'unknown frontend')
        need(identity['compiler'] == identity['kit'] == version
             and identity['schema'] == 'portal-version-1'
             and identity['source_sha256'] == manifest
             and identity['image_present'] is (frontend == 'image'), 'compiler identity mismatch')
        need(re.fullmatch('[0-9a-f]{64}', identity['installation_sha256'])
             and (frontend != 'source' or identity['installation_sha256'] == manifest),
             'installation identity mismatch')
        need(support['schema'] == 'portal-support-1' and support['ok'] is True
             and support['doctor'] == support['inventory'] == support['matrix'] == 'pass'
             and support['version'] == identity, 'support probe failed or mismatch')
        host, driver = support['host'], support['driver']
        need(host['system'] == 'Linux' and host['machine'] == 'x86_64'
             and host['python'] == f'CPython {py}' and re.fullmatch(r'glibc [0-9]+\.[0-9]+', host['libc']),
             'unsupported host identity')
        need(driver['family'] in ('gcc', 'clang')
             and driver['target'] in ('x86_64-linux-gnu', 'x86_64-pc-linux-gnu'), 'unsupported C driver')
        cc = (driver['family'], safe_version(driver['version']))
        key = (py, cc, frontend)
        need(key not in keys, 'duplicate cohort')
        keys.add(key)
        current = row['checks']
        need(isinstance(current, dict) and current
             and all(value == 'pass' for value in current.values())
             and current.get('installed_inventory_after_use') == 'pass'
             and current.get('native_doctor') == 'pass', 'qualification check failed')
        need(checks is None or current.keys() == checks, 'inconsistent check groups')
        checks = current.keys()
    pythons = sorted({key[0] for key in keys})
    drivers = sorted({key[1] for key in keys})
    need(keys == set(itertools.product(pythons, drivers, ('source', 'image'))), 'incomplete cohort matrix')
    return (
        f'{START}\n'
        f'**Current recorded release: {version}.** [Install qualification]({link}) passed '
        f'{len(rows) * len(checks)} native application/control groups across {len(rows)} combinations '
        f'of CPython {", ".join(pythons)}, '
        f'{", ".join(family.upper() + " " + ver for family, ver in drivers)}, and source/locally '
        f'precompiled frontends on Linux x86-64 (glibc). Every recorded support probe and '
        f'post-use inventory check passed. Source bundle manifest SHA-256: `{manifest}`. '
        f'This is recorded local evidence, not a general production or additional-platform guarantee.\n'
        f'{END}')


def update(root, check):
    path = root / 'RELEASE-QUALIFICATION.md'
    before = path.read_text(encoding='utf-8')
    need(before.count(START) == before.count(END) == 1, 'expected exactly one proof block')
    first = before.index(START)
    last = before.index(END) + len(END)
    need(first < last - len(END), 'misordered proof markers')
    expected = before[:first] + section(root) + before[last:]
    if check:
        need(before == expected, 'release qualification proof is stale; run python3 -B qa/readme-proof.py')
    elif before != expected:
        path.write_text(expected, encoding='utf-8')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--check', action='store_true', help='fail if the release qualification document differs; never edit')
    args = ap.parse_args()
    try:
        update(Path(__file__).resolve().parents[1], args.check)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        ap.error(str(error))
