"""Retain observations from a verified static graph build, never user native code.

Only the isolated compiler child parses a new preparation receipt. A parent
hit reads the project files named by the prior verified build afresh. Tool
and installed header identities use the same guards as a normal graph build.
"""
import os
import portal_native_prepare as prep


def receipt_id(root, rel):
    if rel is None:
        return None
    path = prep.project_path(prep.root_path(root), rel, '.json')
    return [rel, prep.sha(prep.read(path, 1024 * 1024))]


def observe(session, bundle):
    # Bind the worker's validated snapshots to the exact request read before
    # fork. Rechecking the full preparation before publication is mandatory.
    root = bundle.root
    if receipt_id(root, bundle.rel) != session.receipt:
        raise ValueError('native receipt changed during build')
    data = prep.json_file(root / bundle.rel)
    if prep.sha(prep.json_bytes(data)) != bundle.original[2]:
        raise ValueError('native preparation changed during build')
    project, installed = {}, {}

    def pin(item):
        path = item['path']
        if item.get('scope', 'project') == 'project':
            project[path] = item['sha256']
        else:
            # Include the lexical spelling and the canonical path. Checking
            # both catches replaced files and symlink resolution changes.
            session.watch(path)
            session.watch(item['resolved'])
            installed[path] = item['resolved']

    for item in data['inputs']:
        pin(item)
    pin(data['native_lock'])
    for binding in data['bindings']:
        for item in binding['input_files']:
            pin(item)
        pin(binding['header'])
        pin(binding['object'])
    session.current['prepared'] = dict(project=project, installed=installed,
                                       lock=bundle.original[1])


def matches(root, previous):
    """Use only after receipt, graph and ordinary tool/path guards pass."""
    pins = previous['prepared']
    try:
        for rel, expected in pins['project'].items():
            if not (root / rel).is_file() or prep.sha(prep.read(root / rel)) != expected:
                return False
        return all(os.path.realpath(name, strict=True) == canonical
                   for name, canonical in pins['installed'].items())
    except (OSError, ValueError):
        return False
