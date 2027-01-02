"""One ordinary compiler implementation per CLI; each input gets fresh state."""
import os, sys, subprocess, threading, signal

def isolated(root, args, *, stdout=None):
    if not sys.platform.startswith('linux') or not hasattr(os,'fork') or threading.active_count()!=1:
        return subprocess.run(args,cwd=root,stdout=stdout).returncode
    # The parent loads implementation code only. No compiler instance, parsed
    # project, generated C or native artifact is shared across entry/test roots.
    # Project package validation already ran under the existing workspace path.
    import portal_compiler
    sys.stdout.flush()
    sys.stderr.flush()
    pid=os.fork()
    if pid==0:
        rc=1
        try:
            if stdout is not None: os.dup2(stdout.fileno(),1)
            os.chdir(root)
            sys.argv=args[1:]
            try: rc=portal_compiler.main() or 0
            except SystemExit as exc:
                rc=exc.code or 0
                if not isinstance(rc,int):
                    print(rc,file=sys.stderr);rc=1
            sys.stdout.flush();sys.stderr.flush()
        except BaseException:
            import traceback
            traceback.print_exc()
            sys.stderr.flush()
            rc=1
        finally: os._exit(rc)
    try:
        _,status=os.waitpid(pid,0)
    except KeyboardInterrupt:
        # Interactive SIGINT normally reaches both processes. A signal sent
        # directly to the launcher must still interrupt its compiler child.
        try: os.kill(pid,signal.SIGINT)
        except ProcessLookupError: pass
        try: os.waitpid(pid,0)
        except (KeyboardInterrupt,ChildProcessError): pass
        raise
    return os.waitstatus_to_exitcode(status)
