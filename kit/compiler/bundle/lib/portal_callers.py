"""Find direct source calls to a named function across graph-v1 entry and tests."""
import argparse
import json
from pathlib import Path
import sys
import tempfile

import portal_core as core
import portal_packages as packages
import portal_workspace as workspace
import source_locations as hints
from portal_frontend import CallableParser, PackageContext, compiler_session, intern_signature
from portal_guide import safe_text
from portal_impact import snapshot, encode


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


def analyze(root, name, module):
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
        q = Query(stage,name)
        old = hints.enabled
        try:
            lock = api.verify(stage)
            api.verify_imports(stage,lock,[entry,*tests])
            hints.enabled = True
            with compiler_session():
                for source in (entry,*tests):
                    q.scan(source,api,lock)
            result = q.report(files,module)
        except (core.Error,packages.PackageError,ValueError,OSError) as exc:
            raise ValueError(str(exc).replace(str(stage)+'/','')) from exc
        finally:
            hints.enabled = old
        if snapshot(root)!=files:
            raise ValueError('project changed during lookup')
        return result


def main(argv):
    p = argparse.ArgumentParser(prog='portal callers',description=__doc__)
    p.add_argument('--project',type=Path,default=Path.cwd())
    p.add_argument('--module',help='exact project-relative declaration path for duplicate names')
    p.add_argument('--format',choices=['text','compact','json'],default='text')
    p.add_argument('name')
    args = p.parse_args(argv)
    try:
        result = analyze(workspace.locate(args.project),args.name,args.module)
    except (ValueError,RuntimeError,OSError,workspace.ProjectError,packages.PackageError,core.Error) as exc:
        print('portal callers: '+safe_text(str(exc)),file=sys.stderr)
        return 1
    if args.format!='text':
        print(encode(result) if args.format=='compact' else json.dumps(result,indent=2))
    elif result['status']!='ok':
        print(result['status']+'  '+safe_text(args.name))
        for m,line in sorted(result['definitions'].items()):
            print(safe_text(f'  --module {m}  (line {line})'))
    else:
        print(safe_text('{path}:{line}  {name}'.format(**result)))
        for call in result['calls']:
            print(safe_text("  {path}:{line}:{column}  {caller} → {spelling}".format(**call)))
        print(str(len(result['calls']))+' direct source calls')
    return 0 if result['status']=='ok' else 2
