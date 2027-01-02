"""Source spans survive module resolution and monomorphization without changing AST shape."""
import json, re

class Located(tuple):
    def __new__(cls, value, source, line, column=None):
        obj = super().__new__(cls, value)
        obj.source = source
        obj.line = line
        obj.column = column
        return obj


def carry(original, value):
    return Located(value, original.source, original.line, original.column) if isinstance(original, Located) else value


def label(node):
    return f'{node.source}:{node.line}' if isinstance(node, Located) else None


def diagnostic_label(node):
    if not isinstance(node, Located) or node.source is None or node.line is None:
        return None
    return f"{node.source}:{node.line}" + (f":{node.column}" if node.column is not None else "")


def directive(node):
    return '#line '+str(node.line)+' '+json.dumps(str(node.source), ensure_ascii=False)


def annotate(node, chunks):
    # A nested block has already annotated its own instructions. Each normal
    # emitted C line is reset to the source statement, not guessed by offset.
    if not isinstance(node, Located):
        return chunks
    result=[]
    for chunk in chunks:
        mapped=False
        for line in chunk.splitlines():
            if line.startswith('#line '): mapped=True
            if not mapped: result.append(directive(node))
            result.append(line)
    return result


# Keep qualified tokens for all clients and other names for Assist. Preserve AST
# shape and string equality for the compiler and for dictionary lookups.
enabled = False


class Name(str):
    def __new__(cls, value, path, first, last):
        obj = super().__new__(cls, value)
        obj.path, obj.first, obj.last = path, first, last
        return obj


def resolved_call(authored, resolved):
    """Retain the actual source token through module symbol resolution.
    
    The compiler still compares and hashes the resolved symbol as a string.
    In unannotated checking, preserve the original resolver result verbatim.
    """
    if isinstance(authored, Name) and not isinstance(resolved, Name) and (enabled or resolved.startswith("__m_") and not resolved.startswith("__m_intrinsic_")):
        return Name(resolved, authored.path, authored.first, authored.last)
    return resolved


def argument_need(emitter, got, want, name, index, params, result):
    """Decorate a real argument type check, without changing its semantics."""
    if not enabled or got == want or not isinstance(name, Name):
        emitter.need(got, want)
        return
    # The existing type checker owns validity (including aggregate constraints).
    # We only add evidence to its own error, never invent a signature.
    try:
        emitter.need(got, want)
    except Exception as error:
        existing = getattr(error, 'assist', None)
        if existing is None or existing[0] != 'type.mismatch':
            raise
        call = call_signature(name, params, result)
        call['argument'] = index+1
        note(error, 'type.mismatch', name.path, name.last, expected=want, actual=got, call=call)
        raise


def call_signature(name, params, result):
    token = name.last
    callee = name.first.value if name.first is token else name.first.value+'::'+token.value
    return {'name':callee, 'parameterTypes':list(params), 'returnType':result}


def call_arity(error, name, params, result, actual):
    metadata = {}
    if isinstance(name, Name) and name.path and str(name).startswith('__m_') and not str(name).startswith('__m_intrinsic_'):
        call = call_signature(name, params, result)
        metadata['call'] = call
        error.direct_arity = (name.path, name.last.line, name.last.column)
        return positioned(error, 'call.arity', name.path, name.last,
                          f"{call['name']}: wrong argument count (expected {len(params)}, got {actual})",
                          expected=len(params), actual=actual, **metadata)
    if enabled and isinstance(name, Name):
        metadata['call'] = call_signature(name, params, result)
    return note(error, 'call.arity', getattr(name,'path',None), getattr(name,'last',None),
                expected=len(params), actual=actual, **metadata)


def note(error, code, path=None, token=None, **data):
    if enabled:
        error.assist = (code, path, token, data)
    return error


def unresolved(error, code, name, choices, *, first=False):
    if enabled and isinstance(name, Name):
        token = name.first if first else name.last
        candidate = suggestion(token, {'choices':choices})
        detail = str(error)
        if candidate:
            detail += f" (did you mean '{candidate}'?)"
        return positioned(error, code, name.path, token, detail,
                          choices=(candidate,) if candidate else ())
    return error


def nearby(a, b):
    """One insertion, deletion, substitution or adjacent swap, in linear time."""
    if len(a) > len(b):
        return nearby(b, a)
    if len(b) - len(a) > 1 or a == b:
        return False
    i = next((i for i, c in enumerate(a) if c != b[i]), len(a))
    if len(a) < len(b):
        return a[i:] == b[i+1:]
    return a[i+1:] == b[i+1:] or (a[i:i+2] == b[i:i+2][::-1] and a[i+2:] == b[i+2:])


def suggestion(token, data):
    if token.kind == 'id' and len(token.value) >= 3:
        matches = set()
        for name in data.get('choices', ()):
            if (not name.startswith('__') and re.fullmatch(r'[A-Za-z_]\w*', name)
                    and nearby(token.value, name)):
                matches.add(name)
                if len(matches) > 1:
                    return None
        if matches:
            return matches.pop()
    return None

class AuthoredType(str):
    """Token interval for one written type, before flattening or signature interning."""
    def reference(self, name):
        alias, symbol = name.split('::', 1)
        for i in range(self.start + 1, self.stop - 1):
            if self.tokens[i].value != '::':
                continue
            left, right = self.tokens[i-1], self.tokens[i+1]
            if (left.kind == right.kind == 'id' and left.value == alias and
                    right.value == symbol):
                return Name(name, self.path, left, right)
        return None


def authored_type(value, parser, start):
    # Keep a view of existing tokens. A nested signature may hide all module
    # qualifiers in its interned key. Use the caller's own spelling in that case.
    if '::' not in value and '__pc_sig_' not in value:
        return value
    ref = AuthoredType(value)
    ref.path, ref.tokens = parser.filename, parser.t
    ref.start, ref.stop = start, parser.i
    return ref


def import_error(error_type, name, aliases, modules, origin=None):
    """Only called after qualified lookup failed. Never re-open source files."""
    alias, symbol = name.split('::', 1)
    def public(target):
        if origin is None:
            return target[4]
        records = {n.partition('<')[0] for n, _ in target[0]}
        return records.intersection(target[4])

    missing_alias = alias not in aliases
    if missing_alias:
        code, message = 'name.alias', 'unknown module alias '+alias
        choices = (a for a, p in aliases.items() if symbol in public(modules[p]))
    else:
        target = modules[aliases[alias]]
        code, message = 'name.export', 'module symbol is private or missing '+name
        choices = () if symbol in target[2] else public(target)
    ref = origin.reference(name) if isinstance(origin, AuthoredType) else name
    if not isinstance(ref, Name) or not ref.path:
        return error_type(message)
    token = ref.first if missing_alias else ref.last
    candidate = suggestion(token, {'choices':choices})
    if candidate:
        message += f" (did you mean '{candidate}'?)"
    return positioned(error_type(message), code, ref.path, token, message,
                      choices=(candidate,) if candidate else ())


def positioned(error, code, path, token, detail, **data):
    if path is not None:
        error.args = (f'{path}:{token.line}:{token.column}: {detail}',)
        error.located = error.import_location = True
        error.project_location = (code, path, token, detail)
    return note(error, code, path, token, **data)


def syntax(error, code, path, token, **data):
    detail = str(error).removeprefix(f'line {token.line}: ').removesuffix(f' (column {token.column})')
    return positioned(error, code, path, token, detail, **data)


def imported(error_type, source, token, loader, target, *args):
    # Blame only this exact edge. A missing transitive child belongs to its
    # own use statement. Root escape checks stay in the canonical loader.
    try:
        return loader(target, *args)
    except (FileNotFoundError, NotADirectoryError, IsADirectoryError) as exc:
        if str(target.resolve()) != exc.filename:
            raise
        detail = 'cannot open local module '+token.value+' (check the path relative to this file)'
        raise positioned(error_type(detail), 'source.import', source, token, detail) from exc


def module_name(error_type, path, token):
    try:
        name = json.loads(token.value)
    except json.JSONDecodeError as exc:
        raise syntax(error_type('invalid escape in module filename'), 'syntax.import', path, token) from exc
    if '\x00' in name:
        raise syntax(error_type('module filename contains NUL'), 'syntax.import', path, token)
    return name

def related_direct_arities(error, emitter):
    """Report other decidable direct-call arities without trying to recover type state.
    Called only after the real semantic emitter rejected such a call. Signatures
    have already been checked. This is not general semantic error recovery.
    """
    first = getattr(error, 'direct_arity', None)
    if first is None:
        return
    ordinary = {n for n, _, _, _ in emitter.fs
                if n not in emitter.generic_labels and n not in emitter.foreign}
    seen = {first}
    related = []
    # Generic expansions and local callable rewrites cannot establish additional
    # direct source calls here. Only retained source tokens and ordinary resolved
    # function identities are eligible. A bounded iterative walk avoids recursion.
    pending = [b for n, _, _, b in reversed(emitter.fs) if n in ordinary]
    while pending and len(related) < 32:
        node = pending.pop()
        if not isinstance(node, (list, tuple)):
            continue
        if len(node) == 3 and node[0] == 'call':
            name, args = node[1:]
            if (isinstance(name, Name) and name.path and name in ordinary
                    and str(name).startswith('__m_') and not str(name).startswith('__m_intrinsic_')
                    and name in emitter.sig and isinstance(args, list)):
                params, result = emitter.sig[name]
                if len(args) != len(params):
                    at = (name.path, name.last.line, name.last.column)
                    if at not in seen:
                        seen.add(at)
                        call = call_signature(name, params, result)
                        related.append(f"{at[0]}:{at[1]}:{at[2]}: {call['name']}: wrong argument count (expected {len(params)}, got {len(args)})")
        pending.extend(reversed(node))
    if related:
        error.args = (str(error) + "\nadditional direct-call arity errors (argument types not checked):\n" + "\n".join(related),)
