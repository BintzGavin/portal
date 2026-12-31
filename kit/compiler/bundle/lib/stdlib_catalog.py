"""Read-only installed local catalog resolution; project pinning remains in add."""
import argparse
import hashlib
import os
from pathlib import Path, PurePosixPath
import sys

ROOTS = ("stdlib", "stdlib-versions")
MANIFEST = "portal-package.json"


class CatalogError(ValueError):
    pass


def _pins(root):
    path = root / "SHA256SUMS"
    if path.is_symlink() or not path.is_file():
        raise CatalogError("installed SDK manifest missing or not regular")
    pins = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        digest, rel = line.split("  ", 1)
        p = PurePosixPath(rel)
        if (len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest)
                or p.is_absolute() or ".." in p.parts or p.as_posix() != rel
                or rel in pins or rel == "SHA256SUMS"):
            raise CatalogError("invalid SDK manifest")
        pins[rel] = digest
    return pins


def read_catalog(root):
    """Validate exact catalog file coverage and pins, with no registry or path lookup."""
    from packages import shape, read_json
    root = Path(root)
    pins = _pins(root)
    defaults = {}
    versions = {}
    for dirname in ROOTS:
        base = root / dirname
        if base.is_symlink() or not base.is_dir():
            raise CatalogError("catalog directory missing or invalid: " + dirname)
        expected = {rel for rel in pins if rel.startswith(dirname + "/")}
        actual = set()
        for folder, dirs, files in os.walk(base, followlinks=False):
            for name in dirs + files:
                p = Path(folder) / name
                if p.is_symlink():
                    raise CatalogError("symlink in catalog: " + p.relative_to(root).as_posix())
                if name in dirs:
                    if not p.is_dir():
                        raise CatalogError("non-directory catalog entry")
                else:
                    if not p.is_file():
                        raise CatalogError("non-regular catalog file")
                    actual.add(p.relative_to(root).as_posix())
        if actual != expected:
            raise CatalogError("catalog file coverage differs from installed SDK manifest: " + dirname)
        for rel in sorted(actual):
            if hashlib.sha256((root / rel).read_bytes()).hexdigest() != pins[rel]:
                raise CatalogError("catalog content drift: " + rel)
        for package in sorted(base.iterdir()):
            if not package.is_dir():
                raise CatalogError("unexpected catalog entry: " + package.name)
            meta = shape(read_json(package / MANIFEST))
            n, v = meta["name"], meta["version"]
            canonical = n if dirname == "stdlib" else n + "-" + v
            if package.name != canonical:
                raise CatalogError("catalog directory identity mismatch: " + package.name)
            for rel in meta["files"]:
                if (package / rel).relative_to(root).as_posix() not in actual:
                    raise CatalogError("catalog manifest references undeclared file: " + rel)
            key = n + "@" + v
            if key in versions:
                raise CatalogError("ambiguous catalog version: " + key)
            entry = (meta, package)
            versions[key] = entry
            if dirname == "stdlib":
                if n in defaults:
                    raise CatalogError("ambiguous catalog default: " + n)
                defaults[n] = entry
    return defaults, versions


def route(root, argv, add, typed=False):
    """Return None for non-catalog commands. Delegate installation to caller's engine."""
    split = 2 if len(argv) >= 2 and argv[0] == "--project" else 0
    is_add = len(argv) > split and argv[split] == "add-stdlib"
    is_list = argv in (["stdlib"], ["stdlib-versions"])
    if not (is_add or is_list):
        return None
    from packages import PackageError
    try:
        defaults, versions = read_catalog(root)
        if is_list:
            for meta, _ in (defaults if argv == ["stdlib"] else versions).values():
                name, version, entry = meta["name"], meta["version"], meta["entry"]
                dest = f".portal-vendor/{name}/{entry}"
                if argv == ["stdlib"]:
                    print(name, version, dest)
                else:
                    print(name + "@" + version, dest)
            return 0
        parser = argparse.ArgumentParser(prog="add-stdlib")
        parser.add_argument("name", choices=[*defaults, *versions])
        parser.add_argument("--alias")
        args = parser.parse_args(argv[split + 1:])
        meta, package = defaults.get(args.name) or versions[args.name]
        if not typed:
            # Preserve ordinary engine choice. If its package parser rejects an
            # otherwise valid typed package, explain the explicit opt-in rather
            # than silently switching modes or exposing a confusing grammar error.
            from packages import load_package
            try:
                load_package(package)
            except PackageError as ordinary_error:
                from portal_frontend import PackageContext
                from portal_packages import load_package as typed_load, PackageError as TypedError
                try:
                    typed_load(package, PackageContext().parse)
                except (TypedError, ValueError):
                    raise ordinary_error
                raise CatalogError("package uses typed source; use portal --callables add-stdlib "
                                   + args.name + " (preserve any --project and --alias options)")
        return add(argv[:split] + ["add", str(package), "--alias", args.alias or meta["name"]])
    except (CatalogError, PackageError, OSError, ValueError) as exc:
        print("stdlib catalog: " + str(exc), file=sys.stderr)
        return 1
