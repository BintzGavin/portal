"""Private RAM-only graph results. No source text, AST or Python objects from disk."""
import hashlib
import json
import os
from collections import OrderedDict
from dataclasses import dataclass


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':')).encode()


def source_id(tree):
    return hashlib.sha256(encode(tree)).digest()


@dataclass(frozen=True)
class Result:
    source: bytes
    inputs: str
    output: str
    native: bytes
    image: bytes
    charge: int

    def unpack(self):
        return dict(json.loads(self.native), inputs=self.inputs, output=self.output)


class Results:
    """Bound logical payload plus a fixed per-entry allowance and count cap.

    Canonicalize exact byte-equal observations only. Every key is populated by
    its own successful build and must independently validate on lookup.
    """
    def __init__(self, entries, kib):
        if not 1 <= entries <= 128 or not 1 <= kib <= 262144:
            raise ValueError('cache-entries must be 1..128 and cache-kib 1..262144')
        self.entries = entries
        self.limit = kib * 1024
        self.items = OrderedDict()
        self.shared = {}
        self.used = self.evictions = 0

    def info(self):
        return dict(entries=len(self.items), payload_bytes=self.used,
                    dependency_sets=len(self.shared), evictions=self.evictions,
                    images=sum(bool(e.image) for e in self.items.values()))

    def remove(self, key):
        entry = self.items.pop(key, None)
        if entry is None:
            return
        self.used -= entry.charge
        native = self.shared[entry.native]
        native[1] -= 1
        if not native[1]:
            del self.shared[entry.native]
            self.used -= len(entry.native)

    def commit(self, key, source, observed, out, *, keep_image=True, staged=None):
        self.remove(key)
        if not observed['cacheable']:
            return
        fields = ['compiler', 'dependencies', 'paths']
        if 'prepared' in observed:
            fields.append('prepared')
        native = encode({k: observed[k] for k in fields})
        charge = (512 + len(os.fsencode(key[0])) + len(key[1]) + len(source)
                  + len(observed['inputs']) + len(observed['output']))
        spare = self.limit - charge - len(native)
        if spare < 0:
            return
        image = b''
        # A large binary still benefits from identity hits without retaining
        # its contents. Images are only needed when switching profiles.
        cap = min(spare, self.limit // 4, 1024 * 1024)
        if staged is not None:
            if len(staged) > cap or hashlib.sha256(staged).hexdigest() != observed['output']:
                return
            image = staged
        elif keep_image and self.entries > 1 and out.stat().st_size <= cap:
            with open(out, 'rb') as f:
                data = f.read(cap + 1)
            if len(data) > cap or hashlib.sha256(data).hexdigest() != observed['output']:
                return
            image = data
        if native not in self.shared:
            self.shared[native] = [native, 0]
            self.used += len(native)
        share = self.shared[native]
        share[1] += 1
        self.items[key] = Result(source, observed['inputs'], observed['output'],
                                 share[0], image, charge + len(image))
        self.used += charge + len(image)
        while len(self.items) > self.entries or self.used > self.limit:
            self.remove(next(iter(self.items)))
            self.evictions += 1

    def prior_profile(self, key, source, current):
        return any(other[0] == key[0] and other != key and
                   value.source == source and value.output == current
                   for other, value in self.items.items())
