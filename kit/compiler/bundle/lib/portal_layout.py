"""Per-root Portal paths. Old spellings are accepted only for existing inputs."""
import os
from pathlib import Path

PROJECTS = ('portal.json', 'livetick.json')
PACKAGES = ('portal-package.json', 'livetick-package.json')
LOCKS = ('portal.lock.json', 'livetick.lock.json')
VENDORS = ('.portal-vendor', '.livetick-vendor')
CACHES = ('.portal', '.live')
SOURCES = ('.portal', '.live')
MARKERS = LOCKS + VENDORS + PACKAGES
DESCRIPTORS = PROJECTS + LOCKS

def _choice(root, names):
    hits = [i for i,name in enumerate(names) if os.path.lexists(Path(root)/name)]
    if len(hits) > 1:
        raise ValueError(f'ambiguous layout in {root}: both {names[0]} and {names[1]} exist')
    return hits[0] if hits else None

def project(root):
    return PROJECTS[_choice(root, PROJECTS) or 0]

def package(root):
    return PACKAGES[_choice(root, PACKAGES) or 0]

def _layout(root):
    hits = {_choice(root, names) for names in (PROJECTS, LOCKS, VENDORS)}
    hits.discard(None)
    if len(hits)>1:
        raise ValueError(f'mixed project, lock or vendor names in {root}. Restore the matching set before continuing')
    return next(iter(hits), 0)

def lock(root):
    return LOCKS[_layout(root)]

def vendor(root):
    return VENDORS[_layout(root)]

def cache(root):
    return CACHES[_layout(root)] if root is not None else CACHES[0]

def domain(meta, graph=False):
    # Pinned records contain source paths but no manifest filename. Retain the
    # original framing for previously valid entries, including offline graphs.
    if meta['entry'].endswith(SOURCES[1]):
        return b'livetick-offline-graph-v1' if graph else b'livetick-package-v1'
    return b'portal-offline-graph-v1' if graph else b'portal-package-v1'
