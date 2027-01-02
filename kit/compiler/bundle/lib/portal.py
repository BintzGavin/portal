#!/usr/bin/env python3
"""Explicit opt-in callable challenger; default is the untouched canonical CLI."""
import portal_layout as layout_names
import argparse, pathlib,sys, re, os, hashlib
if __name__=='__main__' and pathlib.Path(__file__).resolve().parents[1].joinpath('FRONTEND.bin').exists():
    try:
        from portal_image import activate
        activate()
    except (OSError,ValueError) as exc:
        print('portal: '+str(exc),file=sys.stderr)
        raise SystemExit(1)
from source_locations import diagnostic_label

def cli(argv=None, *, read_source=None, check_dependencies=None, session_receipt=None, jobs=1, full_driver=None):
    original_args=sys.argv
    args=list(original_args[1:] if argv is None else argv)
    # Graph projects never delegate to the ordinary edition parser.
    if args[:2]==['--edition','graph-v1']:
        import portal_core as canonical
    else:
        import portal_compiler as canonical
    def run_canonical():
        if read_source is None and check_dependencies is None:
            return canonical.main()
        return canonical.main(read_source=read_source,check_dependencies=check_dependencies)
    try:
        graph=args[:2]==['--edition','graph-v1']
        if graph:
            args=args[2:]
            if '--callables' in args:raise canonical.Error('graph edition and --callables are mutually exclusive')
        elif '--edition' in args:raise canonical.Error('compiler edition must be --edition graph-v1 before command')
        if not graph and '--callables' not in args:
            if any(a=='--native-manifest' or a.startswith('--native-manifest=') for a in args):raise canonical.Error('--native-manifest requires --callables')
            if args in (['-h'],['--help']):print('Portal experimental extension: add --callables to opt in to typed callables and generic nominal records. All other commands use the Portal compiler.')
            sys.argv=[original_args[0],*args]
            return run_canonical()
        if not graph:
            if args.count('--callables')!=1:raise canonical.Error('specify --callables once')
            args.remove('--callables')
        if args and args[0] in ('package-add','package-update','package-check'):
            from portal_frontend import PackageContext
            ctx=PackageContext()
            pp=argparse.ArgumentParser(prog='portal compiler',description='Offline pinned package operations using existing lock format')
            pp.add_argument('command',choices=['package-add','package-update','package-check'])
            pp.add_argument('root',type=pathlib.Path)
            pp.add_argument('source',type=pathlib.Path,nargs='?')
            pp.add_argument('--alias')
            pa=pp.parse_args(args)
            root=pa.root.resolve()
            if not (root/layout_names.project(root)).is_file():raise canonical.Error('package operation requires existing project portal.json')
            try:
                if pa.command=='package-check':
                    if pa.source or pa.alias:raise canonical.Error('package-check takes project root only')
                    ctx.verify(root);print('package lock verified');return
                if pa.source is None:raise canonical.Error('package source required')
                ctx.change(root,pa.source,pa.alias,pa.command=='package-update')
                return
            except ctx.PackageError as exc:raise ValueError(str(exc)) from exc
        p=argparse.ArgumentParser(prog='portal compiler',description='Experimental region-owned typed callables; no flag delegates canonical compiler')
        p.add_argument('command',choices=['build','check','emit-c','build-policy','effects'])
        p.add_argument('source',type=pathlib.Path)
        p.add_argument('-o',type=pathlib.Path)
        p.add_argument('--opt',choices=['O0','O1','O2','O3','Os'],default='O2')
        p.add_argument('--cc',default='gcc')
        p.add_argument('--incremental-dir',type=pathlib.Path)
        p.add_argument('--debug',action='store_true')
        p.add_argument('--short-span-reuse',action='store_true')
        p.add_argument('--source-root',type=pathlib.Path)
        p.add_argument('--fast-policy',action='store_true')
        p.add_argument('--allow-effects')
        p.add_argument('--local-header',type=pathlib.Path)
        p.add_argument('--local-object',type=pathlib.Path)
        p.add_argument('--local-library',choices=['curl'],action='append',default=[])
        p.add_argument('--effects-report-out',type=pathlib.Path)
        p.add_argument('--native-manifest',type=pathlib.Path)
        if graph:p.add_argument('--native-receipt')
        a=p.parse_args(args)
        if a.short_span_reuse and (a.command not in ('build','check','emit-c') or a.incremental_dir is not None or a.debug or a.native_manifest is not None or (graph and a.native_receipt is not None) or read_source is not None or full_driver is not None):
            raise canonical.Error('--short-span-reuse requires direct monolithic build/check/emit-c without native or retained session')
        source=a.source.resolve()
        reader=read_source or (lambda path:path.read_text(encoding='utf8'))
        project_root=a.source_root.resolve() if a.source_root else source.parent
        if not source.is_relative_to(project_root):raise canonical.Error('entry must be inside source root')
        source_guard=None
        shard_requested=(graph and a.incremental_dir is not None and
                         os.environ.get('PORTAL_INCREMENTAL_FUNCTION_SHARDS')=='1')
        if shard_requested:
            if a.command!='build' or a.native_receipt is not None or read_source is not None:
                raise canonical.Error('function shards require direct graph incremental build without native or retained session')
            from portal_receipts import tree
            snapshot=tree(project_root)
            def source_guard():
                if tree(project_root)!=snapshot:
                    raise ValueError('project sources changed during function-shard build; retry')
            def reader(path):
                resolved=path.resolve()
                raw=resolved.read_bytes()
                if snapshot.get(str(resolved))!=hashlib.sha256(raw).hexdigest():
                    raise ValueError('source changed during function-shard build; retry')
                return raw.decode('utf8').replace('\r\n','\n').replace('\r','\n')
        ctx=None;lock=None
        if (project_root/layout_names.lock(project_root)).exists() or (project_root/layout_names.vendor(project_root)).exists():
            from portal_frontend import PackageContext, CompilationPackageContext
            ctx=CompilationPackageContext() if graph and a.native_receipt is None and a.native_manifest is None else PackageContext()
            try:
                lock=ctx.verify(project_root)
                ctx.verify_imports(project_root,lock,[source])
            except ctx.PackageError as exc:raise ValueError(str(exc)) from exc
        bundle=None
        if graph and a.native_manifest is not None:
            raise canonical.Error("graph-v1 requires --native-receipt from native prepare instead of a raw manifest")
        if graph and a.native_receipt is not None:
            if read_source is not None and (session_receipt!=a.native_receipt or a.command!='build' or not a.incremental_dir):
                raise canonical.Error('native snapshot requires a prepared graph session build')
            if a.command not in ('build','check','effects'):
                raise canonical.Error('prepared graph native requires check, build or effects')
            from portal_prepared import Prepared,PreparedEmit
            bundle=Prepared(project_root,a.native_receipt,lock)
            if bundle.shared is not None and (a.command not in ('build','check') or a.incremental_dir is not None or read_source is not None):
                raise ValueError("prepared shared supports monolithic graph build/check only")
        if a.native_manifest is not None:
            if read_source is not None:raise canonical.Error('native manifest check does not accept local-only source snapshots')
            from portal_native import NativeBundle
            bundle=NativeBundle(project_root,a.native_manifest,lock)
        visited=set()
        def contains_callable(path):
            path=path.resolve()
            if path in visited or not path.is_relative_to(project_root):return False
            visited.add(path)
            try:tokens=canonical.scan(reader(path))
            except (canonical.Error,OSError,KeyError):return False
            if any(t.value=='fn' and tokens[i+1].value=='(' for i,t in enumerate(tokens[:-1])):return True
            if any([t.value for t in tokens[i:i+4]]==['result','<','vec','<'] for i in range(len(tokens)-3)):return True
            if any(t.kind=='id' and t.value in ('freeze_i64','frozen_i64_empty','frozen_i64_get','frozen_i64_length') for t in tokens):return True
            if any(t.kind=='id' and t.value in ('box','box_new','box_value') and tokens[i+1].value=='<' for i,t in enumerate(tokens[:-1])):return True
            if any(t.value=='record' and tokens[i+1].kind=='id' and tokens[i+2].value=='<' for i,t in enumerate(tokens[:-2])):return True
            # Inspect only leading declared local imports for opt-in discovery.
            # Canonical resolver still owns validation and package semantics.
            i=0
            while i<len(tokens)-1 and tokens[i].value=='use':
                if tokens[i+1].kind!='str':break
                target=canonical.json.loads(tokens[i+1].value);i+=2
                if i<len(tokens)-1 and tokens[i].value=='as':i+=2
                if i>=len(tokens) or tokens[i].value!=';':break
                i+=1
                if target.startswith('pkg:'):
                    if ctx is None:return True
                    try:child=ctx.named_import(project_root,path,target,lock)
                    except ctx.PackageError as exc:raise ValueError(str(exc)) from exc
                    if contains_callable(child):return True
                elif contains_callable(path.parent/target):return True
            return False
        used=graph or contains_callable(source) or bundle is not None
        # Without explicit callable type syntax, ordinary canonical files and their
        # imports use exactly their old compiler, flags and diagnostics.
        if not used:
            sys.argv=[original_args[0],*args];return run_canonical()
        if graph and a.debug:raise canonical.Error('graph-v1 debug is not qualified; use ordinary full or incremental build')
        if a.command=='build-policy' or (not graph and a.incremental_dir) or (a.debug and bundle is not None) or a.fast_policy or a.local_header or a.local_object or a.local_library:
            raise canonical.Error('callable mode supports monolithic check, emit-c, effects and build; native-manifest debug, live-policy, incremental and local C binding modes are not qualified')
        from portal_frontend import portal_compiler, lower_callable_project, compiler_session
        def load(path,root,foreign=None,read_source=None):
            if path.resolve()!=source:raise portal_compiler.Error('unexpected callable project entry')
            if not path.is_relative_to(root):raise portal_compiler.Error('entry must be inside source root')
            try:return lower_callable_project(path,root,read_source or reader,foreign,ctx,bundle)
            except portal_compiler.Error as exc:
                if getattr(exc,'import_location',False):raise
                msg=str(exc)
                m=re.match(r'line (\d+): (.*)',msg)
                if m:raise portal_compiler.Error(f'{path}:{m[1]}: {m[2]}') from exc
                if msg.startswith(str(path)+':'):raise
                raise portal_compiler.Error(f'{path}: {msg}') from exc
        if bundle is not None:
            # Strip the dedicated frontend-only option. The compiler core receives
            # the validated pinned bundle object through an explicit argument.
            tokens=[];i=0;seen=0
            while i<len(args):
                option='--native-receipt' if graph else '--native-manifest'
                if args[i]==option:seen+=1;i+=2;continue
                if args[i].startswith(option+'='):seen+=1;i+=1;continue
                tokens.append(args[i]);i+=1
            if seen!=1:raise canonical.Error('specify '+option+' once')
            args=tokens
        sys.argv=[original_args[0],*args]
        import source_locations as locations
        previous = locations.enabled
        try:
            if graph and a.command=='check':
                locations.enabled = True
            with compiler_session(bundle):
                if graph:
                    from portal_local_closure import LocalEmit
                    return portal_compiler.main(load_program=load,check_dependencies=check_dependencies,
                                      native_bundle=bundle,emitter_type=PreparedEmit if bundle is not None else LocalEmit,jobs=jobs,full_driver=full_driver,source_guard=source_guard)
                return portal_compiler.main(load_program=load,check_dependencies=check_dependencies,native_bundle=bundle)
        finally:
            locations.enabled = previous
    except (canonical.Error,OSError,RuntimeError,ValueError) as exc:
        print('portal:',exc,file=sys.stderr);raise SystemExit(1)
    finally:
        sys.argv=original_args

if __name__=='__main__':cli()
