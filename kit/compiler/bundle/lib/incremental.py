"""ABI-wide invalidation, module-local objects, unconditional native relink.

The B5 front end still validates the entire transitive source graph on every build.
One process owns arena and argument globals across all translation units.
"""
import hashlib, json, os, pathlib, re, shutil, subprocess, tempfile, time

# Installed in an isolated graph-session child only.
session=None
# Set only in isolated retained root workers, including forced revalidation.
root_locks=None

def sha_bytes(*parts):
    h=hashlib.sha256()
    for b in parts:
        if isinstance(b,str): b=b.encode()
        h.update(len(b).to_bytes(8,'little'));h.update(b)
    return h.hexdigest()

def compiler_identity(cc):
    # Conservative resolved driver/subprogram metadata and explicit compile configuration.
    driver=pathlib.Path(shutil.which(cc) or cc).resolve(strict=True)
    paths={driver}
    for tool in ('cc1','as'):
        name=subprocess.check_output([str(driver),'-print-prog-name='+tool],text=True).strip()
        p=pathlib.Path(shutil.which(name) or name)
        if p.exists():paths.add(p.resolve())
    metadata=[(str(p),p.stat().st_size,p.stat().st_mtime_ns) for p in sorted(paths)]
    # An alternate sysroot/toolchain can affect C system includes. Include environment
    # and installed headers' package metadata (Linux); user may use a fresh cache after
    # changing platform toolchain files without changing their timestamps.
    headers=[]
    for p in (pathlib.Path('/usr/include'),pathlib.Path('/var/lib/dpkg/status')):
        if p.exists():headers.append((str(p),p.stat().st_mtime_ns))
    # Do not enumerate unrelated inherited environment data, such as credentials,
    # orchestration run IDs, editor state, etc. PATH affects resolution via the
    # actual driver, cc1 and assembler above; unrelated PATH edits do not invalidate
    # otherwise identical objects.
    compilation_env=(
        'CPATH', 'C_INCLUDE_PATH', 'COMPILER_PATH', 'GCC_EXEC_PREFIX',
        'LIBRARY_PATH', 'LD_LIBRARY_PATH', 'LD_PRELOAD', 'LD_AUDIT',
        'SOURCE_DATE_EPOCH', 'GCC_COMPARE_DEBUG', 'DEPENDENCIES_OUTPUT',
        'SUNPRO_DEPENDENCIES', 'SDKROOT', 'MACOSX_DEPLOYMENT_TARGET',
        'CLANG_CONFIG_FILE_SYSTEM_DIR', 'CLANG_CONFIG_FILE_USER_DIR',
    )
    settings={name:os.environ[name] for name in compilation_env if name in os.environ}
    return json.dumps([metadata,headers,settings],sort_keys=True)

def dependency_paths(dep_text):
    """Decode GCC makefile dependency output with escaped spaces and dollars."""
    text=dep_text.replace('\\\n',' ')
    target,sep,rest=text.partition(':')
    if target.strip()!='lt_dependency_graph' or not sep:
        raise ValueError("unrecognized compiler dependency graph")
    paths=[];token=[];i=0
    while i<len(rest):
        ch=rest[i];i+=1
        if ch=='\\':
            if i>=len(rest):raise ValueError("incomplete dependency escape")
            token.append(rest[i]);i+=1
        elif ch=='$' and i<len(rest) and rest[i]=='$':
            token.append('$');i+=1
        elif ch.isspace():
            if token:paths.append(''.join(token));token=[]
        else:token.append(ch)
    if token:paths.append(''.join(token))
    return paths

def header_dependency_identity(cc, opts, d, observe=None, *, bridge=False):
    """Ask the actual compiler which headers resolve now, then hash their bytes.

    All generated B5 module units include this same program header; the emitter
    does not admit arbitrary C directives in function bodies. One dependency-only
    scan per build catches new shadowing headers, removed headers, changed bytes,
    symlinks, and relative CPATH changes without preprocessing every module.
    """
    source=d/'module.c'
    source.write_text('#include "program.h"\n'+('#include "lt_local_binding.h"\n' if bridge else ''))
    deps=d/'headers.d'
    command=[cc,*opts,'-M','-MF',str(deps),'-MT','lt_dependency_graph',str(source)]
    if observe is None:subprocess.run(command,check=True)
    else:
        trace=subprocess.run([*command,'-v'],stderr=subprocess.PIPE,check=False)
        if trace.returncode:
            os.write(2,trace.stderr);trace.check_returncode()
        observe.includes(trace.stderr.decode('utf8','replace'))
    generated={(d/f).resolve() for f in ('module.c','program.h','runtime.h','http_runtime.h','runtime_i64.h')}
    if bridge:generated.add((d/'lt_local_binding.h').resolve())
    identity=[]
    for lexical in dependency_paths(deps.read_text(encoding='utf8')):
        p=pathlib.Path(lexical).resolve(strict=True)
        if p in generated:continue # existing key hashes both generated headers
        if observe is not None:observe.watch(lexical)
        identity.append((str(p),hashlib.sha256(p.read_bytes()).hexdigest()))
    return json.dumps(identity,sort_keys=True),len(identity)

# Explicit, conservative opt-in. The common header and dependency scan are
# still the complete original program. Each emitted object actually sees its
# own reduced header, and only those exact bytes enter its distinct object key.
_IDENTIFIER=re.compile(r'[A-Za-z_][A-Za-z_0-9]*')
_PROTOTYPE_NAME=re.compile(r'f_[A-Za-z_0-9]+')
_DIRECTIVE=re.compile(r'(?m)^\s*(?:#|%:)')
_UNKNOWN_C=('##','%:%:','??/','\\\n','\\\r\n','\\u','\\U')
_OVERRIDE=('CPATH','C_INCLUDE_PATH','COMPILER_PATH','GCC_EXEC_PREFIX','SDKROOT',
           'CLANG_CONFIG_FILE_SYSTEM_DIR','CLANG_CONFIG_FILE_USER_DIR')

_CONTEXT_TOKENS={'__LINE__','__COUNTER__','__FILE__','__BASE_FILE__',
                 '__INCLUDE_LEVEL__','__DATE__','__TIME__','__TIMESTAMP__'}

def expanded_unit_tokens(cc,opts,d,before,block,after,units,names,raw_tokens):
    # The real driver resolves actual active macro definitions and expanded
    # identifiers. One bounded preprocessing pass, not one extra C compile per
    # module. Unit bodies have no state-changing directives (validated above).
    total=len(before)+len(block)+len(after)+sum(len(b) for _,b in units)
    if total>8*1024*1024:return None
    cookie='portal_reachable_'+sha_bytes(before,block,after,*(b for _,b in units))[:24]
    if any(cookie in q for q in (before,block,after,*(b for _,b in units))):return None
    marker=lambda k:'#pragma '+cookie+' '+k+'\n'
    probe=d/'prototype-probe.c';output=d/'prototype-probe.i';program=d/'program.h'
    full=before+block+after
    try:
        program.write_text(before+marker('inventory_begin')+block+marker('inventory_end')+after)
        probe.write_text('#include "program.h"\n'+''.join(marker('unit_'+str(i))+body+'\n' for i,(_,body) in enumerate(units)))
        with output.open('wb') as out:
            status=subprocess.run([cc,*opts,'-E','-P','-dD',str(probe)],stdout=out,stderr=subprocess.DEVNULL)
        if status.returncode or output.stat().st_size>32*1024*1024:return None
        text=output.read_text(encoding='latin1')
    finally:
        program.write_text(full)
    pattern=re.compile(r'(?m)^#pragma\s+'+re.escape(cookie)+r'\s+(inventory_begin|inventory_end|unit_\d+)\s*$')
    parts=pattern.split(text)
    expected=['inventory_begin','inventory_end',*('unit_'+str(i) for i in range(len(units)))]
    if parts[1::2]!=expected:return None
    decls=[line for line in parts[2].splitlines() if line.strip()]
    if len(decls)!=len(names) or any(_IDENTIFIER.findall(line).count(name)!=1 or not re.search(r'\b'+re.escape(name)+r'\s*\(',line) for name,line in zip(names,decls)):
        return None # macro-rewritten/unknown prototype declaration
    common=parts[0]+parts[4]
    # Context-sensitive macros can expand differently in a concatenated
    # preprocessing probe than in isolated native units. Fail closed when
    # any generated code uses one (including transitive active macro aliases).
    definitions={}
    for name,body in re.findall(r'(?m)^#define\s+([A-Za-z_][A-Za-z_0-9]*)([^\n]*)',common):
        definitions.setdefault(name,set()).update(_IDENTIFIER.findall(body))
    sensitive=set(_CONTEXT_TOKENS)
    while True:
        more={n for n,tokens in definitions.items() if tokens&sensitive}-sensitive
        if not more:break
        sensitive.update(more)
    if sensitive&raw_tokens or set(names)&set(definitions):return None
    shared=set(_IDENTIFIER.findall(common))
    return shared,[set(_IDENTIFIER.findall(part)) for part in parts[6::2]]

def prototype_plan(header, prototypes, units, shared, dependencies, *, native=False, bootstrap='', cc=None, opts=(), workspace=None):
    """Return reduced headers in unit order, or fail closed to the full header.

    Tokenization deliberately overcounts comments/string literals. Only the
    exact contiguous inventory authored by the compiler can be removed; line
    breaks and every non-inventory byte stay put. Nothing is inferred from
    external/native declarations.
    """
    if native:return None,'native'
    if any(os.environ.get(k) for k in _OVERRIDE):return None,'toolchain-override'
    if not prototypes:return None,'missing-inventory'
    names=[];declarations=[]
    for name,decl in prototypes:
        if (not isinstance(name,str) or not isinstance(decl,str) or
            not _PROTOTYPE_NAME.fullmatch(name) or '\n' in decl or
            not decl.endswith(');') or _IDENTIFIER.findall(decl).count(name)!=1 or
            not re.search(r'\b'+re.escape(name)+r'\(',decl)):
            return None,'unknown-inventory'
        names.append(name);declarations.append(decl)
    if len(set(names))!=len(names):return None,'duplicate-inventory'
    block='\n'.join(declarations)+'\n'
    if header.count(block)!=1:return None,'missing-inventory-block'
    before,after=header.split(block)
    # If any individual declaration also appears elsewhere, retaining all is
    # safer than guessing which occurrence is the compiler's own prototype.
    if any((before+after).find(d)>=0 for d in declarations):return None,'ambiguous-inventory'
    common=before+after
    generated=(common,*shared,*(body for _,body in units))
    if any(not s.isascii() or any(t in s for t in _UNKNOWN_C) for s in generated):
        return None,'unknown-generated-c'
    if any(_DIRECTIVE.search(body[len(bootstrap):] if bootstrap and body.startswith(bootstrap) else body) for _,body in units):return None,'body-directive'
    # Only ordinary staged includes are understood by this profile. A new
    # generated quoted include must be explicitly reviewed or use full headers.
    quoted=re.findall(r'(?m)^\s*#\s*include\s*"([^"]+)"','\n'.join(generated))
    if set(quoted)-{'runtime.h','http_runtime.h','runtime_i64.h'}:
        return None,'unknown-include'
    # The dependency-only pass has already resolved and hashed all compiler
    # headers. Also retain identifiers mentioned in their exact bytes. User
    # include/driver overrides and suspect token-pasting native names fall back.
    global_tokens=set(_IDENTIFIER.findall(common))
    for s in shared:global_tokens.update(_IDENTIFIER.findall(s))
    try:
        for name,digest in json.loads(dependencies):
            raw=pathlib.Path(name).read_bytes()
            if hashlib.sha256(raw).hexdigest()!=digest:return None,'changed-dependency'
            if b'f_' not in raw:continue
            text=raw.decode('latin1')
            global_tokens.update(_IDENTIFIER.findall(text))
    except (OSError,ValueError,TypeError):return None,'unknown-dependency'
    # A prototype's C type may itself mention another compiler-owned name.
    # Over-retain that name globally rather than introducing declaration order.
    for name,decl in prototypes:global_tokens.update(k for k in _IDENTIFIER.findall(decl) if k!=name)
    if cc is None or workspace is None:return None,'missing-preprocessor'
    raw_tokens=set().union(*(_IDENTIFIER.findall(t) for t in generated))
    expanded=expanded_unit_tokens(cc,opts,workspace,before,block,after,units,names,raw_tokens)
    if expanded is None:return None,'unknown-macro-expansion'
    global_tokens.update(expanded[0])
    results=[]
    for i,(_,body) in enumerate(units):
        visible=global_tokens|set(_IDENTIFIER.findall(body))|expanded[1][i]
        retained=[d if n in visible else '' for n,d in prototypes]
        reduced=before+'\n'.join(retained)+'\n'+after
        results.append((reduced,sum(bool(d) for d in retained)))
    return results,None

# Exact reviewed emitter/runtime closure (all compiler lib files except this
# scheduler and bytecode caches). Updating runtime/codegen must re-audit
# translation-unit-owned state before enabling this experimental partition.
_SHARD_AUDITED_CLOSURE='47c7115ad28d85e7dfdbd58854710af57b7a03e41c0597723f039c92457566ed'
_SHARD_TU_STATE=re.compile(r'\b(?:lt_http_pool_(?:next|done)|lt_http_request_drop|lt_pool_(?:active|poison|ready_sent))\b')
_SHARD_TOOL_OVERRIDES=('CPATH','C_INCLUDE_PATH','COMPILER_PATH','GCC_EXEC_PREFIX','SDKROOT',
                       'CLANG_CONFIG_FILE_SYSTEM_DIR','CLANG_CONFIG_FILE_USER_DIR','LD_PRELOAD','LD_AUDIT')

def function_shard_policy(compiler_root,bodies):
    """Preserve original TU topology when state locality cannot be proven.

    HTTP pool requests include a TU-owned active request and destructor
    handshake. Do not repartition ANY module in a graph using this protocol:
    the original module boundary can itself be significant. Other graph
    incremental state is already externalized, or unavailable in graph
    partitions (stdin). Measurement-only DAG counters are not language state.
    """
    if any(os.environ.get(x) for x in _SHARD_TOOL_OVERRIDES):
        return 'unreviewed native include/tool overrides'
    try:
        files={}
        for path in sorted(compiler_root.rglob('*')):
            rel=path.relative_to(compiler_root)
            if '__pycache__' in rel.parts:continue
            if path.is_symlink():return 'unreviewed compiler library symlink'
            if path.is_file() and rel.as_posix()!='incremental.py':
                files[rel.as_posix()]=hashlib.sha256(path.read_bytes()).hexdigest()
        identity=hashlib.sha256(json.dumps(files,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    except OSError:
        return 'unreviewed compiler library identity'
    if identity!=_SHARD_AUDITED_CLOSURE:
        return 'unreviewed compiler library identity'
    if any(_SHARD_TU_STATE.search(body) for body in bodies.values()):
        return 'translation-unit-owned runtime state'
    return None

def function_shards(modules,bodies,entry_module):
    """Stable, bounded native units. Every body was already checked by Emit.

    Modules with fewer than 12 materialized definitions retain their existing
    object. Larger ones use four SHA-256 name buckets, preserving original
    definition order inside each bucket. No source text or application matching.
    """
    units=[];entry_target=entry_module;groups={}
    for name,names in modules:
        if not names:continue
        if len(names)<12:
            units.append((name,'\n'.join(bodies[n] for n in names)))
            continue
        buckets=[[] for _ in range(4)]
        for n in names:
            slot=hashlib.sha256(n.encode()).digest()[0]&3
            buckets[slot].append(n)
        for i,bucket in enumerate(buckets):
            if not bucket:continue
            label=name+'#shard'+str(i)
            units.append((label,'\n'.join(bodies[n] for n in bucket)))
            groups[label]=bucket
            if name==entry_module and 'main' in bucket:entry_target=label
    return units,entry_target,groups

def build(args, emitted, modules, compiler_root, *, native_bundle=None, native_unit=None, jobs=1, entry_module=None, prototypes=None, source_guard=None):
    start=time.perf_counter()
    shard_requested=os.environ.get('PORTAL_INCREMENTAL_FUNCTION_SHARDS')=='1'
    if shard_requested:
        if (source_guard is None or native_bundle is not None or session is not None
                or root_locks is not None or os.environ.get('PORTAL_INCREMENTAL_HEADER')=='pch'
                or os.environ.get('PORTAL_INCREMENTAL_PROTOTYPES')=='reachable'):
            raise ValueError('function shards require direct graph incremental build without native, retained, PCH or prototype options')
        source_guard()
    if native_bundle is not None:
        if not native_unit:
            raise ValueError('prepared graph native requires a binding unit')
        if session is not None:
            from portal_native_session import observe
            observe(session,native_bundle)
    header,bodies,entry=emitted
    # Exactly one definition of each mutable runtime slot, shared across
    # every module in one thread. A worker never borrows its parent's TLS.
    # Only incremental compilation rewrites storage declarations.
    def replace_once(text,old,new):
        if text.count(old)!=1:raise ValueError('unexpected runtime declaration: '+old)
        return text.replace(old,new)
    lines=header.splitlines()
    parallel='#define LT_PARALLEL 1' in lines
    tasks='#include "runtime_task.h"' in lines
    if tasks and not parallel:raise ValueError('task scope requires parallel runtime')
    runtime=(compiler_root/'runtime.h').read_text()
    runtime=replace_once(runtime,'#include "runtime_base.h"',(compiler_root/'runtime_base.h').read_text())
    runtime=replace_once(runtime,'static Region lt_root={0}; static Region *lt_region=&lt_root;',
                         'extern Region lt_root; extern Region *lt_region;')
    for slot in ('_Thread_local Region lt_root;', '_Thread_local Region *lt_region;',
                 'int lt_argc_;', 'char **lt_argv_;',
                 'LT_TLS size_t lt_blocks,lt_peak_blocks,lt_alloc_calls,lt_readers;',
                 'LT_TLS size_t lt_inputs_live;', 'LT_TLS size_t lt_regular_open;'):
        runtime=replace_once(runtime,'static '+slot,'extern '+slot)
    # Embed the exact task header so changes participate in ABI invalidation.
    if tasks:
        slot='_Thread_local LTTaskScope *lt_task_scope;'
        task=replace_once((compiler_root/'runtime_task.h').read_text(),'static '+slot,'extern '+slot)
        header=replace_once(header,'#include "runtime_task.h"',task)
    # Fixed-width helpers are stateless static-inline routines. Snapshot
    # their exact source in the shared program header, just as for runtime_task.
    # This stages one deterministic copy in every unit and binds its bytes to
    # both session input and module-object fingerprints without tmp-path keys.
    if '#include "fixed_widths.h"' in lines:
        header=replace_once(header,'#include "fixed_widths.h"',(compiler_root/'fixed_widths.h').read_text())
    if '#include "float32_runtime.h"' in lines:
        header=replace_once(header,'#include "float32_runtime.h"',(compiler_root/'float32_runtime.h').read_text())
    globals_c='''int lt_argc_; char **lt_argv_;
#ifdef LT_PARALLEL
_Thread_local Region lt_root;
_Thread_local Region *lt_region;
#else
Region lt_root={0}; Region *lt_region=&lt_root;
#endif
#ifdef LT_TRACK
LT_TLS size_t lt_blocks,lt_peak_blocks,lt_alloc_calls,lt_readers;
#endif
#ifdef LT_INPUTS
LT_TLS size_t lt_inputs_live;
#endif
#ifdef LT_REGULAR_READ
LT_TLS size_t lt_regular_open;
#endif
'''
    if tasks:globals_c+=slot+'\n'
    extra=(compiler_root/'http_runtime.h').read_text()
    scalar=(compiler_root/'runtime_i64.h').read_text()
    store=getattr(session,'store',None)
    if store is None:
        cache=args.incremental_dir.resolve();cache.mkdir(parents=True,exist_ok=True)
    opts=['-std=c11','-Werror=return-type','-Werror=implicit-function-declaration','-'+args.opt,'-fno-ident','-ffunction-sections','-fdata-sections','-fvisibility=hidden']
    # The global header includes all record layouts, generic instantiations, user
    # function signatures and runtime implementation. Any ABI change invalidates all
    # module objects; body-only edits invalidate only the affected module.
    thread_flags=['-pthread'] if parallel else []
    opts+=thread_flags
    compiler=compiler_identity(args.cc) if session is None else session.compiler(compiler_identity)
    receipt={'compiled':[], 'reused':[]}
    with tempfile.TemporaryDirectory(prefix='ltcache-') as tmp:
        d=pathlib.Path(tmp)
        (d/'runtime.h').write_text(runtime)
        (d/'program.h').write_text(header)
        (d/'http_runtime.h').write_text(extra)
        (d/'runtime_i64.h').write_text(scalar)
        dep_start=time.perf_counter()
        inputs=sha_bytes(runtime,extra,scalar,header,compiler,json.dumps(opts))
        if session is not None and session.accepts(inputs):
            dependencies,receipt['header_count']=session.previous['dependencies']
            receipt['headers_reused']=True
        else:
            dependencies,receipt['header_count']=header_dependency_identity(args.cc,opts,d,session)
            if session is not None:
                session.save(inputs,dependencies,receipt['header_count'])
                receipt['headers_reused']=False
        staged=[]
        if native_bundle is not None:
            # Always relink the exact validated snapshot. Only the bridge sees
            # native C includes. Hash its staged header by content, not tmp path.
            staged=native_bundle.stage(d)
            deps,receipt['native_header_count']=header_dependency_identity(args.cc,opts,d,session,bridge=True)
            binding_key=sha_bytes('prepared-native-v1',(d/'lt_local_binding.h').read_bytes(),deps)
            receipt['native_lock_sha256']=native_bundle.original[1]
        receipt['dependency_ms']=(time.perf_counter()-dep_start)*1000
        prefix=sha_bytes('portal-incremental-v3-b6',runtime,extra,scalar,header,compiler,json.dumps(opts),dependencies)
        pch_requested=os.environ.get('PORTAL_INCREMENTAL_HEADER')=='pch'
        pch_profile=False
        if pch_requested:
            from portal_pch import eligible as pch_eligible
            pch_profile=(session is None and store is None and root_locks is None and native_bundle is None
                         and jobs==1 and os.environ.get('PORTAL_INCREMENTAL_PROTOTYPES')!='reachable'
                         and pch_eligible(args.cc))
            receipt['pch_profile']='fresh' if pch_profile else 'ordinary-fallback'
            if pch_profile:prefix=sha_bytes('portal-incremental-v5-pch-fresh-header',prefix)

        objs=[]
        shard_fallback=function_shard_policy(compiler_root,bodies) if shard_requested else None
        if shard_requested and shard_fallback is None:
            units,entry_target,groups=function_shards(modules,bodies,entry_module)
            receipt['function_shards']={name:len(names) for name,names in groups.items()}
        else:
            units=[(name,'\n'.join(bodies[n] for n in names)) for name,names in modules if names]
            entry_target=entry_module
            if shard_requested:
                receipt['function_shards']={}
                receipt['function_shard_fallback']=shard_fallback
        # The process bootstrap belongs to the root source module. Include
        # its bytes in the same object key, retaining independent imports.
        # Keep the older layout for legacy, native and shared-store builds.
        combined = False
        if entry_module is not None and native_bundle is None and store is None:
            for index, (name, body) in enumerate(units):
                if name == entry_target:
                    units[index] = (name, globals_c + body + '\n' + entry)
                    receipt['entry_unit'] = name
                    combined = True
                    break
        if not combined:
            units.append(('<entry>',globals_c+entry))
        if native_bundle is not None:units.append(('<native>',native_unit))
        pruned=os.environ.get('PORTAL_INCREMENTAL_PROTOTYPES')=='reachable'
        plan=None
        if pruned:
            plan,reason=prototype_plan(header,prototypes,units,(runtime,extra,scalar),dependencies,native=native_bundle is not None,bootstrap=globals_c,cc=args.cc,opts=opts,workspace=d)
            receipt['prototype_mode']='reachable' if plan is not None else 'full-fallback'
            if reason:receipt['prototype_fallback']=reason
            receipt['prototype_total']=len(prototypes or ())
            receipt['prototype_headers']={}
        pending=[]
        unit_headers={}
        for i,(name,body) in enumerate(units):
            source='#include "program.h"\n'+body+'\n'
            if pruned:
                unit_header,count=plan[i] if plan is not None else (header,len(prototypes or ()))
                narrowed=sha_bytes('portal-incremental-v4-reachable-prototypes',runtime,extra,scalar,unit_header,compiler,json.dumps(opts),dependencies)
                key=sha_bytes(narrowed,source,binding_key) if native_bundle is not None and name=='<native>' else sha_bytes(narrowed,source)
                unit_headers[key]=unit_header
                receipt['prototype_headers'][name]={'count':count,'bytes':len(unit_header.encode()),'sha256':hashlib.sha256(unit_header.encode()).hexdigest()}
            else:key=sha_bytes(prefix,source,binding_key) if native_bundle is not None and name=='<native>' else sha_bytes(prefix,source)
            pending.append((name,source,key))
        if store is not None:
            cache=d/'private-objects'
            cache.mkdir()
            paths=dict.fromkeys(cache/(key+'.o') for _,_,key in pending)
            missing=store.fetch(paths)
        if not 1 <= jobs <= 8:
            raise ValueError('expected 1..8 jobs')
        pch=None
        if pch_profile:
            from portal_pch import prepare as prepare_pch
            missing={key for _,_,key in pending if not (cache/(key+'.o')).is_file()}
            pch_start=time.perf_counter()
            pch,reason=prepare_pch(args.cc,opts,d,(header,runtime,extra,scalar,*(source for _,source,key in pending if key in missing)),dependencies,missing)
            receipt['pch_prepare_ms']=(time.perf_counter()-pch_start)*1000
            if pch is None:receipt['pch_fallback']=reason
            else:
                receipt['pch_kind']=pch.kind
                receipt['pch_bytes']=pch.path.stat().st_size
                receipt['pch_used']=[]
                receipt['pch_retry']=[]

        tasks={}
        for name,source,key in pending:
            obj=cache/(key+'.o')
            locks=root_locks
            if locks is not None:
                import fcntl
                lock=open(locks/key,'ab')
            try:
                if locks is not None:
                    fcntl.flock(lock,fcntl.LOCK_EX)
                if obj.is_file() or obj in tasks:
                    receipt['reused'].append(name)
                elif jobs>1:
                    tasks[obj]=source
                    receipt['compiled'].append(name)
                else:
                    c=d/'module.c'; c.write_text(source)
                    if pruned:(d/'program.h').write_text(unit_headers[key])
                    fd,stage=tempfile.mkstemp(suffix='.o',dir=cache);os.close(fd)
                    try:
                        if pch is None:subprocess.run([args.cc,*opts,'-c',str(c),'-o',stage],check=True)
                        else:
                            used=pch.compile(args.cc,opts,c,source,stage)
                            receipt['pch_used' if used else 'pch_retry'].append(name)
                            if not used:pch=None
                        os.replace(stage,obj)
                    finally:
                        if os.path.exists(stage):os.unlink(stage)
                    receipt['compiled'].append(name)
            finally:
                if locks is not None:lock.close()
            objs.append(str(obj))
        if jobs>1:
            from portal_jobs import parallel as compile_units
            receipt['jobs']=jobs
            receipt['peak_jobs']=compile_units(args.cc,opts,d,cache,tasks,jobs,unit_headers={obj:unit_headers[obj.stem] for obj in tasks} if pruned else None) if tasks else 0
        if shard_requested:source_guard()
        ready=time.perf_counter()
        output=args.o.resolve()
        fd,stage=tempfile.mkstemp(prefix='.'+output.name+'.',dir=output.parent);os.close(fd)
        try:
            command=[args.cc,*thread_flags,*objs,*staged,'-s','-Wl,--gc-sections','-o',stage]
            if '#define LT_FINITE_MATH 1' in lines:command.append('-lm')
            if '#define LT_GZIP_READER 1' in lines or '#define LT_GZIP_ENCODER 1' in lines:command.append('-lz')
            if session is None:subprocess.run(command,check=True)
            else:
                trace=subprocess.run([*command,'-Wl,-t'],stdout=subprocess.PIPE,check=True)
                session.linked(trace.stdout.decode('utf8','replace'),objs+staged)
            if store is not None:
                receipt['store']=store.publish(missing)
            # GCC preserves existing target permissions on some platforms.
            if native_bundle is not None:native_bundle.recheck()
            if shard_requested:source_guard()
            os.chmod(stage,0o755);os.replace(stage,output)
        finally:
            if os.path.exists(stage):os.unlink(stage)
    receipt['compile_cache_ms']=(ready-start)*1000
    receipt['link_ms']=(time.perf_counter()-ready)*1000
    print(json.dumps(receipt,sort_keys=True))
