"""Retain a tested graph entry in a trusted local single-writer workspace."""
import portal_layout as layout_names
import hashlib
import os
from pathlib import Path
import stat

import portal_workspace
from portal_warm import tree, stamp


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def artifact(path, *, optional=False):
    try:
        s = path.lstat()
    except FileNotFoundError:
        if optional:
            return None
        raise
    if not stat.S_ISREG(s.st_mode) or (not optional and not os.access(path, os.X_OK)):
        raise ValueError('expected regular build artifact: '+str(path))
    return stamp(s), sha(path)


class Candidate:
    def __init__(self, root, args):
        if args.cases is None:
            raise ValueError('--keep-build requires --cases')
        if args.native_manifest is not None:
            raise ValueError('--keep-build supports prepared --native-receipt only')
        if args.incremental and args.opt == 'O1':
            raise ValueError('O1 profile requires ordinary monolithic build')
        self.root = root
        self.receipt = args.native_receipt
        self.cases = portal_workspace.contained(root, args.cases, 'case manifest', '.json', True)
        args.cc = portal_workspace.select_cc(args.cc or 'gcc')
        self.driver = Path(args.cc)
        self.fixture_names = tuple(getattr(args,'fixture',()))
        self.fixture_expected = self.fixture_hashes(getattr(args,'fixture_data',None))
        self.inputs = self.snapshot()
        data = portal_workspace.manifest_data(root)
        if not isinstance(data, dict) or data.get('edition') != 'graph-v1':
            raise ValueError('--keep-build requires graph-v1')

    @staticmethod
    def fixture_hashes(data):
        return None if data is None else {key: hashlib.sha256(body).hexdigest() for key,body in sorted(data.items())}

    def snapshot(self):
        files = tree(self.root)
        native = None
        if self.receipt is not None:
            from portal_native_prepare import root_path
            from portal_native_session import receipt_id
            from portal_prepared import inspect
            try:
                native = (receipt_id(self.root, self.receipt),
                          inspect(root_path(self.root), self.receipt, allow_shared=False))
            except (TypeError, KeyError, IndexError, AttributeError, RecursionError) as exc:
                raise ValueError('malformed native preparation receipt') from exc
        fixtures = None
        if self.fixture_names:
            from portal_project import capture_fixtures
            fixtures = self.fixture_hashes(capture_fixtures(self.root,self.fixture_names))
            if fixtures != self.fixture_expected:
                raise ValueError('fixture inputs changed during tests')
        return files, sha(self.cases), native, artifact(self.driver.resolve(strict=True)), fixtures

    def target(self, name):
        self.out = self.root/layout_names.cache(self.root)/'bin'/name
        self.out.parent.mkdir(parents=True, exist_ok=True)
        self.previous = artifact(self.out, optional=True)

    def seal(self, exe):
        self.exe = exe
        self.tested = artifact(exe)

    def commit(self):
        if self.snapshot() != self.inputs:
            raise ValueError('build or case inputs changed during tests')
        if artifact(self.out, optional=True) != self.previous:
            raise ValueError('output changed during tests')
        if artifact(self.exe) != self.tested:
            raise ValueError('tested executable changed during cases')
        os.replace(self.exe, self.out)
        print('Kept '+str(self.out.relative_to(self.root))+' sha256='+self.tested[1])
