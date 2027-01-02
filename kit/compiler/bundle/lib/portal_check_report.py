"""A per-invocation view of independent graph checks. No diagnostic cache."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile

import portal_fast
from portal_assist import span, generic_context


def failure_handler(root, side):
    # Only the compiler exception supplies identity. Do not infer it from
    # stderr, a basename or an error code. Preserve opaque driver output.
    def failure(exit_error):
        exc = exit_error.__context__
        point = getattr(exc, 'project_location', None)
        if point is None:
            return
        code, path, token, message = point
        file = Path(path)
        if not file.is_absolute() or not file.is_relative_to(root):
            return
        try:
            raw = file.read_bytes()
            pos = span(raw, token)
        except (OSError, UnicodeError):
            return
        if pos is None:
            return
        item = dict(code=code, file=str(file.relative_to(root)),
                    span=[pos['startByte'],pos['endByte']],
                    line=pos['line'], column=pos['column'], message=message)
        info=getattr(exc,'assist',None)
        if info and info[0]==code and str(info[1])==str(path) and info[2]==token and 'generic' in info[3]:
            item['generic']=generic_context(info[3]['generic'],root=root)
        side.write(json.dumps([item,hashlib.sha256(raw).hexdigest(),str(exc)]).encode())
        side.flush()
    return failure


def attach_point(result, data):
    result.point = None
    if result.returncode == 1 and data and not result.stdout:
        item, sha, expected = json.loads(data)
        if result.stderr == 'portal: '+expected+'\n':
            result.point = item, sha
    return result


def isolated(root, args, capture):
    with tempfile.TemporaryFile() as side:
        result = portal_fast.isolated(root, args, True, on_failure=failure_handler(root, side))
        side.seek(0)
        return attach_point(result, side.read())


def check(root, sources, args, compile_source, results=None):
    roots, issues, seen = [], [], {}
    if results is None:
        args.isolated = isolated
        results = (compile_source(root,file,'check',args) if file.is_file() else None for file in sources)
    for file,result in zip(sources,results,strict=True):
        name = str(file.relative_to(root))
        ok = result is not None and result.returncode == 0
        row = dict(file=name, ok=ok)
        roots.append(row)
        if ok:
            if result.stderr or result.stdout:
                row['output'] = result.stdout+result.stderr
            continue
        if result is None:
            item = dict(code='source.root', file=name, message='expected a regular project source')
        elif result.point:
            item, sha = result.point
            key = (sha, json.dumps(item, sort_keys=True))
            generic=item.get('generic')
            # A bounded packet may omit a distinct type/argument identity.
            # Never collapse truncated or unlocated generic evidence.
            groupable=generic is None or (not generic.get('truncated') and 'declaration' in generic)
            if groupable and key in seen:
                row['cause'] = seen[key]
                continue
            if groupable:seen[key] = len(issues)
        else:
            item = dict(code='compiler', message=(result.stdout+result.stderr).rstrip()
                        or 'compiler exited '+str(result.returncode))
        row['cause'] = len(issues)
        issues.append(item)
    if args.diagnostics == 'json':
        print(json.dumps(dict(ok=not issues, roots=roots, diagnostics=issues), separators=(',',':')))
    else:
        affected = [[] for _ in issues]
        for row in roots:
            print(('OK' if row['ok'] else 'FAIL')+' check '+row['file'], flush=True)
            if 'output' in row:
                print(row['output'], file=sys.stderr, end='')
            if not row['ok']:
                affected[row['cause']].append(row['file'])
        for item, names in zip(issues, affected):
            where = item.get('file','')
            if 'line' in item:
                where += f":{item['line']}:{item['column']}"
            print((where+': ' if where else '')+item['message']+' ['+', '.join(names)+']',file=sys.stderr)
    return int(bool(issues))
