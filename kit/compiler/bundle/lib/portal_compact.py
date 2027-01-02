"""Project verified sequential edits onto the original files for editor clients."""
from pathlib import Path
from hashlib import sha256


def original_span(edit, previous):
    left, right = edit['startByte'], edit['endByte']
    for prev in reversed(previous):
        pos = prev['startByte']
        stop = pos + len(prev['replacement'].encode())
        if right <= pos:
            continue
        if left < stop:
            return None
        shift = prev['endByte'] - stop
        left, right = left + shift, right + shift
    return left, right


def compact(result, root, originals, overrides):
    if result['ok']:
        return dict(ok=True)
    if not result['repair']:
        issue = result['diagnostics'][0]
        error = {k:issue[k] for k in ('code','expected','actual','call') if k in issue}
        if 'generic' in issue:
            from portal_assist import generic_context
            error['generic']=generic_context(issue['generic'],root=root)
        if 'path' in issue:
            error.update(file=str(Path(issue['path']).relative_to(root)),
                         span=[issue['startByte'],issue['endByte']])
            if issue['code'].startswith('name.') or issue['code'] in ('syntax.token','syntax.expression','syntax.identifier','syntax.import','source.import'):
                source = Path(issue['path']).read_bytes()
                if sha256(source).hexdigest() != originals[issue['path']]:
                    raise ValueError('source changed during check')
                error['found'] = source[issue['startByte']:issue['endByte']].decode()
            if issue['precision'] == 'statement':
                error['precision'] = 'statement'
        if 'path' not in issue or issue['code'] in ('compiler','type.string_order'):
            error['message'] = issue['message']
        return dict(ok=False, error=error)

    # Map changes in reverse through earlier insertions/deletions. Preserve
    # the original checked sequence if a future fix edits another fix's text.
    patch, history = {}, {}
    for issue, edit in zip(result['diagnostics'], result['repair']['edits'], strict=True):
        path = edit['path']
        previous = history.setdefault(path, [])
        span = original_span(edit, previous)
        if span is None:
            return result
        previous.append(edit)
        name = str(Path(path).relative_to(root))
        group = patch.setdefault(name, dict(sha256=originals[path], edits=[]))
        group['edits'].append(dict(code=issue['code'], span=list(span),
                                   old=edit['expected'], new=edit['replacement']))
    for name, group in patch.items():
        path = root/name
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != group['sha256']:
            raise ValueError('source changed during check')
        group['edits'].sort(key=lambda e:e['span'], reverse=True)
        boundary = len(raw)
        for e in group['edits']:
            a,b = e['span']
            if not 0 <= a <= b <= boundary or raw[a:b] != e['old'].encode():
                return result
            raw = raw[:a]+e['new'].encode()+raw[b:]
            boundary = a
        if raw != overrides[str(path)]:
            return result
    return dict(ok=False, verified='check', patch=patch)
