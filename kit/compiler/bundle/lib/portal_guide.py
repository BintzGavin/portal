"""Read-only source context for the existing compiler-backed API command."""
import json
import re
import unicodedata

import frozen_arrays as arrays
import portal_core as core
import presence
from generics import split_template
from portal_types import split_type_app


def docs(lines, line):
    """Only independently authored, contiguous /// lines preceding pub."""
    out = []
    for i in range(line - 2, -1, -1):
        text = lines[i].lstrip(' \t')
        if not text.startswith('///'):
            break
        out.append(text[3:].removeprefix(' ').removesuffix('\r'))
    return '\n'.join(reversed(out))


def reference(tokens, position):
    if not re.fullmatch(r'[1-9][0-9]*:[1-9][0-9]*', position):
        raise ValueError('--at requires LINE:COLUMN, both one-based')
    line, column = map(int, position.split(':'))
    for a, sep, b in zip(tokens, tokens[1:], tokens[2:]):
        if sep.value != '::' or a.kind != 'id' or b.kind != 'id':
            continue
        for t in (a, sep, b):
            if t.line == line and t.column <= column < t.column + len(t.value):
                return a.value + '::' + b.value
    raise ValueError('position must be on a qualified name, such as alias::symbol')


def named_types(t, signatures, params):
    if t in params:
        return
    if arrays.is_array(t):
        yield from named_types(arrays.inner(t), signatures, params)
    elif presence.optional(t):
        yield from named_types(presence.inner(t), signatures, params)
    elif t in signatures:
        args, ret = signatures[t]
        for member in (*args, ret):
            yield from named_types(member, signatures, params)
    else:
        base, arguments = split_type_app(t)
        if base not in ('vec', 'map', 'result') and base not in core.TYPES:
            yield base
        for arg in arguments:
            yield from named_types(arg, signatures, params)


class Context:
    """Use the verified module traversal and the parser's own type identities."""
    def __init__(self, origin, position):
        self.origin = origin
        self.position = position
        self.query = None
        self.caller_digest = None
        self.dependencies = {}
        self.aliases = {}

    def observe(self, path, parsed, imports):
        _, _, parser, uses, records, functions = parsed
        local = set(parser.foreign)
        entries = [(n, fields) for n, fields in records]
        entries.extend((n, [*args, ('', ret)]) for n, args, ret, _ in functions)
        for symbol, fields in entries:
            name, params = split_template(symbol)
            if name in local:
                raise ValueError('duplicate module symbol '+name)
            local.add(name)
            if name in parser.exports:
                self.dependencies[path+'::'+name] = {
                    member for _, t in fields for member in named_types(t, parser.signatures, params)}
        mapping = {}
        for (_, alias), target in zip(uses, imports, strict=True):
            if alias in mapping or alias in local or alias in core.TYPES or alias in core.BUILTINS:
                raise ValueError('duplicate/reserved module alias '+alias)
            mapping[alias] = target
        self.aliases[path] = mapping
        if self.position and self.origin == path:
            self.query = reference(parser.t, self.position)

    def names(self, row):
        path = row['source']['path']
        if path == self.origin:
            return [row['name']]
        return [alias+'::'+row['name'] for alias, target in self.aliases[self.origin].items()
                if target == path]

    def visible(self, rows):
        result = []
        for row in rows:
            names = self.names(row)
            if names:
                row['visible_as'] = names
                result.append(row)
        return result

    def related(self, rows, matches):
        # A provider's alias can name a different module from the identically
        # spelled alias in the consumer. Resolve each edge at its declaration.
        by_id = {row['id']:row for row in rows if row['kind'] != 'function'}
        pending = list(matches)
        seen = {item['id'] for item in matches}
        result = []
        while pending:
            item = pending.pop()
            path = item['source']['path']
            for written in sorted(self.dependencies.get(item['id'], ())):
                name = written
                target = path
                if '::' in name:
                    alias, name = name.split('::', 1)
                    target = self.aliases[path].get(alias)
                    if target is None:
                        continue
                key = target+'::'+name
                if key in by_id:
                    item.setdefault('references', {})[written] = key
                if key in by_id and key not in seen:
                    seen.add(key)
                    row = by_id[key]
                    row['visible_as'] = self.names(row)
                    result.append(row)
                    pending.append(row)
        return sorted(result, key=lambda row:row['id'])


def safe_text(value):
    return ''.join(c if c in '\n\t' or unicodedata.category(c) not in ('Cc','Cf')
                   else ascii(c)[1:-1] for c in value)


def render(report, style):
    if style == 'json':
        return json.dumps(report, ensure_ascii=False, indent=2)
    if style == 'compact':
        return json.dumps(report, ensure_ascii=False, separators=(',', ':'))
    lines = [report['mode']+'  '+report['status']]
    lookup = {r['id']:r for g in ('matches','related') for r in report.get(g, ())}
    for group in ('matches', 'related'):
        if group == 'related' and report.get(group):
            lines.append('Referenced public types')
        for row in report.get(group, ()):
            p = row['source']
            where = p.get('identifier', p)
            path = f"{p['path']}:{where['line']}:{where['column']}"
            caller = ', '.join(row.get('visible_as', []))
            lines.append((caller+'  ' if caller else '')+path)
            lines.append(row['signature'])
            if row.get('docs'):
                lines.append(row['docs'])
            for spelling, target in row.get('references', {}).items():
                aliases = lookup[target].get('visible_as', [])
                if spelling not in aliases:
                    lines.append(spelling + ' → ' + (', '.join(aliases) if aliases else target+' (no direct alias)'))
            if 'observed_effects' in row:
                lines.append('Observed effects '+json.dumps(row['observed_effects'], ensure_ascii=False))
    if report.get('effects_scope'):
        lines.append(report['effects_scope'])
    return safe_text('\n'.join(lines))
