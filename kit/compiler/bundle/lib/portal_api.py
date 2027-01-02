#!/usr/bin/env python3
"""Read-only API discovery from the selected Portal compiler's declaration grammar."""
import portal_layout as layout_names
import argparse, bisect, hashlib, json, pathlib, re, subprocess, sys
import portal_workspace, portal_compiler, packages, portal_packages, portal_core, portal_guide
from generics import split_template
from portal_frontend import CallableParser, PackageContext
from stdlib_catalog import read_catalog, CatalogError

class ApiError(ValueError): pass

def digest(data): return hashlib.sha256(data).hexdigest()

def parsed(path, typed):
    data=path.read_bytes(); source=data.decode('utf-8')
    base=CallableParser if typed else portal_compiler.Parser
    class LocatedParser(base):
        def __init__(self):
            super().__init__(source,path); self.depth=0; self.starts=[]
        def block(self):
            t=self.tok(); self.depth+=1
            try: result=super().block()
            finally: self.depth-=1
            if not self.depth:self.starts.append(t)
            return result
    try:
        p=LocatedParser(); p.package_scan=typed
        uses, records, functions=p.program()
    except (portal_compiler.Error,portal_core.Error) as exc: raise ApiError(f'{path}: {exc}') from exc
    if len(functions)!=len(p.starts):raise ApiError(f'{path}: parser declaration span mismatch')
    return data, source, p, uses, records, functions

def declarations(path, typed, identity, provenance, parsed_source=None, context=None):
    data, source, p, uses, records, functions=parsed_source or parsed(path,typed)
    lines=source.split('\n')
    starts=[0]
    for line in source.split('\n')[:-1]:starts.append(starts[-1]+len(line)+1)
    def offset(t):return starts[t.line-1]+t.column-1
    def item(n,kind,lo,hi,t,identifier,r=None):
        sig=source[lo:hi].rstrip();hi=lo+len(sig)
        row={'id':identity+'::'+n,'name':n,'kind':kind,'signature':sig,
             'source':{'path':identity,'line':t.line,'column':t.column,'signature_span_codepoints':[lo,hi],'sha256':digest(data)},
             'provenance':provenance}
        if context:
            start=offset(identifier)
            row['source']['identifier']={'line':identifier.line,'column':identifier.column,
                'span_codepoints':[start,start+len(n)]}
        first=bisect.bisect_right(starts,lo)
        if not source[starts[first-1]:lo].strip():
            note=portal_guide.docs(lines,first)
            if note:row['docs']=note
        if kind=='function':row['return_kind']='result' if r.startswith('result<') else 'value'
        return row
    # Function starts come from compiler Located AST nodes; top-level function
    # body openings come from the compiler's own block parser, not text regex.
    out=[]; tokens_by_position={(t.line,t.column):i for i,t in enumerate(p.t)}
    for f,b in zip(functions,p.starts):
        n,_,r,_=f; base,_=split_template(n)
        if base in p.exports:
            k=tokens_by_position[(f.line,f.column)]
            if k==0 or p.t[k-1].value!='pub':raise ApiError(f'{path}: parser export span mismatch')
            out.append(item(base,'function',offset(p.t[k-1]),offset(b),f,p.t[k+1],r))
    # Record spans use only compiler tokens and the parser's authoritative
    # declaration list. At brace depth zero, a pub record/enum token starts
    # the declaration; the matching body brace ends its exact source span.
    record_names={}
    for encoded,fields in records:
        n=split_template(encoded)[0]
        if n in p.exports:
            if n in record_names:raise ApiError(f'{path}: duplicate exported record {n}')
            record_names[n]=fields
    depth=0; records_seen=set(); ts=p.t
    for i,t in enumerate(ts):
        if depth==0 and t.value=='pub' and i+3<len(ts) and ts[i+1].value in ('record','enum'):
            n=ts[i+2].value; fields=record_names.get(n)
            if fields is None:continue
            if n in records_seen:raise ApiError(f'{path}: duplicate exported record {n}')
            records_seen.add(n); j=i+3
            while j<len(ts) and ts[j].value!='}':j+=1
            if j==len(ts):raise ApiError(f'{path}: parser record span mismatch')
            kind='enum' if portal_compiler.enum_decl(fields) else 'record'
            out.append(item(n,kind,offset(t),offset(ts[j])+1,t,ts[i+2]))
        if t.value=='{': depth+=1
        elif t.value=='}':depth-=1
    if records_seen!=set(record_names):raise ApiError(f'{path}: parser record span mismatch')
    if len({x['id'] for x in out})!=len(out):raise ApiError(f'{path}: duplicate exported declaration')
    return out,uses

def project(root,typed,module,graph=False,context=None):
    name,entry,tests,native=portal_workspace.read_manifest(root,with_native=True,graph=graph)
    api=PackageContext() if typed else packages
    roots=[root/context.origin] if context else [entry,*tests]
    lock=api.verify(root); api.verify_imports(root,lock,roots)
    seen=set(); visiting=set(); rows=[]; vendor=root/layout_names.vendor(root)
    def visit(path):
        path=path.resolve()
        if path in visiting:raise ApiError('cyclic module import')
        if path in seen:return
        if not path.is_relative_to(root):raise ApiError('module escapes project root')
        visiting.add(path)
        rel=path.relative_to(root).as_posix(); provenance={'kind':'project','project':name}
        owner=None
        if path.is_relative_to(vendor):
            parts=path.relative_to(vendor).parts
            if len(parts)<2 or parts[0] not in lock['packages']:raise ApiError('unlocked package module')
            owner=parts[0]; rec=lock['packages'][owner]
            provenance={'kind':'project-lock','alias':owner,'name':rec['manifest']['name'],'version':rec['manifest']['version'],'package_sha256':rec['sha256']}
        parsed_source=parsed(path,typed)
        rr,uses=declarations(path,typed,rel,provenance,parsed_source,context)
        # Pinned package consumers can import only the public entry; internal
        # modules are traversed for completeness but never advertised as API.
        if owner is None or path==vendor/owner/lock['packages'][owner]['manifest']['entry']:
            rows.extend(rr)
        if typed and any(not isinstance(use,tuple) for use in uses):raise ApiError('typed projects require explicit module aliases: '+rel)
        targets=[]
        for use in uses:
            spec=use[0] if isinstance(use,tuple) else use
            target=api.named_import(root,path,spec,lock) if spec.startswith('pkg:') else (path.parent/spec).resolve()
            visit(target)
            targets.append(target.resolve().relative_to(root).as_posix())
        if context:
            context.observe(rel,parsed_source,targets)
            if context.origin==rel:context.caller_digest=digest(parsed_source[0])
        visiting.remove(path); seen.add(path)
    for path in roots:visit(path)
    if module:
        target=portal_workspace.contained(root,module,'module','.portal',True)
        if target.is_relative_to(vendor):raise ApiError('--module must name a project-local module')
        api.verify_imports(root,lock,[target]);visit(target)
    if not context:
        for alias,rec in sorted(lock['packages'].items()):visit(vendor/alias/rec['manifest']['entry'])
    return rows,[entry,*tests],native

def catalog(sdk,typed,name):
    defaults,versions=read_catalog(sdk)
    pair=defaults.get(name) or versions.get(name)
    if pair is None:raise ApiError('unknown installed catalog package '+name)
    meta,root=pair
    # Use the same lock digest as add-stdlib; mode-specific import validation
    # avoids advertising typed-only signatures in ordinary mode.
    try:
        info,_=portal_packages.load_package(root,PackageContext().parse) if typed else packages.load_package(root)
    except (packages.PackageError,portal_packages.PackageError) as exc:
        if not typed:
            try:portal_packages.load_package(root,PackageContext().parse)
            except (portal_packages.PackageError,ValueError):raise ApiError(str(exc)) from exc
            raise ApiError('package requires explicit --callables; retry in typed mode') from exc
        raise ApiError(str(exc)) from exc
    identity=(root/meta['entry']).relative_to(sdk).as_posix()
    provenance={'kind':'installed-catalog','name':meta['name'],'version':meta['version'],'package_sha256':info['sha256'],'sdk_manifest_sha256':digest((sdk/'SHA256SUMS').read_bytes())}
    return declarations(root/meta['entry'],typed,identity,provenance)[0]

def checked_effects(root,typed,entries,native,rows,graph=False):
    if native:raise ApiError('--effects does not support project-local native configuration')
    compiler=pathlib.Path(__file__).resolve().with_name('portal.py' if typed else 'portal_compiler.py')
    # The compiler's symbol is the actual emitted function identity. Ordinary
    # (including opted-in callable) functions keep either the declared name or
    # the compiler's exact per-module mangling. Generic labels are readable,
    # not necessarily unique; validate the specialization symbol against its
    # original template/type key before attributing it. If that key cannot be
    # reconstructed from the report (e.g. a mangled type name or a lowered
    # typed helper), omit the instance rather than infer an effect from a line.
    by_origin={}
    for row in rows:
        if row['kind']!='function':continue
        path=row['source']['path']; line=row['source']['line']; name=row['name']
        row['observed_effects']=[]
        qualified='__m_'+digest(path.encode())[:24]+'_'+name
        by_origin.setdefault((path,line),[]).append((row,(name,qualified)))
    for source in entries:
        args=[sys.executable,'-B',str(compiler),*(['--edition','graph-v1'] if graph else ['--callables'] if typed else []),'effects',str(source),'--source-root',str(root)]
        p=subprocess.run(args,cwd=root,capture_output=True,text=True)
        if p.returncode:raise ApiError('compiler effects failed: '+p.stderr.strip())
        report=json.loads(p.stdout)
        for fn in report['functions']:
            matches=[]
            for row,names in by_origin.get((fn['source'],fn['line']),[]):
                symbol=fn['symbol']; label=fn['name']
                direct=symbol in names
                generic=False
                prefix=row['name']+'::<'
                if symbol.startswith('__g_') and label.startswith(prefix) and label.endswith('>'):
                    args=tuple(label[len(prefix):-1].split(','))
                    # generics.specialize derives its symbol from repr(key).
                    # Module-pinned type names may have been shortened by the
                    # readable report; hash mismatch intentionally omits them.
                    generic=any(symbol=='__g_'+digest(repr((n,args)).encode())[:32] for n in names)
                if direct or generic:matches.append(row)
            if len(matches)==1:
                matches[0]['observed_effects'].append({'entry':source.relative_to(root).as_posix(),'instance':fn['name'],'direct':fn['direct'],'transitive':fn['transitive']})

def main(argv=None):
    p=argparse.ArgumentParser(prog='portal api',description=__doc__)
    p.add_argument('--callables',action='store_true',help='use typed parser, not ordinary grammar')
    p.add_argument('--from',dest='origin',help='project-local caller file, for typed and graph-v1 projects')
    p.add_argument('--at',help='qualified name under LINE:COLUMN in --from (one-based Unicode code points)')
    p.add_argument('--format',choices=['json','compact','text','agent'],default='json')
    group=p.add_mutually_exclusive_group();group.add_argument('--project',type=pathlib.Path);group.add_argument('--stdlib',help='installed package NAME[@VERSION]');group.add_argument('--builtin',action='store_true',help='fixed compiler builtin signatures, no project required')
    p.add_argument('--intrinsics',action='store_true',help='list or search selected special call forms (requires --builtin)')
    p.add_argument('--json-contracts',action='store_true',help='project actual checked typed JSON codec document shapes (graph-v1)')
    p.add_argument('--batch',nargs='+',metavar='NAME',help='one to 32 distinct exact builtin names or IDs (requires --builtin)')
    p.add_argument('--module',help='include an explicit additional project-local module')
    p.add_argument('--effects',action='store_true',help='also check project entries and report observed source effect categories')
    p.add_argument('--contains',action='store_true',help='case-insensitive substring search across identifier/signature (builtin: also capability categories), allow multiple')
    p.add_argument('query',nargs='?',help='exact export name or fully qualified id; omit to list')
    a=p.parse_args(argv)
    try:
        if a.json_contracts:
            if a.callables or a.origin is not None or a.at is not None or a.stdlib is not None or a.builtin or a.intrinsics or a.batch is not None or a.effects or a.contains or a.query is not None or a.format=='agent':
                raise ApiError('--json-contracts requires graph-v1 project and optional exact manifest --module; excludes other API lookup modes and agent format')
            from portal_json_contract import analyze,render
            report=analyze(portal_workspace.locate(a.project or pathlib.Path.cwd()),a.module)
            print(render(report,a.format));return 0
        graph=False;context=None
        if a.at is not None and (a.origin is None or a.query is not None or a.contains):
            raise ApiError('--at requires --from and excludes an explicit query or --contains')
        if a.origin is not None and (a.stdlib or a.module):
            raise ApiError('--from is a project caller, separate from --module and --stdlib')
        if a.contains and a.query is None:raise ApiError('--contains requires a query')
        if a.intrinsics and not a.builtin:raise ApiError('--intrinsics requires --builtin')
        if a.batch is not None:
            if not a.builtin or a.query is not None or a.contains:
                raise ApiError('--batch requires --builtin and excludes positional query and --contains')
            if len(a.batch)>32 or len(set(a.batch))!=len(a.batch) or any(
                    len(n)>256 or re.fullmatch(r'(?:builtin::)?[A-Za-z_][A-Za-z0-9_]*',n) is None for n in a.batch):
                raise ApiError('--batch requires 1–32 distinct ASCII identifiers or builtin::NAME IDs of at most 256 characters')
        if a.format=='agent' and a.batch is None:raise ApiError('--format agent requires --batch')
        if a.builtin:
            if a.origin or a.at or a.module or a.effects:
                raise ApiError('--builtin excludes --from, --at, --module and --effects (direct capability classes are included)')
            from portal_builtin import query
            return query(a)
        if a.stdlib:
            if a.module or a.effects:raise ApiError('--module and --effects are project-only')
            rows=catalog(pathlib.Path(__file__).resolve().parents[1],a.callables,a.stdlib)
        else:
            root=portal_workspace.locate(a.project or pathlib.Path.cwd())
            desc=portal_workspace.manifest_data(root)
            graph=isinstance(desc,dict) and desc.get('edition')=='graph-v1'
            typed=graph or a.callables
            if a.origin is not None:
                if not typed:raise ApiError('--from requires graph-v1 or --callables')
                origin=portal_workspace.contained(root,a.origin,'caller','.portal',True)
                if origin.is_relative_to(root/layout_names.vendor(root)):raise ApiError('caller must be a project-local module')
                context=portal_guide.Context(origin.relative_to(root).as_posix(),a.at)
            rows,entries,native=project(root,typed,a.module,graph,context)
            if a.effects:checked_effects(root,typed,entries,native,rows,graph)
        all_rows=sorted(rows,key=lambda x:x['id'])
        rows=context.visible(all_rows) if context else all_rows
        if context and a.at is not None:
            if not context.query:raise ApiError('caller reference unavailable')
            a.query=context.query
        if a.query is not None:
            if a.contains:
                q=a.query.casefold();rows=[x for x in rows if q in x['id'].casefold() or q in x['signature'].casefold() or any(q in n.casefold() for n in x.get('visible_as',[]))]
            else:rows=[x for x in rows if a.query in (x['id'],x['name'],*x.get('visible_as',[]))]
        status='ok'
        if a.query is not None and not rows:status='not-found'
        elif a.query is not None and not a.contains and len(rows)>1:status='ambiguous'
        report={'version':1,'mode':'graph-v1' if graph else 'typed' if a.callables else 'ordinary','status':status,
                          'scope':'parsed public source declarations; not a complete typecheck or runtime guarantee',
                          'effects_scope':'checked entry instances only; instances without verified declaration identity omitted; empty is unobserved, not pure' if a.effects else None,
                          'matches':rows}
        if context:
            report['from']=context.origin
            report['caller_sha256']=context.caller_digest
            if context.query:report['reference']=context.query
            if a.query is not None and not a.contains and status=='ok':
                report['related']=context.related(all_rows,rows)
        print(portal_guide.render(report,a.format))
        return 0 if status=='ok' else 2
    except (ApiError,portal_workspace.ProjectError,portal_compiler.Error,portal_core.Error,RecursionError,packages.PackageError,portal_packages.PackageError,CatalogError,OSError,UnicodeError,ValueError) as exc:
        print('portal api: '+str(exc),file=sys.stderr); return 1
if __name__=='__main__':sys.exit(main())
