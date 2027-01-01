"""ABI-wide invalidation, module-local objects, unconditional native relink.

The B5 front end still validates the entire transitive source graph on every build.
One process owns arena and argument globals across all translation units.
"""
import hashlib, json, os, pathlib, shutil, subprocess, tempfile, time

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

def build(args, emitted, modules, compiler_root, *, native_bundle=None, native_unit=None, jobs=1, entry_module=None):
    start=time.perf_counter()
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
        objs=[]
        units=[(name,'\n'.join(bodies[n] for n in names)) for name,names in modules if names]
        # The process bootstrap belongs to the root source module. Include
        # its bytes in the same object key, retaining independent imports.
        # Keep the older layout for legacy, native and shared-store builds.
        combined = False
        if entry_module is not None and native_bundle is None and store is None:
            for index, (name, body) in enumerate(units):
                if name == entry_module:
                    units[index] = (name, globals_c + body + '\n' + entry)
                    receipt['entry_unit'] = name
                    combined = True
                    break
        if not combined:
            units.append(('<entry>',globals_c+entry))
        if native_bundle is not None:units.append(('<native>',native_unit))
        pending=[]
        for name,body in units:
            source='#include "program.h"\n'+body+'\n'
            key=sha_bytes(prefix,source,binding_key) if native_bundle is not None and name=='<native>' else sha_bytes(prefix,source)
            pending.append((name,source,key))
        if store is not None:
            cache=d/'private-objects'
            cache.mkdir()
            paths=dict.fromkeys(cache/(key+'.o') for _,_,key in pending)
            missing=store.fetch(paths)
        if not 1 <= jobs <= 8:
            raise ValueError('expected 1..8 jobs')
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
                    fd,stage=tempfile.mkstemp(suffix='.o',dir=cache);os.close(fd)
                    try:
                        subprocess.run([args.cc,*opts,'-c',str(c),'-o',stage],check=True)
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
            receipt['peak_jobs']=compile_units(args.cc,opts,d,cache,tasks,jobs) if tasks else 0
        ready=time.perf_counter()
        output=args.o.resolve()
        fd,stage=tempfile.mkstemp(prefix='.'+output.name+'.',dir=output.parent);os.close(fd)
        try:
            command=[args.cc,*thread_flags,*objs,*staged,'-s','-Wl,--gc-sections','-o',stage]
            if '#define LT_FINITE_MATH 1' in lines:command.append('-lm')
            if '#define LT_GZIP_READER 1' in lines:command.append('-lz')
            if session is None:subprocess.run(command,check=True)
            else:
                trace=subprocess.run([*command,'-Wl,-t'],stdout=subprocess.PIPE,check=True)
                session.linked(trace.stdout.decode('utf8','replace'),objs+staged)
            if store is not None:
                receipt['store']=store.publish(missing)
            # GCC preserves existing target permissions on some platforms.
            if native_bundle is not None:native_bundle.recheck()
            os.chmod(stage,0o755);os.replace(stage,output)
        finally:
            if os.path.exists(stage):os.unlink(stage)
    receipt['compile_cache_ms']=(ready-start)*1000
    receipt['link_ms']=(time.perf_counter()-ready)*1000
    print(json.dumps(receipt,sort_keys=True))
