"""Bounded lexical source dependency slices from the existing module resolver."""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import portal_core as core
from portal_frontend import CallableParser, intern_signature
from portal_impact import fingerprint

MAX_NODES=128
MAX_GROUPS=256
MAX_SITES=512
MAX_ROOTS_SHOWN=16
MAX_SOURCE_BYTES=65536
MAX_CAPTURE_NODES=32768
MAX_CAPTURE_OCCURRENCES=500000

class ByteIndex:
    def __init__(self,raw,expected):
        if sha256(raw).hexdigest()!=expected:raise ValueError('captured source bytes changed')
        self.raw=raw
        self.lines=[0]
        for i,b in enumerate(raw):
            if b==10 or (b==13 and raw[i+1:i+2]!=b'\n'):self.lines.append(i+1)
    def span(self,token):
        line,col,value=token.line,token.column,token.value
        if not 1<=line<=len(self.lines) or col<1:raise ValueError('unverified source token position')
        base=self.lines[line-1]
        text=self.raw[base:self.lines[line] if line<len(self.lines) else None].decode('utf8')
        start=base+len(text[:col-1].encode())
        end=start+len(value.encode())
        if col-1>len(text) or self.raw[start:end]!=value.encode():
            raise ValueError('unverified source token span')
        return dict(line=line,column=col,startByte=start,endByte=end)

class OutgoingQuery:
    """Aggregates declaration nodes by exact project path and base function name.

    Symbol tables are reset for each entry/test, since a root's symbols are
    unmangled. This is a lexical report, not a dynamic or effect-check graph.
    """
    def __init__(self,stage,name):
        self.stage,self.name=stage,name
        self.nodes={}
        self.links=defaultdict(dict)
        self.occurrences=0

    def key(self,path,function):
        return (path.relative_to(self.stage).as_posix(),core.split_template(function[0])[0])

    def scan(self,entry,api,lock,read_source=None):
        self.entry=entry.relative_to(self.stage).as_posix()
        self.symbols={}
        signatures={}
        def factory(src,path):
            parser=CallableParser(src,path,signatures)
            parser.capture_declarations=True
            return parser
        core.load_project(entry,self.stage,{},read_source=read_source,parser_factory=factory,
            portal_signatures=signatures,portal_intern=lambda a,r:intern_signature(signatures,a,r),
            package_api=api,package_lock=lock,observer=self)

    def tick(self):
        self.occurrences+=1
        if self.occurrences>MAX_CAPTURE_OCCURRENCES:raise ValueError('outgoing source capture exceeds 500000 definition/call/reference occurrences')

    def define(self,path,symbol,function):
        self.tick()
        key=self.key(path,function)
        if len(key[1])>256:raise ValueError('outgoing function identifier exceeds 256 characters')
        start,end=function.declaration_start,function.declaration_end
        if start.value not in ('pub','fn') or end.value!='}':
            raise ValueError('invalid declaration token boundary')
        if key not in self.nodes:
            if len(self.nodes)>=MAX_CAPTURE_NODES:raise ValueError('outgoing declaration capture exceeds 32768 functions')
            self.nodes[key]=(start,end,core.split_template(function[0])[1],set())
        old_start,old_end,_,roots=self.nodes[key]
        if (start,end)!=(old_start,old_end):raise ValueError('inconsistent declaration across roots')
        roots.add(self.entry)
        self.symbols[symbol]=key

    def observe(self,path,function,spelling,kind,target):
        self.tick()
        caller=self.key(path,function)
        if caller not in self.nodes:raise ValueError('missing source caller definition')
        token=spelling.last
        if len(str(spelling))>1024:raise ValueError('outgoing call spelling exceeds 1024 characters')
        group=self.links[caller].setdefault((kind,target),{})
        key=(token.line,token.column,token.value,str(spelling))
        group.setdefault(key,(token,set()))[1].add(self.entry)

    def site(self,path,caller,spelling,symbol):
        target=self.symbols.get(symbol)
        self.observe(path,caller,spelling,'call' if target is not None else 'resolved-nonfunction',
                     target if target is not None else str(symbol))

    def local_site(self,path,caller,spelling):
        self.observe(path,caller,spelling,'local-callee',str(spelling))

    def reference(self,path,caller,spelling,symbol):
        target=self.symbols.get(symbol)
        if target is not None:self.observe(path,caller,spelling,'function-reference',target)

    @staticmethod
    def root_info(roots):
        ordered=sorted(roots)
        return dict(roots=ordered[:MAX_ROOTS_SHOWN],rootCount=len(ordered))

    def report(self,files,module,depth=2,include_source=False,read_bytes=None):
        if not 0<=depth<=4:raise ValueError('outgoing depth must be 0..4')
        eligible={p:self.nodes[(p,n)][0].line for p,n in self.nodes if n==self.name and (module is None or p==module)}
        summary={'schema':'portal-outgoing-1','revision':fingerprint(files),'name':self.name}
        if len(eligible)!=1:
            return dict(summary,status='ambiguous' if eligible else 'not-found',definitions=eligible)
        root=(next(iter(eligible)),self.name)
        nodes=[root];dist={root:0};node_limit=False
        for caller in nodes:
            if dist[caller]>=depth:continue
            targets=sorted({target for kind,target in self.links.get(caller,{}) if kind in ('call','function-reference')})
            for target in targets:
                if target in dist:continue
                if len(nodes)>=MAX_NODES:node_limit=True;continue
                dist[target]=dist[caller]+1;nodes.append(target)
        ids={key:i for i,key in enumerate(nodes)}
        indexes={}
        def index(path):
            if path not in indexes:
                raw=read_bytes(path) if read_bytes is not None else (self.stage/path).read_bytes()
                indexes[path]=ByteIndex(raw,files[path])
            return indexes[path]
        source_budget=MAX_SOURCE_BYTES
        declarations=[];source_omitted=0
        for key in nodes:
            path,name=key;start,end,type_params,roots=self.nodes[key]
            ix=index(path);a,b=ix.span(start),ix.span(end)
            if b['endByte']<=a['startByte']:raise ValueError('invalid declaration byte range')
            decl=dict(line=a['line'],column=a['column'],startByte=a['startByte'],endByte=b['endByte'])
            node=dict(id=ids[key],path=path,name=name,sha256=files[path],depth=dist[key],
                      declaration=decl,public=start.value=='pub',typeParameters=list(type_params),**self.root_info(roots))
            if include_source:
                size=b['endByte']-a['startByte']
                if size<=source_budget:
                    node['source']=ix.raw[a['startByte']:b['endByte']].decode('utf8')
                    source_budget-=size
                else:
                    node['sourceOmitted']=True;source_omitted+=1
            declarations.append(node)
        edges=[];boundaries=[];frontier=[];sites_used=groups_omitted=sites_omitted=0
        for caller in nodes:
            groups=self.links.get(caller,{})
            outside={target for kind,target in groups if kind in ('call','function-reference') and target not in ids}
            if outside:frontier.append(dict(node=ids[caller],distinctTargets=len(outside)))
            for (kind,target),sites in sorted(groups.items(),key=lambda row:(row[0][0],row[0][1])):
                direct=kind in ('call','function-reference')
                if direct and target not in ids:continue
                available=MAX_SITES-sites_used
                if len(edges)+len(boundaries)>=MAX_GROUPS or available<=0:
                    groups_omitted+=1;sites_omitted+=len(sites);continue
                ordered=sorted(sites.items())
                shown=[]
                for (line,col,value,spelling),(token,roots) in ordered[:available]:
                    point=index(caller[0]).span(token)
                    shown.append(dict(**point,spelling=spelling,**self.root_info(roots)))
                sites_used+=len(shown)
                omitted=len(sites)-len(shown);sites_omitted+=omitted
                row=dict(fromNode=ids[caller],kind=kind,sites=shown,siteCount=len(sites))
                if direct:
                    row['toNode']=ids[target];edges.append(row)
                else:
                    row['symbol']=target;boundaries.append(row)
        roots_omitted=any(n['rootCount']>len(n['roots']) for n in declarations) or any(
            s['rootCount']>len(s['roots']) for row in edges+boundaries for s in row['sites'])
        return dict(summary,status='ok',root=0,depth=depth,scope='lexical resolved source function calls and function references across entry/tests; local callees and observed non-function calls are boundaries; intrinsic syntax and enum constructors are not exhaustively listed; no runtime reachability or type-check claim',
                    nodes=declarations,edges=edges,boundaries=boundaries,frontier=frontier,
                    limits=dict(nodes=MAX_NODES,groups=MAX_GROUPS,sites=MAX_SITES,rootsPerItem=MAX_ROOTS_SHOWN,sourceBytes=MAX_SOURCE_BYTES),
                    truncated=bool(node_limit or groups_omitted or sites_omitted or roots_omitted or source_omitted),
                    omissions=dict(nodeLimit=node_limit,groups=groups_omitted,sites=sites_omitted,rootLists=roots_omitted,sourceNodes=source_omitted))

def render_text(result,safe_text):
    if result['status']!='ok':
        print(safe_text(result['status']+'  '+result['name']))
        for path,line in sorted(result['definitions'].items()):print(safe_text(f'  --module {path}  (line {line})'))
        return
    print('revision '+result['revision'])
    for node in result['nodes']:
        print(safe_text(f"{node['id']}  {node['path']}:{node['declaration']['line']}  {node['name']}"))
        if 'source' in node:print(safe_text(node['source']))
    for edge in result['edges']:
        print(f"{edge['fromNode']}  {edge['kind']} → {edge['toNode']} ({edge['siteCount']} sites)")
    for boundary in result['boundaries']:
        print(safe_text(f"{boundary['fromNode']}  {boundary['kind']} → {boundary['symbol']} ({boundary['siteCount']} sites)"))
    for item in result['frontier']:print(f"{item['node']}  {item['distinctTargets']} source targets outside selected depth/node limit")
    if result['truncated']:print('output bounds reached; see JSON omissions')
