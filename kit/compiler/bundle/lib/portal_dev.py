"""Supervised local project rebuild/restart. Not live memory replacement."""
import portal_layout as layout_names
import hashlib,os,pathlib,signal,subprocess,time

def snapshot(root):
    digest=hashlib.sha256()
    for base,dirs,files in os.walk(root,followlinks=False):
        dirs[:]=sorted(d for d in dirs if d not in ('.git',*layout_names.CACHES,'__pycache__','node_modules') and not (pathlib.Path(base)/d).is_symlink())
        for name in sorted(files):
            p=pathlib.Path(base)/name
            if p.is_symlink() or not (p.suffix in (*layout_names.SOURCES,'.c','.h') or name in layout_names.DESCRIPTORS+layout_names.PACKAGES):continue
            try:
                content=p.read_bytes()
            except FileNotFoundError:continue
            rel=p.relative_to(root).as_posix().encode()
            digest.update(len(rel).to_bytes(8,'little'));digest.update(rel);digest.update(len(content).to_bytes(8,'little'));digest.update(content)
    return digest.hexdigest()

def stop(child):
    if child is None:return
    if child.poll() is None:
        child.terminate()
        try:child.wait(timeout=3)
        except subprocess.TimeoutExpired:child.kill();child.wait()
    else:child.wait()

def run(root,name,args,build):
    """Successful build publishes atomically; failing build leaves old child and ELF."""
    child=None;previous=signal.getsignal(signal.SIGTERM)
    def interrupted(*_):raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,interrupted)
    try:
        known=snapshot(root)
        if build():return 1
        executable=root/layout_names.cache(root)/'bin'/name
        child=subprocess.Popen([str(executable),*args],cwd=root,start_new_session=True)
        print('DEV START',child.pid,flush=True)
        while True:
            time.sleep(.125)
            changed=snapshot(root)
            if changed==known:
                if child.poll() is not None:
                    print('DEV CHILD EXIT',child.returncode,'waiting for source change',flush=True)
                    # Avoid repeatedly printing while waiting for the next edit.
                    while snapshot(root)==known:time.sleep(.125)
                continue
            time.sleep(.125)
            if snapshot(root)!=changed:continue
            known=changed
            if build():
                print('DEV BUILD FAILED keeping',child.pid if child.poll() is None else 'no-running-child',flush=True)
                continue
            stop(child)
            child=subprocess.Popen([str(executable),*args],cwd=root,start_new_session=True)
            print('DEV RESTART',child.pid,flush=True)
    except KeyboardInterrupt:
        return 0
    finally:
        stop(child)
        signal.signal(signal.SIGTERM,previous)
