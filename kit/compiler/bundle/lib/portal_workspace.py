#!/usr/bin/env python3
"""Small local project workflow for the existing native Portal compiler."""
import portal_layout as layout_names
import argparse, contextlib, json, pathlib, re, subprocess, sys, tempfile, os, shutil
import packages
import native_project
import portal_dev

MANIFEST="portal.json"
COMPILER=pathlib.Path(__file__).resolve().with_name("portal_compiler.py")
NAME=re.compile(r"[a-z][a-z0-9_-]{0,63}\Z")

class ProjectError(Exception): pass

def name_ok(name):
    if not isinstance(name,str) or not NAME.fullmatch(name):
        raise ProjectError("project name must start with a lowercase letter and use lowercase letters, digits, '_' or '-' (max 64 characters)")
    return name

def locate(start):
    p=start.resolve()
    if not p.is_dir(): raise ProjectError(f"project directory does not exist: {p}")
    for root in [p,*p.parents]:
        if (root/layout_names.project(root)).is_file(): return root
    raise ProjectError(f"no {MANIFEST} found from {p}; use 'new PATH' to create a project")

def contained(root, value, label, suffix=None, exists=False):
    if not isinstance(value,str) or not value or pathlib.Path(value).is_absolute():
        raise ProjectError(f"{label}: expected a relative project path")
    path=(root/value).resolve()
    if path==root or not path.is_relative_to(root):
        raise ProjectError(f"{label}: path escapes project root: {value}")
    if suffix and path.suffix!=suffix and not (suffix=='.portal' and path.suffix in layout_names.SOURCES):
        raise ProjectError(f"{label}: expected a {suffix} file: {value}")
    if exists and not path.is_file(): raise ProjectError(f"{label}: file not found: {value}")
    return path

def manifest_data(root):
    try:
        manifest=root/layout_names.project(root)
        if manifest.is_symlink():raise ProjectError("manifest must not be a symlink")
        raw=manifest.read_text(encoding="utf-8")
        def unique(pairs):
            out={}
            for key,value in pairs:
                if key in out:raise ProjectError(f"duplicate manifest key: {key}")
                out[key]=value
            return out
        data=json.loads(raw,object_pairs_hook=unique)
    except (OSError,UnicodeError,ValueError) as e:raise ProjectError(f"invalid {MANIFEST}: {e}") from e
    return data

def read_manifest(root,with_native=False,graph=False,*,allow_missing=False):
    data=manifest_data(root)
    if graph and isinstance(data,dict) and "edition" in data:
        if data["edition"]!="graph-v1":raise ProjectError("unsupported project edition")
        data={k:v for k,v in data.items() if k!="edition"}
    if not isinstance(data,dict) or set(data) not in ({"name","entry","tests"},{"name","entry","tests","native"}):
        raise ProjectError(f"{MANIFEST}: expected exactly name, entry, tests")
    name=name_ok(data["name"])
    entry=contained(root,data["entry"],"entry",".portal",not allow_missing)
    if not isinstance(data["tests"],list): raise ProjectError("tests must be a list of relative .portal file paths")
    tests=[contained(root,t,f"tests[{n}]",".portal",not allow_missing) for n,t in enumerate(data["tests"])]
    if entry in tests or len(set(tests))!=len(tests):raise ProjectError("tests must be distinct and must not repeat the entry")
    native=native_project.shape(root,data.get("native"))
    return (name,entry,tests,native) if with_native else (name,entry,tests)

def new(path, scaffold_output=None, graph=False):
    root=path.absolute()
    name=name_ok(root.name)
    if root.exists() or root.is_symlink():raise ProjectError(f"refusing to overwrite existing path: {root}")
    if not root.parent.is_dir():raise ProjectError(f"parent directory does not exist: {root.parent}")
    # Use mkdir as an exclusive reservation; never overwrite an existing
    # directory, even if empty.
    root.mkdir()
    try:
        (root/"src").mkdir();(root/"tests").mkdir()
        files={
          MANIFEST:json.dumps({"name":name,"entry":"src/main.portal","tests":["tests/calc.portal"],**({"edition":"graph-v1"} if graph else {})},indent=2)+"\n",
          "src/calc.portal":"pub fn twice(x:i64)->i64 {return x+x;}\n",
          "src/main.portal":'use "calc.portal" as calc;\nfn main()->i64 {print_i64(calc::twice(21));print("\\n");return 0;}\n',
          "tests/calc.portal":'use "../src/calc.portal" as calc;\nfn main()->i64 {if calc::twice(21)!=42 {return 1;} if calc::twice(-2)!=-4 {return 1;}return 0;}\n',
          ".gitignore":".portal/\n",
        }
        for rel,body in files.items():(root/rel).write_text(body,encoding="utf-8")
    except OSError as e:
        # No removal of a potentially concurrent user's files; retain the
        # partial directory and report what went wrong.
        raise ProjectError(f"starter creation incomplete in {root}: {e}") from e
    if scaffold_output is not None:
        scaffold_output(root)
    else:
        print(f"Created {root}\nNext: cd {root}\n  python3 {pathlib.Path(__file__).resolve()} check\n  python3 {pathlib.Path(__file__).resolve()} test\n  python3 {pathlib.Path(__file__).resolve()} build")

def select_cc(cc):
    """Resolve an explicitly selected executable against the caller's working directory."""
    if cc is None:return None
    path=shutil.which(cc)
    if not path:raise ProjectError(f"C driver not found or not executable: {cc}")
    return os.path.abspath(path)

def compile_source(root,source,command,out=None,native=None,allow_effects=None,opt=None,cc=None,incremental_dir=None,stdout=None,isolated=None):
    args=[sys.executable,str(COMPILER),command,str(source),"--source-root",str(root)]
    if out is not None:args+=["-o",str(out)]
    if opt is not None:args+=["--opt",opt]
    if cc is not None:args+=["--cc",cc]
    if incremental_dir is not None:args+=["--incremental-dir",str(incremental_dir)]
    if allow_effects is not None:args+=["--allow-effects",allow_effects]
    if native is not None:
        import portal_compiler
        foreign={}
        try:portal_compiler.load_project(source,root,foreign)
        except portal_compiler.Error as exc:print("portal: "+str(exc),file=sys.stderr);return 1
        if any(k[0]=="local" for k in foreign.values()):args+=["--local-header",str(native[0]),"--local-object",str(native[1])] 
    if isolated is not None and native is None:
        return isolated(root,args,stdout=stdout)
    return subprocess.run(args,cwd=root,stdout=stdout).returncode

def workflow(root,command,allow_effects=None,opt=None,cc=None,incremental=False,run_args=None,isolated=None):
    name,entry,tests,native_cfg=read_manifest(root,with_native=True)
    lock=packages.verify(root)
    if command=="package-check":
        print("package lock verified");return 0
    packages.verify_imports(root,lock,[entry,*tests])
    if command=="effects":
        reports={}
        for source in [entry,*tests]:
            args=[sys.executable,str(COMPILER),"effects",str(source),"--source-root",str(root)]
            if allow_effects is not None:args+=["--allow-effects",allow_effects]
            p=subprocess.run(args,cwd=root,capture_output=True,text=True)
            if p.returncode:
                print(p.stderr,end="",file=sys.stderr);return 1
            reports[source.relative_to(root).as_posix()]=json.loads(p.stdout)
        print(json.dumps({"version":1,"project":name,"entries":reports},sort_keys=True));return 0
    if incremental and native_cfg:raise ProjectError("project native configuration requires ordinary monolithic build; omit --incremental")
    # Run reserves stdout for the application: preparation/build receipts go to stderr.
    with contextlib.redirect_stdout(sys.stderr) if command=="run" else contextlib.nullcontext():
        native=native_project.prepare(root,native_cfg,cc=cc or "gcc") if native_cfg else None
    if command=="check":
        fail=0
        for source in [entry,*tests]:
            code=compile_source(root,source,"check",native=native,allow_effects=allow_effects,cc=cc,isolated=isolated)
            print(f'{"FAIL" if code else "OK"} check {source.relative_to(root)}',flush=True)
            fail+=bool(code)
        return 1 if fail else 0
    if command in ("build","run"):
        # Never follow output symlinks even when the target is inside the
        # project: a build must replace its own artifact only.
        for p in (root/layout_names.cache(root),root/layout_names.cache(root)/'bin',root/layout_names.cache(root)/'bin'/name):
            if p.is_symlink():raise ProjectError(f"output path must not be a symlink: {p.relative_to(root)}")
        out=contained(root,f"{layout_names.cache(root)}/bin/{name}","output")
        cache=None
        if incremental:
            if (root/layout_names.cache(root)/'incremental').is_symlink():raise ProjectError("incremental cache path must not be a symlink: .portal/incremental")
            cache=contained(root,layout_names.cache(root)+"/incremental","incremental cache")
        out.parent.mkdir(parents=True,exist_ok=True)
        # Compile to a fresh temporary path, then atomically replace a prior
        # executable only after successful compiler/linker exit.
        with tempfile.TemporaryDirectory(prefix="link-",dir=out.parent) as tmp:
            target=pathlib.Path(tmp)/name
            if compile_source(root,entry,"build",target,native=native,allow_effects=allow_effects,opt=opt,cc=cc,incremental_dir=cache,stdout=sys.stderr if command=="run" else None,isolated=isolated):
                print("Build failed; previous executable (if any) left unchanged.",file=sys.stderr)
                return 1
            os.replace(target,out)
        if command=="run":
            return subprocess.run([str(out),*(run_args or [])],cwd=root).returncode
        print(f"Built {out.relative_to(root)}")
        return 0
    if command=="test":
        if not tests: raise ProjectError("manifest has no tests")
        passed=0
        # Each test is an ordinary Portal native executable; status zero
        # passes, nonzero or timeout fails. Test artifacts are not published.
        with tempfile.TemporaryDirectory(prefix="portal-test-") as tmp:
            for n,source in enumerate(tests):
                out=pathlib.Path(tmp)/f"test-{n}"
                rel=source.relative_to(root)
                code=compile_source(root,source,"build",out,native=native,allow_effects=allow_effects,opt=opt,cc=cc,isolated=isolated)
                if code:
                    print(f"FAIL {rel} (compile)",flush=True);continue
                try:code=subprocess.run([str(out)],cwd=root,timeout=10).returncode
                except subprocess.TimeoutExpired:
                    print(f"FAIL {rel} (10 s timeout)",flush=True);continue
                if code==0:passed+=1
                print(f'{"PASS" if code==0 else "FAIL"} {rel} (exit {code})',flush=True)
        print(f"{passed}/{len(tests)} native tests passed")
        return 0 if passed==len(tests) else 1
    raise ProjectError(f"unknown workflow: {command}")

def main(argv=None, scaffold_output=None, *, isolated=None):
    p=argparse.ArgumentParser(prog='portal',description=__doc__)
    p.add_argument("--project",type=pathlib.Path,default=pathlib.Path.cwd(),help="directory from which to discover portal.json")
    sub=p.add_subparsers(dest="command",required=True)
    q=sub.add_parser("new",help="scaffold a local namespaced project");q.add_argument("path",type=pathlib.Path)
    for c in ("check","build","test","run","effects"):
        q=sub.add_parser(c);q.add_argument("--allow-effects")
        if c in ("check","build","test","run"):q.add_argument("--cc",help="explicit trusted C driver executable (default gcc)")
        if c in ("build","test","run"):q.add_argument("--opt",choices=("O0","O1","O2","O3","Os"),help="explicit native optimization profile (default O2)")
        if c in ("build","run"):q.add_argument("--incremental",action="store_true",help="reuse compatible module objects in .portal/incremental; ordinary native incremental subset only")
        if c=="run":q.add_argument("args",nargs=argparse.REMAINDER,help="application arguments after --")
    sub.add_parser("package-check",help="verify pinned local package lock and vendor")
    sub.add_parser("lsp",help="run the project language server over stdio")
    q=sub.add_parser("dev",help="supervise local source rebuild and restart");q.add_argument("--allow-effects");q.add_argument("--cc",help="explicit trusted C driver executable (default gcc)");q.add_argument("args",nargs=argparse.REMAINDER)
    q=sub.add_parser("add",help="pin an explicitly local package");q.add_argument("path",type=pathlib.Path);q.add_argument("--alias")
    q=sub.add_parser("update",help="replace a pinned package explicitly");q.add_argument("alias");q.add_argument("path",type=pathlib.Path)
    a=p.parse_args(argv)
    try:
        if a.command=="new":new(a.path,scaffold_output);return 0
        cc=select_cc(getattr(a,"cc",None))
        root=locate(a.project)
        if a.command in ("add","update"):
            read_manifest(root)
            packages.change(root,a.path,a.alias,update=a.command=="update");return 0
        if a.command=="lsp":
            import portal_lsp
            _,entry,tests=read_manifest(root)
            portal_lsp.Server(root,[entry,*tests]).run();return 0
        if a.command=="dev":
            name,_,_=read_manifest(root)
            args=a.args[1:] if a.args and a.args[0]=="--" else a.args
            def rebuild():
                try:
                    current,_,_=read_manifest(root)
                    if current!=name:raise ProjectError("project name changed; restart dev to use new name")
                    return workflow(root,"build",a.allow_effects,cc=cc)
                except (ProjectError,packages.PackageError,native_project.NativeError,OSError,ValueError,RecursionError) as e:
                    print(f"portal: {e}",file=sys.stderr);return 1
            return portal_dev.run(root,name,args,rebuild)
        args=getattr(a,"args",[])
        run_args=args[1:] if args and args[0]=="--" else args
        return workflow(root,a.command,getattr(a,"allow_effects",None),getattr(a,"opt",None),cc=cc,incremental=getattr(a,"incremental",False),run_args=run_args,isolated=isolated)
    except (ProjectError,packages.PackageError,native_project.NativeError,OSError,ValueError,RecursionError) as e:
        print(f"portal: {e}",file=sys.stderr)
        return 1
if __name__=="__main__":sys.exit(main())
