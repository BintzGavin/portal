#!/usr/bin/env python3
"""Local full-sync stdio LSP: compiler-backed diagnostics and module definitions."""
import portal_layout as layout_names
import argparse,json,pathlib,re,sys,urllib.parse
import portal_compiler
from generics import split_template
import lsp_symbols as sy

class Server:
    def __init__(self,root,entries):
        self.root=root;self.entries=entries;self.docs={};self.last=set();self.shutdown=False
    def path(self,uri):
        u=urllib.parse.urlsplit(uri)
        if u.scheme!='file' or u.netloc not in ('','localhost') or u.query or u.fragment:return None
        p=pathlib.Path(urllib.parse.unquote(u.path)).resolve()
        return p if p.is_relative_to(self.root) and p.suffix in layout_names.SOURCES else None
    def read(self,path):
        p=path.resolve()
        if not p.is_relative_to(self.root) or p.suffix not in layout_names.SOURCES:raise portal_compiler.Error('module escapes source root or is not .portal')
        if p in self.docs:
            text=self.docs[p][0]
            if p.is_relative_to(self.root/layout_names.vendor(self.root)) and text!=p.read_text(encoding='utf8'):
                raise portal_compiler.Error('pinned package source is read-only; explicitly update package')
            return text
        return p.read_text(encoding='utf8')
    def send(self,msg):
        b=json.dumps(msg,ensure_ascii=False,separators=(',',':')).encode();sys.stdout.buffer.write(f'Content-Length: {len(b)}\r\n\r\n'.encode()+b);sys.stdout.buffer.flush()
    @staticmethod
    def col(s):return len(s.encode('utf-16-le'))//2
    def range(self,src,start,end):
        def pos(i):return {'line':src.count('\n',0,i),'character':self.col(src[src.rfind('\n',0,i)+1:i])}
        return {'start':pos(start),'end':pos(end)}
    def diagnostic(self,entry,exc):
        message=str(exc);m=re.search(r'(/[^\n:]+(?:'+'|'.join(map(re.escape,layout_names.SOURCES))+r')):(\d+): ',message);p=entry;n=0
        if m:
            target=pathlib.Path(m.group(1)).resolve()
            if target.is_relative_to(self.root):p=target;n=max(0,int(m.group(2))-1)
        try:lines=self.read(p).split('\n');n=min(n,len(lines)-1);end=self.col(lines[n])
        except (OSError,ValueError,portal_compiler.Error):end=0;n=0
        return p,{'range':{'start':{'line':n,'character':0},'end':{'line':n,'character':end}},'severity':1,'source':'portal','message':message}
    def check(self):
        diagnostics={p:[] for p in self.docs}
        for entry in self.entries:
            # Emit currently mutates its process-wide type table. Isolate each check.
            types=dict(portal_compiler.TYPES)
            try:
                foreign={};program=portal_compiler.load_project(entry,self.root,foreign,read_source=self.read);portal_compiler.Emit(program,foreign,debug=True).compile()
            except (portal_compiler.Error,OSError,ValueError,RecursionError) as e:
                path,d=self.diagnostic(entry,e);items=diagnostics.setdefault(path,[])
                if d not in items:items.append(d)
            finally:
                portal_compiler.TYPES.clear();portal_compiler.TYPES.update(types)
        for p in sorted(set(diagnostics)|self.last):
            params={'uri':p.as_uri(),'diagnostics':diagnostics.get(p,[])}
            if p in self.docs:params['version']=self.docs[p][1]
            self.send({'jsonrpc':'2.0','method':'textDocument/publishDiagnostics','params':params})
        self.last={p for p,d in diagnostics.items() if d}
    def offset(self,src,pos):
        lines=src.split('\n')
        if not 0<=pos['line']<len(lines):return None
        line=lines[pos['line']];target=pos['character'];i=0
        while i<len(line) and self.col(line[:i])<target:i+=1
        if self.col(line[:i])!=target:return None
        return sum(len(x)+1 for x in lines[:pos['line']])+i
    def token_at(self,p,pos):
        src=self.read(p);offset=self.offset(src,pos);ms=sy.tokens(src)
        if offset is None:return src,ms,None
        i=next((i for i,m in enumerate(ms) if m.lastgroup=='id' and m.start()<=offset<m.end()),None)
        return src,ms,i
    def module(self,p,alias):
        aliases,_=sy.imports(self.read(p))
        if alias not in aliases:return None
        spec=aliases[alias]
        if spec.startswith('pkg:'):
            import packages
            try:dest=packages.named_import(self.root,p,spec)
            except packages.PackageError as exc:raise portal_compiler.Error(str(exc)) from exc
        else:dest=(p.parent/spec).resolve()
        return dest if dest.is_relative_to(self.root) and dest.suffix in layout_names.SOURCES else None
    def symbol(self,p,pos,local=False):
        src,ms,i=self.token_at(p,pos)
        if i is None:return None
        if i>=2 and ms[i-1].group()=='::':
            dest=self.module(p,ms[i-2].group());name=ms[i].group();public=True
        elif i+2<len(ms) and ms[i+1].group()=='::' and ms[i+2].lastgroup=='id':
            dest=self.module(p,ms[i].group());name=ms[i+2].group();public=True;i+=2
        elif local and ((i>0 and ms[i-1].group()=='fn') or (i+1<len(ms) and ms[i+1].group()=='(' and (not i or ms[i-1].group()!='.'))):
            dest=p;name=ms[i].group();public=False
        else:return None
        if dest is None:return None
        try:decl=sy.declarations(dest,self.read,public).get(name)
        except portal_compiler.Error:
            if dest!=p or not local:raise
            decl=None
        if decl is None and local and dest==p:decl=sy.builtins().get(name)
        if decl is None:return None
        return dest,name,decl,ms[i]
    def definition(self,p,pos):
        sym=self.symbol(p,pos)
        if sym is None:return None
        dest,name,_,_=sym
        destsrc=self.read(dest);ms=sy.tokens(destsrc)
        for j in range(len(ms)-2):
            if [m.group() for m in ms[j:j+3]] in (['pub','fn',name],['pub','record',name]):
                token=ms[j+2];return {'uri':dest.as_uri(),'range':self.range(destsrc,token.start(),token.end())}
        return None
    def hover(self,p,pos):
        sym=self.symbol(p,pos,True)
        if sym is None:return None
        _,_,decl,m=sym
        return {'contents':{'kind':'plaintext','value':decl[1]},'range':self.range(self.read(p),m.start(),m.end())}
    def completion(self,p,pos):
        src=self.read(p);i=self.offset(src,pos)
        if i is None:return []
        if any(m.lastgroup in ('com','str') and m.start()<i<=m.end() for m in portal_compiler.PAT.finditer(src)):return []
        prefix=src[:i];match=re.search(r'([A-Za-z_][A-Za-z0-9_]*)(::|\.)([A-Za-z_][A-Za-z0-9_]*)?$',prefix)
        if match and (match.start()==0 or prefix[match.start()-1] not in '.:'):
            name,op,partial=match.groups();partial=partial or ''
            if op=='::':
                dest=self.module(p,name)
                choices=sy.declarations(dest,self.read,True) if dest else {}
            else:
                ty=sy.local_types(prefix[:match.start()]).get(name)
                if not ty:return []
                if '::' in ty:
                    alias,ty=ty.split('::');dest=self.module(p,alias);records=sy.declarations(dest,self.read,True) if dest else {}
                else:
                    # Recover record declarations from incomplete files by
                    # parsing the complete prefix before the active function.
                    records={}
                    if ty in ('TxnData','CsvRow'):
                        fields={'TxnData':[('missing','bool'),('data','str'),('handle','file_txn')],'CsvRow':[('done','bool'),('fields','vec_str')]}[ty]
                        records[ty]=(22,'',fields)
                    else:
                        ms=sy.tokens(prefix);j=0
                        while j<len(ms)-2:
                            if ms[j].group()=='record' and ms[j+1].group()==ty and ms[j+2].group()=='{':
                                end=next((m.end() for m in ms[j+3:] if m.group()=='}'),None)
                                if end:
                                    parser=portal_compiler.Parser(prefix[ms[j].start():end]);_,rs,_=parser.program();records[ty]=(22,'',rs[0][1])
                                break
                            j+=1
                        if ty=='FilePatchReceipt' and ty not in records:
                            records[ty]=(22,'',list(portal_compiler.namespace_codegen.PATCH_FIELDS.items()))
                item=records.get(ty);choices={f:(5,t,None) for f,t in item[2]} if item and item[2] else {}
        else:
            m=re.search(r'[A-Za-z_][A-Za-z0-9_]*$',prefix);partial=m.group() if m else ''
            choices=sy.builtins()
        return [{'label':n,'kind':kind,'detail':detail,'textEdit':{'range':self.range(src,i-len(partial),i),'newText':n}} for n,(kind,detail,_) in sorted(choices.items()) if n.startswith(partial)]
    def check_project(self,read):
        types=dict(portal_compiler.TYPES)
        try:
            for entry in self.entries:
                foreign={};program=portal_compiler.load_project(entry,self.root,foreign,read_source=read);portal_compiler.Emit(program,foreign,debug=True).compile()
                portal_compiler.TYPES.clear();portal_compiler.TYPES.update(types)
        finally:
            portal_compiler.TYPES.clear();portal_compiler.TYPES.update(types)
    def rename(self,p,pos,new):
        sym=self.symbol(p,pos,True)
        if sym is None:raise portal_compiler.Error('select a public function')
        dest,old,decl,_=sym
        parser,(_,_,functions)=portal_compiler.parse_file(dest,self.read)
        if old not in parser.exports or decl[0]!=3 or old=='main' or not any(n==old for n,_,_,_ in functions):raise portal_compiler.Error('only exported nongeneric functions are supported')
        if not isinstance(new,str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',new) or new.startswith(('__m_','__g_')) or new in portal_compiler.BUILTINS or new in portal_compiler.TYPES:raise portal_compiler.Error('invalid or reserved new name')
        if new==old:return {'changes':{}}
        self.check_project(self.read)
        # Rename only across the configured, explicitly aliased entry/test
        # graph. Flat imports and unrelated files are intentionally excluded.
        graph={}
        def visit(path):
            if path in graph:return
            aliases,flat=sy.imports(self.read(path))
            if flat:raise portal_compiler.Error('rename requires an explicitly aliased project')
            graph[path]={a:self.module(path,a) for a in aliases}
            for target in graph[path].values():
                if target is None:raise portal_compiler.Error('invalid module')
                visit(target)
        for entry in self.entries:visit(entry)
        if dest not in graph or p not in graph:raise portal_compiler.Error('symbol outside configured project')
        if any(set(path.relative_to(self.root).parts) & set(layout_names.CACHES+layout_names.VENDORS) for path in graph):raise portal_compiler.Error('rename does not edit cached dependencies')
        changes={};projected={}
        for path,aliases in graph.items():
            src=self.read(path);ms=sy.tokens(src);edits=[]
            if path==dest and any(m.lastgroup=='id' and m.group()==new for m in ms):raise portal_compiler.Error('new name already present in declaring module')
            for j,m in enumerate(ms):
                if m.lastgroup!='id' or m.group()!=old:continue
                preceding=ms[j-1].group() if j else ''
                following=ms[j+1].group() if j+1<len(ms) else ''
                if preceding=='::':
                    if j>=2 and aliases.get(ms[j-2].group())==dest:edits.append(m)
                elif path==dest:
                    if preceding=='fn' or following=='(' and preceding!='.':edits.append(m)
                    else:raise portal_compiler.Error('ambiguous local occurrence; rename refused')
            if edits:
                changes[path.as_uri()]=[{'range':self.range(src,m.start(),m.end()),'newText':new} for m in edits]
                for m in reversed(edits):src=src[:m.start()]+new+src[m.end():]
                projected[path]=src
        if dest not in projected:raise portal_compiler.Error('declaration absent')
        self.check_project(lambda path:projected[path] if path in projected else self.read(path))
        return {'changes':changes}
    def handle(self,msg):
        m=msg.get('method');p=msg.get('params') or {};id=msg.get('id');hasid='id' in msg
        result=None;err=None
        try:
            if m=='initialize':result={'capabilities':{'textDocumentSync':{'openClose':True,'change':1},'definitionProvider':True,'hoverProvider':True,'completionProvider':{'triggerCharacters':[':', '.']},'renameProvider':True,'positionEncoding':'utf-16'},'serverInfo':{'name':'Portal local','version':'1.22.0-rc.106'}}
            elif m=='shutdown':self.shutdown=True
            elif m=='exit':return False
            elif self.shutdown:err={'code':-32600,'message':'server is shut down'}
            elif m in ('textDocument/didOpen','textDocument/didChange','textDocument/didClose'):
                doc=p['textDocument'];path=self.path(doc['uri'])
                if path is None:return True
                if m.endswith('didOpen'):self.docs[path]=(doc['text'],doc.get('version'))
                elif m.endswith('didClose'):self.docs.pop(path,None)
                elif path in self.docs:
                    changes=p['contentChanges']
                    if len(changes)==1 and 'range' not in changes[0] and doc['version']>self.docs[path][1]:self.docs[path]=(changes[0]['text'],doc['version'])
                self.check()
            elif m in ('textDocument/definition','textDocument/hover','textDocument/completion','textDocument/rename'):
                path=self.path(p['textDocument']['uri'])
                if path is not None:
                    try:
                        fn=m.rsplit('/',1)[-1]
                        if fn=='rename':result=self.rename(path,p['position'],p['newName'])
                        else:result=getattr(self,fn)(path,p['position'])
                    except (portal_compiler.Error,OSError,ValueError,RecursionError,IndexError) as exc:
                        if m.endswith('/rename'):err={'code':-32602,'message':str(exc)}
                        else:result=[] if m.endswith('/completion') else None
            elif m in ('initialized','$/cancelRequest','textDocument/didSave'):pass
            elif hasid:err={'code':-32601,'message':'method not supported'}
        except (KeyError,ValueError,TypeError,IndexError,UnicodeError) as e:err={'code':-32602,'message':'invalid params'}
        if hasid:self.send({'jsonrpc':'2.0','id':id,**({'error':err} if err else {'result':result})})
        return True
    def run(self):
        inp=sys.stdin.buffer
        while True:
            headers={}
            while True:
                line=inp.readline(8192)
                if not line:return
                if line in (b'\r\n',b'\n'):break
                if b':' not in line:return
                k,v=line.split(b':',1);headers[k.lower()]=v.strip()
            try:n=int(headers[b'content-length'])
            except (KeyError,ValueError):return
            if not 0<=n<=8*1024*1024:return
            raw=inp.read(n)
            if len(raw)!=n:return
            try:msg=json.loads(raw)
            except ValueError:continue
            if isinstance(msg,dict) and not self.handle(msg):return

def main():
    a=argparse.ArgumentParser();a.add_argument('--root',required=True,type=pathlib.Path);a.add_argument('--entry',action='append',type=pathlib.Path);args=a.parse_args();root=args.root.resolve()
    if not root.is_dir():a.error('root must exist')
    if args.entry:entries=[(root/p).resolve() for p in args.entry]
    else:
        from portal_workspace import read_manifest
        _,entry,tests=read_manifest(root);entries=[entry,*tests]
    if not all(p.is_relative_to(root) and p.suffix in layout_names.SOURCES and p.is_file() for p in entries):a.error('entries must be existing .portal files within root')
    Server(root,entries).run()
if __name__=='__main__':main()
