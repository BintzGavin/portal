"""Single-invocation compiler front end for trusted Linux projects."""
import os
from contextlib import nullcontext as _null
from pathlib import Path
import subprocess
import sys
import tempfile
import threading

def once(root, args, capture):
    """The launcher owns exactly one build and exits immediately afterward."""
    if capture:
        raise ValueError('single build cannot capture compiler output')
    import portal
    caller = Path.cwd()
    command = sys.argv
    try:
        os.chdir(root)
        sys.argv = args[2:]
        try:
            status = portal.cli() or 0
        except SystemExit as exc:
            status = exc.code or 0
            if not isinstance(status, int):
                print(status, file=sys.stderr)
                status = 1
    finally:
        sys.argv = command
        os.chdir(caller)
    return subprocess.CompletedProcess(args, status)


def preload(graph=False):
    # Parse no user input here. A new child owns all project compiler state.
    import portal, portal_core, portal_frontend, portal_local_closure
    if not graph:import portal_compiler
    if threading.active_count()!=1 or not hasattr(os,'fork') or not sys.platform.startswith('linux'):
        raise ValueError('fast project workflows require single-threaded Linux')
    return portal

def spawn(compiler, root, args, out, err, on_failure, full_driver, redirect=False):
    sys.stdout.flush()
    sys.stderr.flush()
    pid=os.fork()
    if not pid:
        rc=1
        try:
            if redirect:os.dup2(2,1)
            if out is not None:
                os.dup2(out.fileno(),1)
                os.dup2(err.fileno(),2)
            os.chdir(root)
            sys.argv=args[2:]
            try:
                rc=compiler.cli(full_driver=full_driver) or 0
            except SystemExit as exc:
                rc=exc.code or 0
                if rc and on_failure is not None:on_failure(exc)
                if not isinstance(rc,int):
                    print(rc,file=sys.stderr)
                    rc=1
            sys.stdout.flush()
            sys.stderr.flush()
        except BaseException:
            import traceback
            traceback.print_exc()
            rc=1
        finally:
            os._exit(rc)
    return pid

def isolated(root,args,capture,*,on_failure=None,full_driver=None,redirect=False):
    compiler = preload(args[3:5]==['--edition','graph-v1'])
    # No request or compiler state survives the containing CLI invocation.
    # Use files for captured streams so a large effects report cannot fill a pipe.
    with tempfile.TemporaryFile() if capture else _null() as out, \
         tempfile.TemporaryFile() if capture else _null() as err:
        pid=spawn(compiler,root,args,out,err,on_failure,full_driver,redirect)
        _,status=os.waitpid(pid,0)
        rc=os.waitstatus_to_exitcode(status)
        if not capture:
            return subprocess.CompletedProcess(args,rc)
        out.seek(0)
        err.seek(0)
        errors='replace' if on_failure is not None else 'strict'
        return subprocess.CompletedProcess(args,rc,out.read().decode(errors=errors),err.read().decode(errors=errors))

def run(args):
    from portal_image import activate
    activate()
    pipeline=None
    if args[:1] in (['--compact'], ['--static-pie'], ['--roots']):
        from portal_pipeline import parse
        pipeline,args=parse(args)
    if args[:1]==['compiler']:
        import portal
        sys.argv=[portal.__file__,*args[1:]]
        return portal.cli()
    import portal_workspace,portal_project
    typed=args[:1]==['--callables']
    explicit=args[:2]==['--edition','graph-v1']
    args=args[1:] if typed else args[2:] if explicit else args
    i=2 if args[:1]==['--project'] else 0
    if len(args)<=i or args[i] not in ('check','test','effects','build'):
        raise ValueError('fast supports compiler or graph-v1 and --callables check, test, effects, build')
    if not typed and not explicit:
        root=portal_workspace.locate(Path(args[1]) if i else Path.cwd())
        data=portal_workspace.manifest_data(root)
        if not isinstance(data,dict) or data.get('edition')!='graph-v1':
            raise ValueError('fast requires graph-v1 or explicit --callables')
    sys.argv=[portal_project.__file__,*args]
    return portal_project.cli(args if typed else ['--graph',*args],isolated=isolated,pipeline=pipeline)
