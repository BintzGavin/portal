"""Optional local CPython image of compiler implementation modules, never project data."""
import _imp
import hashlib
from importlib import machinery, util
import marshal
from pathlib import Path
import sys

NAME = 'FRONTEND.bin'
LIMIT = 16 << 20

def tag():
    # Measure the interpreter's effective setting. PYTHONNODEBUGRANGES can
    # be ignored (-E) or changed after startup, and need not appear in -X.
    probe = compile('a + b', '<portal-positions>', 'eval', dont_inherit=True)
    columns = any(start is not None and end is not None and start < end
                  for _, _, start, end in probe.co_positions())
    return b'Portal2\0' + util.MAGIC_NUMBER + bytes([sys.flags.optimize, marshal.version, columns])

def compatible():
    return (sys.implementation.name == 'cpython' and hasattr(_imp, '_fix_co_filename')
            and hasattr(type(tag.__code__), 'co_positions')
            and not sys.flags.optimize and not sys.flags.dev_mode)

def prepare(root):
    if not compatible():
        raise ValueError('precompile requires CPython 3.11+ without optimization or dev mode')
    records = {}
    for path in sorted((root/'lib').glob('*.py')):
        if not path.stem.isidentifier() or path.stem == 'portal_image':
            continue
        source = path.read_bytes()
        # Never bake the install prefix into a relocatable SDK.
        code = compile(source, path.name, 'exec', dont_inherit=True)
        records[path.stem] = (hashlib.sha256(source).digest(), marshal.dumps(code))
    image = tag() + marshal.dumps(records)
    if len(image) > LIMIT:
        raise ValueError('compiler image exceeds size limit')
    with (root/NAME).open('xb') as f:
        f.write(image)
    with (root/'SHA256SUMS').open('a',encoding='ascii') as f:
        f.write(hashlib.sha256(image).hexdigest()+'  '+NAME+'\n')

class ImageSource(machinery.SourceFileLoader):
    def __init__(self, name, path, record):
        super().__init__(name, str(path))
        self.record = record

    def get_code(self, name):
        expected, body = self.record
        source = Path(self.path).read_bytes()
        if hashlib.sha256(source).digest() != expected:
            # A changed implementation takes the same source compiler path,
            # even for a same-length edit with the old timestamp.
            return self.source_to_code(source, self.path)
        code = marshal.loads(body)
        _imp._fix_co_filename(code, self.path)
        return code

class ImageFinder:
    def __init__(self, lib, records):
        self.lib, self.records = lib, records

    def find_spec(self, fullname, path=None, target=None):
        if path is not None or fullname not in self.records:
            return None
        src = self.lib/(fullname+'.py')
        loader = ImageSource(fullname,src,self.records[fullname])
        return util.spec_from_file_location(fullname,src,loader=loader)

def activate():
    if not compatible():
        return False
    root = Path(__file__).resolve().parents[1]
    image = root/NAME
    if not image.exists():
        return False
    # Trust the local installed SDK just as for the launcher. Refuse accidental
    # image damage before decoding any compiler bytecode. Not authentication.
    if image.is_symlink() or not image.is_file():
        raise ValueError('invalid frontend image')
    with image.open('rb') as f:
        data = f.read(LIMIT+1)
    entries = [line.split('  ',1)[0] for line in (root/'SHA256SUMS').read_text().splitlines()
               if line.endswith('  '+NAME)]
    if len(data)>LIMIT or entries != [hashlib.sha256(data).hexdigest()]:
        raise ValueError('frontend image checksum mismatch')
    header = tag()
    if not data.startswith(header):
        return False
    sys.meta_path.insert(0,ImageFinder(root/'lib',marshal.loads(data[len(header):])))
    return True
