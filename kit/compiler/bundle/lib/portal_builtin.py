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
import environment_codegen
import entropy_codegen
import namespace_codegen
import byte_codec_codegen
import buffer_patch_codegen
import stage_position_codegen
import float_wire_codegen
import portal_intrinsics

ROOT = Path(__file__).resolve().parents[1]
SCOPE = (
    "Fixed source-callable builtin signatures from compiler tables and selected "
    "fixed-arity intrinsic lowerings; no generic or overloaded signatures, "
    "generated helper names, literal-dependent syntax, or package exports in this view. Unmatched queries also discover selected intrinsic forms; use --intrinsics to list/search forms directly. "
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
    found['buffer_read_at']['effect_categories']=['file_read','mutable_collection']
    found['buffer_read_at']['constraints']=['Append 0–count available bytes directly into a buffer; count 1–1048576, nonnegative absolute offset, zero result means EOF.','No logical buffer change on read/argument error; capacity may grow. Reader sequential cursor and EOF state unchanged.']
    found['buffer_read_chunk']['effect_categories']=['file_read','mutable_collection']
    found['buffer_read_chunk']['constraints']=['Append 0–count available sequential bytes directly into a buffer; count 1–1048576, zero means EOF. Closed or borrowed input is an error.','Logical buffer unchanged on argument/read error; capacity can grow, stream cursor and error indicator may have advanced. No underlying-stream rollback.']
    add('reader_tell', ['reader'], 'result<i64>', position_codegen, 'lower')
    add('reader_seek', ['reader','i64'], 'result<i64>', position_codegen, 'lower')
    for name, params in edit_codegen.OPS.items():
        add(name, params, 'result<i64>', edit_codegen, 'OPS / lower')
    add(communicate.NAME, ['str','vec_str','str','i64','i64'], 'result<ProcessResult>', communicate, 'lower')
    add(affected.NAME, ['database'], 'result<i64>', affected, 'lower')
    add(environment_codegen.NAME, environment_codegen.PARAMS, environment_codegen.RESULT, environment_codegen, 'PARAMS / RESULT / lower')
    found[environment_codegen.NAME]['constraints'] = ['Reads one exact process environment variable; missing is an error, set-empty is successful.', 'Returns owned bytes; no mutation, enumeration or child-environment changes.']
    add(entropy_codegen.NAME, entropy_codegen.PARAMS, entropy_codegen.RESULT, entropy_codegen, 'PARAMS / RESULT / lower')
    found[entropy_codegen.NAME]['constraints'] = ['Returns 0–1 MiB owned bytes from the Linux getrandom kernel source. Non-deterministic entropy effect.', 'No weak fallback; failure returns no partial bytes. No worker or live policy access.']

    add(buffer_patch_codegen.NAME, buffer_patch_codegen.PARAMS, buffer_patch_codegen.RESULT, buffer_patch_codegen, 'PARAMS / RESULT / lower')
    add(stage_position_codegen.NAME, stage_position_codegen.PARAMS, stage_position_codegen.RESULT, stage_position_codegen, 'PARAMS / RESULT / lower')
    found[stage_position_codegen.NAME]['constraints']=['Patch up to 1 MiB inside an unpublished stage without changing append position. Invalid range is nonmutating; write failure poisons publication.', 'Requires the existing Linux unnamed-file stage; unavailable in workers and live policies.']
    found[buffer_patch_codegen.NAME]['constraints'] = ['Overwrite existing bytes in place; no growth, negative offsets and ranges beyond length return an error before mutation.', 'Empty patch at length succeeds; snapshots remain independent.']

    for name, result in byte_codec_codegen.OPS.items():
        add(name,byte_codec_codegen.PARAMS,result,byte_codec_codegen,'OPS / lower')
        found[name]['constraints'] = [
            'Byte strings include embedded NUL and invalid UTF-8. No implicit text conversion.',
            'Standard RFC 4648 base64 alphabet, required padding and zero pad bits; hex encoder lowercase, decoder both cases. Decoders reject malformed input without a partial result.'
        ]

    for name, params in namespace_codegen.OPS.items():
        add(name, params, namespace_codegen.RESULT, namespace_codegen, 'OPS / lower')
        found[name]['constraints'] = ['Explicit leaf name in descriptor-relative parent; no parent symlink traversal. Linux GNU only.', 'Create/remove empty directory or remove one entry; moves are same-filesystem, atomic no-replace. No recursive deletion.']

    add(namespace_codegen.PATCH,namespace_codegen.PATCH_PARAMS,namespace_codegen.PATCH_RESULT,namespace_codegen,'PATCH_PARAMS / PATCH_RESULT / lower')
    found[namespace_codegen.PATCH]['constraints']=['Checked fixed range existing regular file, no intentional growth; trusted stable/cooperating inode locks only.','Explicit status, observed bytes written, size and sync/close uncertainty; not atomic or rollback.']
    add(namespace_codegen.READ,namespace_codegen.READ_PARAMS,namespace_codegen.READ_RESULT,namespace_codegen,'READ_PARAMS / READ_RESULT / lower')
    found[namespace_codegen.READ]['constraints'] = ['Read owned exact bytes from one opened regular nofollow local entry, cap 0–64 MiB.', 'Reject growth above requested limit or close failure without partial result; use trusted parent directory.']

    for name in ('read_line_view','read_chunk_view'):
        found[name]['constraints'] = ['Requires a lexical arena; borrowed view lifetime is tied to arena.']

    for name in ('read_u64_le','read_u64_be'):
        found[name]['constraints'] = ['Read exactly eight bytes at a nonnegative in-span byte offset; result contains the full unsigned 64-bit range.']
    found['buffer_write_u64']['constraints'] = [
        'Third argument is a byte width: 1, 2, 4 or 8. Fourth argument: true for big-endian, false for little-endian.',
        'Rejects values not fitting the width without changing the existing buffer.'
    ]

    for name,(params,result) in float_wire_codegen.SIGNATURES.items():add(name,params,result,float_wire_codegen,"SIGNATURES / lower")
    for kind,n in (("f32",4),("f64",8)):
        for endian in ("le","be"):
            found["read_"+kind+"_"+endian]["constraints"]=[f"Read exactly {n} bytes at a nonnegative in-span offset in explicit byte order. Reject nonfinite IEEE encodings; preserve signed zero and subnormals.", "Local native use only; worker body support is not introduced."]
        found["buffer_write_"+kind]["constraints"]=[f"Append exactly {n} bytes. Third argument is true for big-endian, false for little-endian. Reject nonfinite values before mutation.", "Existing buffer allocation policy; no recoverable OOM guarantee."]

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


INTRINSIC_SCOPE = (
    "Selected intrinsic call forms from compiler grammar and lowering, not fixed declarations. "
    "Type variables are schematic; arity is inclusive [min,max]. Constraints are bounded, not exhaustive. "
    "No generated helpers, package exports or guarantee of concrete type/ownership validity."
)

def query(a):
    compiler=portal_core if a.callables else portal_compiler
    if a.batch is not None:
        return batch(a,compiler)
    symbolic=bool(a.intrinsics)
    items=sorted(portal_intrinsics.rows(compiler,origin),key=lambda r:r['id']) if symbolic else rows(a.callables)
    if a.query is not None:
        def select(candidates,forms=False):
            if a.contains:
                q=a.query.casefold()
                return [r for r in candidates if q in r['id'].casefold()
                        or q in r.get('signature','').casefold()
                        or any(q in e.casefold() for e in r['effect_categories'])
                        or (forms and any(q in v.casefold() for v in
                            [*(f['syntax'] for f in r['forms']),*r['constraints']]))]
            return [r for r in candidates if a.query in (r['name'],r['id'])]
        items=select(items,symbolic)
        if not items and not symbolic:
            items=select(sorted(portal_intrinsics.rows(compiler,origin),key=lambda r:r['id']),True)
            symbolic=bool(items)
    status='ok' if items else 'not-found'
    scope=INTRINSIC_SCOPE if symbolic else SCOPE
    report={'version':2 if symbolic else 1,'mode':'typed' if a.callables else 'ordinary',
            'status':status,'scope':scope,'effects_scope':EFFECT_SCOPE,'matches':items}
    if a.format=='text':
        lines=[report['mode']+'  '+status]
        for row in items:
            if row.get('forms'):
                for form in row['forms']:
                    lines.append(form['syntax'])
                    if 'example' in form:lines.append('  Example: '+form['example'])
            else:lines.append(row['signature'])
            lines.append('  '+row['source']['path']+' ('+row['source']['declaration']+')')
            lines.append('  Effects: '+(', '.join(row['effect_categories']) or row['effect_classification']))
            lines.extend('  '+note for note in row.get('constraints',[]))
            for contract in row.get('argument_values',[]):
                lines.append('  Argument '+str(contract['index']+1)+': '+', '.join(contract['values']))
                lines.append('  '+contract['note'])
        lines.extend([scope,EFFECT_SCOPE])
        print('\n'.join(lines))
    elif a.format=='compact':print(json.dumps(report,separators=(',',':')))
    else:print(json.dumps(report,indent=2))
    return 0 if status=='ok' else 2

BATCH_SCOPE=("Exact selected builtin declarations and schematic intrinsic forms; not exhaustive. "
             "Check concrete types, ownership and effects with the compiler. Arity is inclusive [min,max].")

def batch(a,compiler):
    fixed=[] if a.intrinsics else rows(a.callables)
    forms=sorted(portal_intrinsics.rows(compiler,origin),key=lambda r:r['id'])
    entries=[]
    for name in a.batch:
        found=[r for r in (*fixed,*forms) if name in (r['name'],r['id'])]
        identities={r['id'] for r in found}
        status=('not-found' if not found else 'ambiguous' if len(identities)>1 else
                'overloaded' if len(found)>1 or len(found[0].get('forms',[]))>1 else 'ok')
        entries.append({'query':name,'status':status,'matches':found})
    valid=[e for e in entries if e['status'] in ('ok','overloaded')]
    status='ok' if len(valid)==len(entries) else 'partial' if valid else 'not-found' if not any(e['matches'] for e in entries) else 'ambiguous'
    report={'version':3,'mode':'typed' if a.callables else 'ordinary','status':status,
            'scope':BATCH_SCOPE,'effects_scope':EFFECT_SCOPE,'results':entries}
    if a.format=='agent':print(agent_batch(report))
    elif a.format=='text':print(agent_batch(report,provenance=True))
    elif a.format=='compact':print(json.dumps(report,separators=(',',':')))
    else:print(json.dumps(report,indent=2))
    return 0 if status=='ok' else 2

def agent_batch(report,provenance=False):
    from collections import Counter
    notes=Counter(note for entry in report['results'] for row in entry['matches']
                  for note in row.get('constraints',[]))
    shared={note:i for i,(note,n) in enumerate((p for p in notes.items() if p[1]>1),1)}
    lines=[f"API batch v3 {report['mode']} {report['status']}",
           "Schematic forms; not exhaustive. Check types/ownership/effects. Effect categories do not establish purity."]
    for entry in report['results']:
        lines.append(f"{entry['query']}: {entry['status']}")
        for row in entry['matches']:
            for form in row.get('forms',[]):
                arity=form['arity'];extent=str(arity[0]) if arity[0]==arity[1] else f'{arity[0]}..{arity[1]}'
                lines.append(f"  {form['syntax']} [arity {extent}]"+(f" e.g. {form['example']}" if 'example' in form else ''))
            if 'signature' in row:lines.append('  '+row['signature'])
            lines.append('  effects: '+(','.join(row['effect_categories']) or row['effect_classification']))
            lines.extend(f'  [note {shared[n]}]' if n in shared else '  '+n for n in row.get('constraints',[]))
            for contract in row.get('argument_values',[]):
                lines.append('  arg '+str(contract['index']+1)+': '+', '.join(contract['values'])+'; '+contract['note'])
            if provenance:
                for source in [row['source'],*row.get('additional_sources',[])]:
                    lines.append("  source: "+source['path']+" ("+source['declaration']+") "+source['sha256'])
    if shared:lines.extend(f'[note {i}] {note}' for note,i in shared.items())
    if not provenance:lines.append('Full source provenance: --format compact.')
    return '\n'.join(lines)
