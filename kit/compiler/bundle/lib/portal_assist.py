"""Read-only local source diagnostics and bounded speculative compiler checks."""
import portal_layout as layout_names
import argparse
import contextlib
import hashlib
import io
import json
import multiprocessing
import os
from pathlib import Path
import re

import portal
import source_locations


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


from source_locations import nearby, suggestion


def normalize(text):
    return text.replace('\r\n', '\n').replace('\r', '\n')


def span(raw, token):
    if token is None or not token.line or not token.column:
        return None
    # Match universal newline mode in the compiler while reporting disk offsets.
    lines = re.split(rb'(?<=\n)|(?<=\r)(?!\n)', raw)
    if token.line > len(lines):
        return None
    prefix = lines[token.line-1].decode()[:token.column-1]
    start = sum(map(len, lines[:token.line-1])) + len(prefix.encode())
    value = '' if getattr(token, 'kind', None) == 'eof' else getattr(token, 'value', '')
    end = start + len(value.encode())
    if raw[start:end] != value.encode():
        return None
    return dict(line=token.line, column=token.column, startByte=start, endByte=end)


def generic_context(packet, *, files=None, root=None):
    # Declaration is a location from the checked template, not a source edit.
    result=dict(packet)
    declaration=result.get('declaration')
    if declaration:
        path=declaration.get('path')
        if not path or (files is not None and path not in files):
            result.pop('declaration',None)
        elif root is not None:
            file=Path(path)
            if not file.is_absolute() or not file.is_relative_to(root):
                result.pop('declaration',None)
            else:
                result['declaration']={k:v for k,v in declaration.items() if k!='path'}
                result['declaration']['file']=str(file.relative_to(root))
    return result


def describe(exc, message, files):
    info = anchor = None
    visited = set()
    while exc and id(exc) not in visited:
        visited.add(id(exc))
        if isinstance(exc, UnicodeDecodeError) and hasattr(exc, 'invalid_source'):
            return dict(code='source.utf8', message=message, path=exc.invalid_source, precision='byte',
                        startByte=exc.start, endByte=exc.end), None
        info = info or getattr(exc, 'assist', None)
        anchor = anchor or getattr(exc, 'assist_anchor', None)
        exc = exc.__cause__ or (None if exc.__suppress_context__ else exc.__context__)
    code, path, token, data = info or ('compiler', None, None, {})
    if token is None and anchor is not None:
        token, path = anchor, anchor.source
    diag = dict(code=code, message=message)
    diag.update((k, data[k]) for k in ('actual', 'expected', 'call') if k in data)
    if 'generic' in data:diag['generic']=generic_context(data['generic'],files=files)
    if path is None or str(path) not in files:
        return diag, None
    raw = files[str(path)]
    pos = span(raw, token)
    if not pos:
        return diag, None
    diag.update(path=str(path), precision='statement' if token is anchor else 'token', **pos)
    if code=='generic.inference' or token is anchor or set(layout_names.VENDORS).intersection(Path(path).parts):
        return diag, None
    left, right = pos['startByte'], pos['endByte']
    replacement = suggestion(token, data)
    if data.get('expected') == ';' and token.value in ('let','var','return','if','while','}'):
        before = span(raw, data.get('previous'))
        if before:
            left = right = before['endByte']
            replacement = ';'
    if not replacement:
        return diag, None
    return diag, dict(path=str(path), sha256Before=digest(raw), startByte=left, endByte=right,
                      expected=raw[left:right].decode(), replacement=replacement)


def check(channel, args, root, overrides, annotate, header=None):
    files = {}
    def read(path):
        path = path.resolve()
        if not path.is_relative_to(root):
            raise ValueError('module escapes source root')
        key = str(path)
        if key not in files:
            files[key] = overrides[key] if key in overrides else path.read_bytes()
        try:
            return normalize(files[key].decode())
        except UnicodeDecodeError as exc:
            exc.invalid_source = key
            raise

    source_locations.enabled = annotate
    err = io.StringIO()
    diag = edit = None
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
        try:
            portal.cli(args, read_source=read, check_dependencies=header)
        except SystemExit as exc:
            if exc.code:
                diag, edit = describe(exc, err.getvalue().strip(), files)
    channel.send((diag, edit, {k:digest(v) for k,v in files.items()}))
    channel.close()


def isolated(*args):
    # Compiler globals and partially checked programs cannot leak into a retry.
    ctx = multiprocessing.get_context('fork' if 'fork' in multiprocessing.get_all_start_methods() else 'spawn')
    rx, tx = ctx.Pipe(False)
    proc = ctx.Process(target=check, args=(tx, *args))
    proc.start()
    tx.close()
    try:
        return rx.recv()
    except EOFError:
        raise ValueError('compiler worker failed') from None
    finally:
        rx.close()
        proc.join()


def project_state(root, options, entry):
    """Use the existing package verifier, without creating a second resolver."""
    if os.path.lexists(root/layout_names.package(root)):
        raise ValueError('assist requires a project or local tree, not a package source root')
    if not any(os.path.lexists(root/name) for name in layout_names.LOCKS+layout_names.VENDORS):
        return None
    if options!=['--edition','graph-v1']:
        raise ValueError('assist on pinned projects requires --edition graph-v1')
    from portal_frontend import PackageContext
    manifest=root/layout_names.project(root)
    lock=root/layout_names.lock(root)
    if any(f.is_symlink() or not f.is_file() for f in (manifest,lock)):
        raise ValueError('pinned project needs regular manifest and lock files')
    if entry.is_relative_to(root/layout_names.vendor(root)):
        raise ValueError('vendored sources are read-only dependencies')
    ctx=PackageContext()
    try:
        pins=ctx.verify(root)
    except ctx.PackageError as exc:
        raise ValueError(str(exc)) from exc
    return digest(manifest.read_bytes()),digest(lock.read_bytes()),pins


def run(path, root, options, limit, cc='gcc', *, compact=False, header=None):
    if not path.is_relative_to(root):
        raise ValueError('entry must be inside source root')
    entry = path
    state = project_state(root, options, entry)
    tail = [str(path), '--source-root', str(root), '--cc', cc]
    args = options + ['check', *tail]
    speculative = options + ['emit-c', *tail]
    originals, overrides = {}, {}
    diagnostics, edits = [], []
    result = dict(ok=False, checks=0, diagnostics=[], repair=None)
    for step in range(limit + 1):
        diag, edit, seen = isolated(speculative if step else args, root, overrides, True, header)
        result['checks'] += 1
        for path, sha in seen.items():
            if path not in originals:
                originals[path] = digest(Path(path).read_bytes())
            if sha != (digest(overrides[path]) if path in overrides else originals[path]):
                raise ValueError('source changed during check')
        if diag is None:
            if not edits:
                result['ok'] = True
                break
            # Confirm the candidate with ordinary, unannotated AST values.
            residual, _, checked = isolated(args, root, overrides, False, header)
            result['checks'] += 1
            if residual is None and seen == checked:
                result.update(diagnostics=diagnostics, repair=dict(edits=edits, verified='check'))
            break
        diagnostics.append(dict(afterEdits=step, **diag))
        if not step:
            result['diagnostics'] = diagnostics[:1]
        if step == limit or edit is None:
            break
        # Project import verification sees the on-disk syntax tree. Pinned
        # snapshots only repair name tokens in project-owned code, never
        # syntax, import paths, locks or dependency contents.
        if state is not None and (not diag['code'].startswith('name.') or
                Path(edit['path']).resolve().is_relative_to(root/layout_names.vendor(root))):
            break
        path = edit['path']
        raw = overrides[path] if path in overrides else Path(path).read_bytes()
        if digest(raw) != edit['sha256Before']:
            raise ValueError('source changed during check')
        overrides[path] = raw[:edit['startByte']] + edit['replacement'].encode() + raw[edit['endByte']:]
        edits.append(edit)
    if any(digest(Path(p).read_bytes()) != sha for p,sha in originals.items()):
        raise ValueError('source changed during check')
    if project_state(root, options, entry) != state:
        raise ValueError('package context changed during check')
    if compact:
        from portal_compact import compact as pack
        return pack(result, root, originals, overrides)
    return result


def main(argv):
    p = argparse.ArgumentParser(prog='portal assist', description=__doc__)
    group = p.add_mutually_exclusive_group()
    group.add_argument('--edition', choices=['graph-v1'])
    group.add_argument('--callables', action='store_true')
    p.add_argument('--limit', type=int, choices=range(9), default=4, help='maximum speculative edits, 0 disables')
    p.add_argument('--compact', action='store_true', help='group checked edits by source file on original byte spans')
    p.add_argument('--cc', default='gcc', help='trusted C driver for the native syntax check')
    p.add_argument('--source-root', type=Path)
    p.add_argument('source', type=Path)
    a = p.parse_args(argv)
    try:
        path = a.source.resolve()
        root = a.source_root.resolve() if a.source_root else path.parent
        options = ['--edition',a.edition] if a.edition else ['--callables'] if a.callables else []
        # Share imports on fork-capable platforms. Each pass still gets a fresh compiler.
        import portal_compiler
        if options:
            import portal_frontend
        result = run(path, root, options, a.limit, a.cc, compact=a.compact)
    except (ValueError, OSError, RuntimeError) as exc:
        result = dict(ok=False, repair=None, diagnostics=[dict(code='assist.input', message=str(exc))])
        if a.compact:
            result = dict(ok=False, error=result['diagnostics'][0])
        print(json.dumps(result))
        return 2
    print(json.dumps(result, separators=(',',':')))
    return 0 if result['ok'] else 1
