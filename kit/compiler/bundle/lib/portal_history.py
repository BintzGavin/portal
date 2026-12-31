"""Successful retained-test history. Only one project request lives in each child."""
import portal_layout as layout_names
import json

from portal_resident import source_id


class Imports:
    """Observe reads through the existing resolver without parsing imports twice."""
    def __init__(self, compiler, inventory):
        self.compiler = compiler
        self.inventory = inventory
        self.paths = set()
        self.complete = True

    def cli(self, args, **kwargs):
        read = kwargs.get('read_source') or (lambda p: p.read_text(encoding='utf8'))
        def observe(path):
            name = str(path.resolve())
            if name not in self.inventory:
                self.complete = False
            self.paths.add(name)
            return read(path)
        kwargs['read_source'] = observe
        return self.compiler.cli(args, **kwargs)


class History:
    def __init__(self, root, inventory):
        self.inventory = inventory
        # Keep all names, lock, project descriptor and the complete vendor
        # tree. Only unrelated existing local source contents can vary.
        vendor = str(root/layout_names.vendor(root)) + '/'
        self.shape = source_id([str(root), {p: None if p.endswith(layout_names.SOURCES) and
            not p.startswith(vendor) else h for p,h in inventory.items()}]).hex()
        self.neighbor = None

    def signature(self, opt, paths):
        content = source_id([(p, self.inventory.get(p)) for p in paths]).hex()
        # ASCII serialization also charges every dependency name to the LRU.
        return json.dumps([opt, paths, self.shape, content], separators=(',',':'))

    def choose(self, items, source, opt):
        prior = None
        for (path, key), value in reversed(items.items()):
            if path != source:
                continue
            profile, paths, shape, _ = json.loads(key)
            if opt != profile:
                continue
            if prior is None:
                prior = value
            if shape == self.shape and self.signature(opt, paths) == key:
                return value, key
        # The usual native validation may still reuse compiler observations
        # on an edit. Never accept a different revision's executable here.
        return prior, None
