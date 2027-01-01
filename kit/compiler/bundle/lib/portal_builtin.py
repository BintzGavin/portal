"""Read-only inventory of fixed source-callable compiler signatures.

This intentionally indexes a bounded subset. No source inspection or native
execution is necessary to query it, and an absent name is not proof that it is
unavailable. Lowering-specific signatures are kept next to their provenance.
"""
import hashlib, json
from pathlib import Path

import portal_compiler
import portal_core
import portal_frontend
import effect_report
import numeric_codegen
import math_codegen
import position_codegen
import edit_codegen
import communicate
import affected

ROOT = Path(__file__).resolve().parents[1]
SCOPE = (
    "Fixed source-callable builtin signatures from compiler tables and selected "
    "fixed-arity intrinsic lowerings; no generic or overloaded signatures, "
    "generated helper names, literal-dependent syntax, or package exports. "
    "Subject to contextual restrictions and local name shadowing. Not a typecheck, availability guarantee, or exhaustive language API."
)
EFFECT_SCOPE = (
    "Direct source capability categories from effect_report; no category "
    "reported does not imply purity, safety or absence of runtime effects."
)


def origin(module, declaration):
    path = Path(module.__file__).resolve()
    return {
        'path': path.relative_to(ROOT).as_posix(),
        'declaration': declaration,
        'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
    }


def rows(typed):
    compiler = portal_core if typed else portal_compiler
    found = {}
    def add(name, params, result, module, declaration):
        if name.startswith('__'):
            return
        if name in found:
            raise ValueError('duplicate builtin signature '+name)
        effect = effect_report.CLASS.get(name) or effect_report.CLASS.get('__m_intrinsic_'+name)
        known = name in effect_report.PLAIN or '__m_intrinsic_'+name in effect_report.PLAIN
        row = {'id':'builtin::'+name, 'name':name, 'kind':'builtin',
               'signature':f'{name}({", ".join(params)}) -> {result}',
               'parameters':list(params), 'returns':result,
               'return_kind':'result' if result.startswith('result<') else 'value',
               'source':origin(module, declaration),
               'effect_categories':[effect] if effect else [],
               'effect_classification':'classified' if effect else 'no-category' if known else 'unknown'}
        found[name] = row

    for name, (params, result) in compiler.BUILTINS.items():
        add(name, params, result, compiler, 'BUILTINS')

    if typed:
        # The typed compiler owns these extensions in a scoped session; the
        # session restores compiler globals when the snapshot is complete.
        with portal_frontend.compiler_session():
            for name, (params, result) in compiler.BUILTINS.items():
                if name not in found:
                    add(name, params, result, portal_frontend, 'compiler_session')
    for name, spec in numeric_codegen.OPS.items():
        if spec is not None:
            params, result, _ = spec
            add(name, params, result, numeric_codegen, 'OPS')
    for name in math_codegen.OPS:
        fn = name.removeprefix('try_')
        result = 'result<f64>' if name != fn else 'f64'
        add(name, ['f64'] * math_codegen.ARITY[fn], result, math_codegen, 'ARITY / lower')
    for name, (params, result) in position_codegen.INPUT.items():
        add(name, params, result, position_codegen, 'INPUT')
    add('reader_tell', ['reader'], 'result<i64>', position_codegen, 'lower')
    add('reader_seek', ['reader','i64'], 'result<i64>', position_codegen, 'lower')
    for name, params in edit_codegen.OPS.items():
        add(name, params, 'result<i64>', edit_codegen, 'OPS / lower')
    add(communicate.NAME, ['str','vec_str','str','i64','i64'], 'result<ProcessResult>', communicate, 'lower')
    add(affected.NAME, ['database'], 'result<i64>', affected, 'lower')

    for name in ('read_line_view','read_chunk_view'):
        found[name]['constraints'] = ['Requires a lexical arena; borrowed view lifetime is tied to arena.']

    for name in ('read_u64_le','read_u64_be'):
        found[name]['constraints'] = ['Read exactly eight bytes at a nonnegative in-span byte offset; result contains the full unsigned 64-bit range.']
    found['buffer_write_u64']['constraints'] = [
        'Third argument is a byte width: 1, 2, 4 or 8. Fourth argument: true for big-endian, false for little-endian.',
        'Rejects values not fitting the width without changing the existing buffer.'
    ]

    # This is an explicit, documented value contract, not a type signature or
    # inferred capability restriction. Keep its provenance separate.
    if 'db_open_mode' in found:
        doc = ROOT/'docs/SQLITE.md'
        found['db_open_mode']['argument_values'] = [{
            'index':1, 'values':['read-only','read-write','create'],
            'source':{'path':doc.relative_to(ROOT).as_posix(),
                      'sha256':hashlib.sha256(doc.read_bytes()).hexdigest()},
            'note':'Modes constrain main-database access, not filesystem access or other SQL side effects.'
        }]
    return sorted(found.values(), key=lambda r:r['id'])


def query(a):
    items = rows(a.callables)
    if a.query is not None:
        if a.contains:
            q = a.query.casefold()
            items = [r for r in items if q in r['id'].casefold() or q in r['signature'].casefold() or any(q in e.casefold() for e in r['effect_categories'])]
        else:
            items = [r for r in items if a.query in (r['name'],r['id'])]
    status = 'ok' if items else 'not-found'
    report = {'version':1, 'mode':'typed' if a.callables else 'ordinary',
              'status':status, 'scope':SCOPE, 'effects_scope':EFFECT_SCOPE,
              'matches':items}
    if a.format == 'text':
        lines = [report['mode']+'  '+status]
        for row in items:
            lines.append(row['signature'])
            lines.append('  '+row['source']['path']+' ('+row['source']['declaration']+')')
            lines.append('  Effects: '+(', '.join(row['effect_categories']) or row['effect_classification']))
            lines.extend('  '+note for note in row.get('constraints', []))
            for contract in row.get('argument_values', []):
                lines.append('  Argument '+str(contract['index']+1)+': '+', '.join(contract['values']))
                lines.append('  '+contract['note'])
        lines.extend([SCOPE,EFFECT_SCOPE])
        print('\n'.join(lines))
    elif a.format == 'compact':
        print(json.dumps(report,separators=(',',':')))
    else:
        print(json.dumps(report,indent=2))
    return 0 if status == 'ok' else 2
