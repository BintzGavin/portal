"""Find direct source callers or inspect outgoing lexical dependencies across graph-v1 entry and tests."""
import argparse
import json
import re
from pathlib import Path
import sys
import tempfile

import portal_core as core
import portal_packages as packages
import portal_workspace as workspace
import source_locations as hints
from portal_frontend import CallableParser, PackageContext, compiler_session, intern_signature
from portal_guide import safe_text
from portal_impact import snapshot, encode, fingerprint


class Query:
    def __init__(self, stage, name):
        self.stage, self.name = stage, name
        self.matches = {}

    def define(self, path, symbol, function):
        if core.split_template(function[0])[0] == self.name:
            module = path.relative_to(self.stage).as_posix()
            self.symbols[symbol] = module
            self.matches.setdefault(module, (function.line, {}))

    def site(self, path, caller, spelling, symbol):
        module = self.symbols.get(symbol)
        if module is None:
            return
        token = spelling.last
        key = (path.relative_to(self.stage).as_posix(), token.line, token.column,
               core.split_template(caller[0])[0], str(spelling))
        self.matches[module][1].setdefault(key, set()).add(self.entry)

    def scan(self, entry, api, lock):
        # Root modules have unmangled names. Never mix their symbol spaces.
        self.entry = entry.relative_to(self.stage).as_posix()
        self.symbols = {}
        signatures = {}
        core.load_project(entry,self.stage,{},parser_factory=lambda s,p:CallableParser(s,p,signatures),
            portal_signatures=signatures,portal_intern=lambda a,r:intern_signature(signatures,a,r),
            package_api=api,package_lock=lock,observer=self)

    def report(self, files, module):
        locations = {m:line for m,(line,_) in self.matches.items() if module is None or module==m}
        if len(locations)!=1:
            return dict(name=self.name,status='ambiguous' if locations else 'not-found',definitions=locations)
        target,line = next(iter(locations.items()))
        sites = []
        current = None
        for (source,row,col,caller,spelling),roots in sorted(self.matches[target][1].items()):
            if source!=current:
                current = source
                raw = (self.stage/source).read_bytes()
                offsets = [0]
                for i,b in enumerate(raw):
                    if b==10 or (b==13 and raw[i+1:i+2]!=b'\n'):
                        offsets.append(i+1)
            base = offsets[row-1]
            # One-based Unicode columns, half-open byte offsets on original disk text.
            text = raw[base:offsets[row] if row<len(offsets) else None].decode('utf8')
            start = base+len(text[:col-1].encode())
            end = start+len(self.name.encode())
            if raw[start:end]!=self.name.encode():
                raise ValueError('unverified source span in '+source)
            sites.append(dict(path=source,sha256=files[source],line=row,column=col,startByte=start,
                              endByte=end,caller=caller,spelling=spelling,roots=sorted(roots)))
        return dict(status='ok',name=self.name,path=target,line=line,sha256=files[target],
                    scope='resolved direct source calls in entry and test modules, including imported dependencies and templates',
                    calls=sites)


class BatchQuery(Query):
    """Resolve each entry/test once; reuse the existing per-name receipt."""
    def __init__(self, stage, names):
        self.stage = stage
        self.queries = {name:Query(stage,name) for name in names}

    def scan(self, entry, api, lock):
        for q in self.queries.values():
            q.entry = entry.relative_to(self.stage).as_posix()
            q.symbols = {}
        super().scan(entry,api,lock)

    def define(self, path, symbol, function):
        q = self.queries.get(core.split_template(function[0])[0])
        if q is not None:
            q.define(path,symbol,function)
            self.symbols[symbol] = q

    def site(self, path, caller, spelling, symbol):
        q = self.symbols.get(symbol)
        if q is not None:
            q.site(path,caller,spelling,symbol)

    def report(self, files, module):
        return dict(schema='portal-callers-batch-1',revision=fingerprint(files),
                    results=[q.report(files,module) for q in self.queries.values()])


def analyze(root, name, module, *, batch=False, outgoing=False, depth=2, include_source=False):
    with tempfile.TemporaryDirectory(prefix='portal-callers-') as tmp:
        stage = Path(tmp).resolve()/'inputs'
        if stage.is_relative_to(root):
            raise ValueError('place temporary storage outside the project')
        files = snapshot(root,stage)
        desc = workspace.manifest_data(stage)
        if not isinstance(desc,dict) or desc.get('edition')!='graph-v1' or 'native' in desc:
            raise ValueError('callers needs a graph-v1 project without native bindings')
        _,entry,tests = workspace.read_manifest(stage,graph=True)
        api = PackageContext()
        if outgoing:
            from portal_outgoing import OutgoingQuery
            q=OutgoingQuery(stage,name)
        else:q = BatchQuery(stage,name) if batch else Query(stage,name)
        old = hints.enabled
        try:
            lock = api.verify(stage)
            api.verify_imports(stage,lock,[entry,*tests])
            hints.enabled = True
            with compiler_session():
                for source in (entry,*tests):
                    q.scan(source,api,lock)
            result = q.report(files,module,depth,include_source) if outgoing else q.report(files,module)
        except (core.Error,packages.PackageError,ValueError,OSError) as exc:
            raise ValueError(str(exc).replace(str(stage)+'/','')) from exc
        finally:
            hints.enabled = old
        if snapshot(root)!=files:
            raise ValueError('project changed during lookup')
        return result


def render_text(result, name):
    if result['status']!='ok':
        print(result['status']+'  '+safe_text(name))
        for m,line in sorted(result['definitions'].items()):
            print(safe_text(f'  --module {m}  (line {line})'))
    else:
        print(safe_text('{path}:{line}  {name}'.format(**result)))
        for call in result['calls']:
            print(safe_text("  {path}:{line}:{column}  {caller} → {spelling}".format(**call)))
        print(str(len(result['calls']))+' direct source calls')


def main(argv):
    p = argparse.ArgumentParser(prog='portal callers',description=__doc__)
    p.add_argument('--project',type=Path,default=Path.cwd())
    p.add_argument('--module',help='exact project-relative declaration path for duplicate names')
    p.add_argument('--format',choices=['text','compact','json'],default='text')
    p.add_argument('name',nargs='?')
    p.add_argument('--batch',nargs='+',metavar='NAME',help='resolve up to 32 distinct names in one source revision')
    p.add_argument('--outgoing',action='store_true',help='inspect a function and its lexical source dependencies')
    p.add_argument('--depth',type=int,choices=range(5),help='outgoing source dependency depth (default 2)')
    p.add_argument('--include-source',action='store_true',help='include bounded exact declaration source in outgoing report')
    args = p.parse_args(argv)
    if args.outgoing and (args.batch is not None or args.name is None):p.error('--outgoing requires a single NAME')
    if not args.outgoing and (args.depth is not None or args.include_source):p.error('--depth and --include-source require --outgoing')
    if args.outgoing and (len(args.name)>256 or re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',args.name) is None):p.error('--outgoing requires an identifier of at most 256 characters')
    if (args.name is None)==(args.batch is None):
        p.error('supply exactly one NAME or --batch NAME...')
    if args.batch is not None and (len(args.batch)>32 or len(set(args.batch))!=len(args.batch) or
                                   any(len(n)>256 or re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',n) is None for n in args.batch)):
        p.error('--batch requires 1 to 32 distinct identifiers of at most 256 characters')
    try:
        result = analyze(workspace.locate(args.project),args.batch if args.batch is not None else args.name,
                         args.module,batch=args.batch is not None,outgoing=args.outgoing,
                         depth=args.depth if args.depth is not None else 2,include_source=args.include_source)
    except (ValueError,RuntimeError,OSError,workspace.ProjectError,packages.PackageError,core.Error) as exc:
        print('portal callers: '+safe_text(str(exc)),file=sys.stderr)
        return 1
    if args.format!='text':
        print(encode(result) if args.format=='compact' else json.dumps(result,indent=2))
    elif args.outgoing:
        from portal_outgoing import render_text as outgoing_text
        outgoing_text(result,safe_text)
    elif args.batch is not None:
        print('revision '+result['revision'])
        for row in result['results']:
            render_text(row,row['name'])
    else:
        render_text(result,args.name)
    rows = result['results'] if args.batch is not None else [result]
    return 0 if all(r['status']=='ok' for r in rows) else 2
