import portal_layout as layout_names
import argparse,json,os,pathlib,selectors,shutil,subprocess,sys,time,traceback
def cli(argv=None):
    p=argparse.ArgumentParser()
    p.add_argument('--core',type=pathlib.Path,required=True)
    p.add_argument('--frontend',type=pathlib.Path,required=True)
    p.add_argument('--workspace',type=pathlib.Path,required=True)
    p.add_argument('--cc',help='explicit trusted C driver; fresh native checks, no GCC receipt/PCH reuse')
    p.add_argument('--precompile-runtime',action='store_true',help='prepare a private GCC runtime header for compact assist')
    p.add_argument('--native-runtime-check',action='store_true',help='verified retained native runtime headers for local changed checks; supports graph-v1 requests')
    a=p.parse_args(argv);core=a.core.resolve();frontend=a.frontend.resolve();workspace=a.workspace.resolve()
    explicit=a.cc is not None
    if explicit and (a.precompile_runtime or a.native_runtime_check):p.error('explicit --cc uses fresh checks; omit --cc for the GCC-only runtime header options')
    if explicit:
        cc=shutil.which(a.cc)
        if not cc:p.error('C driver not found or not executable: '+a.cc)
        cc=os.path.abspath(cc)
    else:cc='gcc'
    if not hasattr(os,'fork'):raise SystemExit('fork session requires POSIX')
    sys.path[:0]=[str(frontend),str(core)]
    import portal_compiler,portal,portal_callable
    from portal_check_cache import Graphs,Epoch,FreshEpoch,Cache,canonical,digest,dependencies
    graphs=None if explicit else Graphs(portal_compiler.scan);cache=None if explicit else Cache()
    if explicit:
        try:epoch=FreshEpoch(core,frontend,cc)
        except (OSError,ValueError,subprocess.SubprocessError) as exc:p.error(str(exc))
    else:epoch=Epoch(core,frontend)
    if pathlib.Path(portal_compiler.__file__).parent.resolve()!=core or pathlib.Path(portal.__file__).parent.resolve()!=frontend:raise SystemExit('compiler mismatch')
    header=None;native_headers={}
    if a.precompile_runtime or a.native_runtime_check:
        from portal_runtime_header import RuntimeHeader
        if a.precompile_runtime:header=RuntimeHeader(core,epoch)
        if a.native_runtime_check:
            native_headers={name:RuntimeHeader(core,epoch,name,verify_usage=True) for name in ('runtime.h','runtime_base.h')}
    def send(o):print(json.dumps(o,separators=(',',':')),flush=True)
    def request(q):
        if not isinstance(q,dict):raise ValueError('expected request object')
        mode=q.get('mode','check')
        fields={'id','source','root','callables','mode'}
        if mode=='assist':fields.update(('limit','edition','compact'))
        if (explicit or a.native_runtime_check) and mode=='check':fields.add('edition')
        if set(q)-fields:raise ValueError('unexpected request fields')
        if mode not in ('check','emit-c','assist'):raise ValueError('only check, emit-c or assist allowed')
        if not isinstance(q.get('callables',False),bool):raise ValueError('callables is boolean')
        graph_mode=mode=='check' and q.get('edition')=='graph-v1'
        if mode=='check' and 'edition' in q and (not graph_mode or q.get('callables')):raise ValueError('invalid edition')
        src=pathlib.Path(q['source']).resolve()
        root=pathlib.Path(q.get('root',str(src.parent))).resolve()
        if not root.is_relative_to(workspace) or not src.is_relative_to(root) or not root.is_dir() or src.suffix not in layout_names.SOURCES or not src.is_file():
            raise ValueError('expected existing .portal source under workspace/source root')
        turn_start=time.perf_counter_ns()
        if not epoch.stable():raise RuntimeError('compiler/toolchain changed; restart check session')
        if mode=='assist':
            from portal_assist import run
            limit=q.get('limit',4)
            if type(limit) is not int or not 0<=limit<=8:raise ValueError('invalid assist limit')
            if 'edition' in q and (q['edition']!='graph-v1' or q.get('callables')):
                raise ValueError('invalid or conflicting edition')
            options=['--edition','graph-v1'] if 'edition' in q else ['--callables'] if q.get('callables') else []
            compact=q.get('compact',False)
            if type(compact) is not bool:raise ValueError('compact is boolean')
            result=run(src,root,options,limit,cc=cc,compact=compact,header=header if compact else None)
            if not epoch.stable():raise RuntimeError('compiler/toolchain changed; restart check session')
            if compact:return dict(exit=int(not result['ok']),id=q.get('id'),assist=result)
            return dict(exit=int(not result['ok']),id=q.get('id'),cache='bypass',assist=result,
                        elapsed_ms=(time.perf_counter_ns()-turn_start)/1e6)
        key=None;reader=None
        if mode=='check' and not explicit:
            try:
                graph,reader=graphs.snapshot(src,root)
                fields=[epoch.key,str(src),str(root),q.get('callables',False),mode,graph]
                if a.native_runtime_check:fields.extend(('retained-native-runtime-check',graph_mode))
                key=digest(canonical(fields))
            except (portal_compiler.Error,OSError,ValueError,TypeError,RecursionError):reader=None
        if key is not None and cache.hit(key):
            return {'exit':0,'stdout':'','stderr':'','id':q.get('id'),'cache':'hit','key':key,'elapsed_ms':(time.perf_counter_ns()-turn_start)/1e6}
        out_r,out_w=os.pipe();err_r,err_w=os.pipe();dep_r,dep_w=os.pipe()
        sys.stdout.flush();sys.stderr.flush();start=time.perf_counter_ns()
        pid=os.fork()
        if pid==0:
            status=0
            try:
                os.close(out_r);os.close(err_r);os.close(dep_r)
                os.dup2(out_w,1);os.dup2(err_w,2);os.close(out_w);os.close(err_w)
                captured={'paths':None}
                def receipt(depfile, generated):
                    try:captured['paths']=dependencies(depfile,generated)
                    except (OSError,ValueError):captured['paths']=None
                options=['--edition','graph-v1'] if graph_mode else ['--callables'] if q.get('callables',False) else []
                class RuntimeObserver:
                    def check_syntax(self,command,generated):
                        from native_check import run_check
                        data=generated.read_bytes();captured['generated_sha256']=digest(data)
                        selected=native_headers.get('runtime_base.h' if data.startswith(b'#include "runtime_base.h"\n') else 'runtime.h')
                        result=selected.check_syntax(command,generated,fallback=lambda c,g:run_check(c,g,receipt))
                        # Never cache a PCH-checked result without a complete
                        # ordinary native dependency receipt. A fallback can
                        # still use the existing exact-hit cache.
                        captured['native_runtime_header']=selected.header_name if selected.last_used else None
                        return result
                observer=RuntimeObserver() if native_headers and key is not None else receipt if key is not None else None
                args=options+[mode,str(src),'--source-root',str(root)]+(['--cc',cc] if explicit else [])
                try:portal.cli(args,read_source=reader,check_dependencies=observer)
                except SystemExit as exc:status=int(exc.code or 0)
                except Exception:traceback.print_exc();status=1
                sys.stdout.flush();sys.stderr.flush()
                data=json.dumps(captured).encode();view=memoryview(data)
                while view:view=view[os.write(dep_w,view):]
            finally:os.close(dep_w);os._exit(status)
        os.close(out_w);os.close(err_w);os.close(dep_w)
        data={'stdout':[],'stderr':[],'deps':[]}
        with selectors.DefaultSelector() as selector:
            selector.register(out_r,selectors.EVENT_READ,'stdout')
            selector.register(err_r,selectors.EVENT_READ,'stderr');selector.register(dep_r,selectors.EVENT_READ,'deps')
            while selector.get_map():
                for key_fd,_ in selector.select():
                    buf=os.read(key_fd.fd,65536)
                    if buf:data[key_fd.data].append(buf)
                    else:selector.unregister(key_fd.fd);os.close(key_fd.fd)
        _,status=os.waitpid(pid,0)
        if explicit and not epoch.stable():raise RuntimeError('compiler/toolchain changed; restart check session')
        dep_bytes=b''.join(data.pop('deps'))
        response={k:b''.join(v).decode('utf8','replace') for k,v in data.items()}
        response.update(exit=os.waitstatus_to_exitcode(status),id=q.get('id'),child=pid,elapsed_ms=(time.perf_counter_ns()-start)/1e6,cache='bypass' if key is None else 'miss')
        if a.native_runtime_check and dep_bytes:
            observation=json.loads(dep_bytes)
            for field in ('generated_sha256','native_runtime_header'):
                if field in observation:response[field]=observation[field]
        if key is not None and response['exit']==0 and not response['stdout'] and not response['stderr'] and dep_bytes:
            try:
                now,_=graphs.snapshot(src,root)
                if now==graph and epoch.stable():
                    response['cached']=cache.save(key,json.loads(dep_bytes)['paths'])
                else:response['snapshot_changed']=True
            except (portal_compiler.Error,OSError,ValueError,TypeError,KeyError,RecursionError):response['cached']=False
        return response
    ready={'ready':True,'pid':os.getpid()}
    if explicit:ready.update(driver=cc,target=epoch.target,check_policy='fresh-native')
    if header is not None:ready['runtime_header_bytes']=header.artifact.stat().st_size if header.enabled else 0
    if native_headers:ready['native_runtime_headers']={name:h.artifact.stat().st_size if h.enabled else 0 for name,h in native_headers.items()}
    send(ready)
    for line in sys.stdin:
        try:
            q=json.loads(line)
            if q=={'quit':True}:send({'bye':True});break
            send(request(q))
        except (KeyError,ValueError,TypeError,OSError,RuntimeError) as exc:
            send({'exit':1,'protocol_error':str(exc)})
    if header is not None:header.tmp.cleanup()
    for h in native_headers.values():h.tmp.cleanup()
if __name__=='__main__':cli()
