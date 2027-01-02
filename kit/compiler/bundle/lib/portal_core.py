#!/usr/bin/env python3
"""Portal: small general-program typed front end, native C11 lowering.
No embedded C syntax accepted. The checked AST is separate from the backend.
"""
import argparse, dataclasses, json, pathlib, re, subprocess, sys, tempfile, time, hashlib, math, os
from portal_types import split_type_app,type_app
SOURCE_CORE=pathlib.Path(__file__).resolve().parent
PORTAL_DIR=pathlib.Path(__file__).resolve().parent
from generics import split_template, specialize
import ffi_native
import ffi_local
import task_codegen
import fault_codegen
import unicode_codegen
import json_codec
import presence
import frozen_arrays as arrays
import policy_fast
import effect_report
import map_codegen
import int_map_codegen
import map_storage
from native_ranges import Facts, ANY
import local_storage
from text_lowering import text_argument, append_snapshot, concat_tree
from native_check import run_check
import source_locations as hints
from integer_literals import TOKEN as INT_TOKEN, normalize as normalize_integer
import fixed_widths as fw
import portal_callable_widths
import box_codegen
import float32_codegen as fp32
import float_wire_codegen
import vector_edits
import wire_vectors
import order_codegen
import numeric_codegen
import parts_codegen
import edit_codegen
import position_codegen
import math_codegen
import communicate
import affected
import environment_codegen
import entropy_codegen
import namespace_codegen
import byte_codec_codegen
import buffer_patch_codegen
import stage_position_codegen
import byte_ring_codegen
import gzip_encoder_codegen
import buffer_stdout_codegen
import reuse_codegen
import iteration_scope
import checked_select
import reader_paths
import vector_origins
from loop_sugar import parse_range
from source_locations import Located, carry, label, directive, annotate, diagnostic_label
from target_profile import detect as detect_target, features as target_features, TargetError
class Error(Exception): pass
# Internal declaration marker cannot be spelled as a source type.
ENUM_VARIANT='__m_enum_variant'
def enum_decl(m):return bool(m) and all(t==ENUM_VARIANT or payload_enums.is_payload(t) for _,t in m)
import payload_enums
def enum_symbol(n,v):return 'E_'+str(len(n))+'_'+n+'_'+v
# Audited local native adapters: declaration names, parameter and result
# types are fixed. Source never supplies a C symbol, linker flag, or library path.
FOREIGN_ABI={
    ('zlib','crc32'):(['i64','str'],'result<i64>'),
    ('zlib','adler32'):(['i64','str'],'result<i64>'),
    ('zlib','compress'):(['str','i64'],'result<str>'),
    ('zlib','uncompress'):(['str','i64'],'result<str>'),
    **ffi_native.C_ABI,
}
TYPES={'i64':'I','f64':'F','bool':'bool','str':'S','vec_i64':'VI *','vec_str':'VS *','map_str_i64':'M *','map_i64_i64':'IM *','void':'void','reader':'Reader *','stdin_reader':'LTStdinReader *','writer':'Writer *','staged_writer':'LTStage *','policy':'Policy *','database':'LTDB *','statement':'LTST *','http_server':'HttpServer *','http_request':'HttpRequest *','http_response':'HttpResponse *','buffer':'LB *','file_txn':'LT *','TxnData':'TD','CsvRow':'LTCsvRow','DirectoryListing':'LTDirectoryListing','FileMetadata':'LTFileMetadata','ProcessResult':'LTProcessResult','json_doc':'JDoc *'}
TYPES.update(fw.CTYPES)
TYPES["f32"]="float"
BUILTINS={
'process_run':(['str','vec_str','i64','i64'],'result<ProcessResult>'),
'__g_time_wall':([], 'result<i64>'),'__g_time_tick':([], 'result<i64>'),'__g_time_wait':(['i64'],'result<i64>'),
'__g_gzip_open':(['str','i64'],'result<reader>'),
'stdin_open':([], 'result<stdin_reader>'),'stdin_read_chunk':(['stdin_reader','i64'],'result<str>'),'stdin_read_line':(['stdin_reader','i64'],'result<str>'),'stdin_read_record':(['stdin_reader','i64','i64'],'result<str>'),'stdin_close':(['stdin_reader'],'result<i64>'),
'list_directory':(['str','i64'],'result<DirectoryListing>'),'stat_entry':(['str','str'],'result<FileMetadata>'),
'http_call':(['i64','str','str','str'],'result<http_response>'),'http_response_status':(['http_response'],'i64'),'http_response_body':(['http_response'],'str'),
'parse_i64':(['str'],'result<i64>'),'i64_text':(['i64'],'str'),'http_listen_on':(['i64'],'result<http_server>'),
'jdoc_first':(['json_doc','i64'],'result<i64>'),
'jdoc_next':(['json_doc','i64'],'result<i64>'),
'jdoc_name':(['json_doc','i64'],'result<str>'),
'jdoc_parse':(['str'], 'result<json_doc>'),
'jdoc_new':(['i64', 'str'], 'result<json_doc>'),
'jdoc_kind':(['json_doc', 'i64'], 'result<i64>'),
'jdoc_text':(['json_doc', 'i64'], 'result<str>'),
'jdoc_size':(['json_doc', 'i64'], 'result<i64>'),
'jdoc_at':(['json_doc', 'i64', 'i64'], 'result<i64>'),
'jdoc_key':(['json_doc', 'i64', 'i64'], 'result<str>'),
'jdoc_get':(['json_doc', 'i64', 'str'], 'result<i64>'),
'jdoc_set':(['json_doc', 'i64', 'i64', 'str'], 'result<i64>'),
'jdoc_add':(['json_doc', 'i64', 'str', 'i64', 'str'], 'result<i64>'),
'jdoc_remove':(['json_doc', 'i64', 'i64'], 'result<i64>'),
'jdoc_serialize':(['json_doc', 'i64'], 'result<str>'),
'csv_read':(['reader'],'result<CsvRow>'),'csv_encode':(['vec_str'],'result<str>'),
'task_cancelled':([], 'bool'),
'db_open':(['str'],'result<database>'),'db_open_mode':(['str','str'],'result<database>'),'db_close':(['database'],'result<i64>'),'db_exec':(['database','str'],'result<i64>'),'db_prepare':(['database','str'],'result<statement>'),'stmt_param_count':(['statement'],'result<i64>'),'stmt_bind_i64':(['statement','i64','i64'],'result<i64>'),'stmt_bind_f64':(['statement','i64','f64'],'result<i64>'),'stmt_bind_text':(['statement','i64','str'],'result<i64>'),'stmt_bind_blob':(['statement','i64','str'],'result<i64>'),'stmt_bind_null':(['statement','i64'],'result<i64>'),'stmt_blob':(['statement','i64'],'result<str>'),'stmt_blob_size':(['statement','i64'],'result<i64>'),'stmt_is_null':(['statement','i64'],'result<bool>'),'stmt_step':(['statement'],'result<i64>'),'stmt_i64':(['statement','i64'],'result<i64>'),'stmt_f64':(['statement','i64'],'result<f64>'),'stmt_text':(['statement','i64'],'result<str>'),'stmt_reset':(['statement'],'result<i64>'),'stmt_close':(['statement'],'result<i64>'),
'policy_open':(['str'],'result<policy>'),'policy_reload':(['policy','str'],'result<i64>'),'policy_eval':(['policy','i64','i64','i64'],'i64'),'policy_generation':(['policy'],'i64'),
'http_listen':([], 'result<http_server>'),'http_port':(['http_server'],'i64'),'http_next':(['http_server'],'result<http_request>'),'http_pool_next':([], 'result<http_request>'),'http_pool_done':(['http_request'],'result<i64>'),'http_status':(['http_request'],'i64'),'http_method':(['http_request'],'str'),'http_path':(['http_request'],'str'),'http_body':(['http_request'],'str'),'http_header':(['http_request','str'],'str'),'http_reply':(['http_request','i64','str'],'bool'),'http_reply_json':(['http_request','i64','str'],'bool'),'concat':(['str','str'],'str'),'flush':([], 'void'),
'txn_open':(['str'],'result<TxnData>'),'txn_write':(['file_txn','str'],'result<i64>'),'txn_close':(['file_txn'],'result<i64>'),
'parse_f64':(['str'],'result<f64>'),'i64_to_f64':(['i64'],'result<f64>'),'f64_to_i64':(['f64'],'result<i64>'),
 'try_i64_add':(['i64', 'i64'],'result<i64>'),'try_i64_sub':(['i64', 'i64'],'result<i64>'),'try_i64_mul':(['i64', 'i64'],'result<i64>'),'try_i64_div':(['i64', 'i64'],'result<i64>'),'try_i64_mod':(['i64', 'i64'],'result<i64>'),'try_i64_neg':(['i64'],'result<i64>'),
 'try_f64_add':(['f64','f64'],'result<f64>'),'try_f64_sub':(['f64','f64'],'result<f64>'),'try_f64_mul':(['f64','f64'],'result<f64>'),'try_f64_div':(['f64','f64'],'result<f64>'),'f64_text':(['f64'],'str'),'f64_signbit':(['f64'],'bool'),
'buffer_new':([],'buffer'),'buffer_append':(['buffer','str'],'void'),'buffer_clear':(['buffer'],'void'),'buffer_byte':(['buffer','i64'],'void'),'eprint':(['str'],'void'),
'buffer_integer':(['buffer','i64'],'void'),'buffer_write_int':(['buffer','i64','i64','bool','bool'],'result<i64>'),'buffer_write_u64':(['buffer','u64','i64','bool'],'result<i64>'),'buffer_value':(['buffer'],'str'),'buffer_take':(['buffer'],'str'),
'argc':([], 'i64'),'arg':(['i64'],'str'),'read_file':(['str'],'str'),'try_read_file':(['str'],'result<str>'),'try_open':(['str'],'result<reader>'),'try_open_regular':(['str'],'result<reader>'),'read_line':(['reader'],'result<str>'),'read_record':(['reader','i64','i64'],'result<str>'),'read_line_view':(['reader'],'result<str>'),'read_chunk':(['reader','i64'],'result<str>'),'read_chunk_view':(['reader','i64'],'result<str>'),'reader_regular':(['reader'],'bool'),'reader_close':(['reader'],'result<i64>'),'stage_begin':(['str'],'result<staged_writer>'),'stage_write':(['staged_writer','str'],'result<i64>'),'stage_abort':(['staged_writer'],'result<i64>'),'stage_commit':(['staged_writer'],'result<bool>'),'writer_create':(['str'],'result<writer>'),'writer_write':(['writer','str'],'result<i64>'),'writer_flush':(['writer'],'result<i64>'),'writer_close':(['writer'],'result<i64>'),'len':(['str'],'i64'),
'find_byte':(['str','i64','i64','i64'],'i64'),'valid_utf8':(['str'],'bool'),**unicode_codegen.BUILTINS,
'read_u8':(['str','i64'],'result<i64>'),'read_u16_le':(['str','i64'],'result<i64>'),'read_u16_be':(['str','i64'],'result<i64>'),'read_u32_le':(['str','i64'],'result<i64>'),'read_u32_be':(['str','i64'],'result<i64>'),'read_i64_le':(['str','i64'],'result<i64>'),'read_i64_be':(['str','i64'],'result<i64>'),'read_u64_le':(['str','i64'],'result<u64>'),'read_u64_be':(['str','i64'],'result<u64>'),
'byte':(['str','i64'],'i64'),'slice':(['str','i64','i64'],'str'),'eq':(['str','str'],'bool'),
'cmp':(['str','str'],'i64'),'print':(['str'],'void'),'print_i64':(['i64'],'void'),'fail':(['str'],'void'),
'vec_i64':([], 'vec_i64'),'vec_str':([], 'vec_str'),'push_i64':(['vec_i64','i64'],'void'),
'push_str':(['vec_str','str'],'void'),'get_i64':(['vec_i64','i64'],'i64'),'get_str':(['vec_str','i64'],'str'),
'set_i64':(['vec_i64','i64','i64'],'void'),'len_i64':(['vec_i64'],'i64'),'len_str':(['vec_str'],'i64'),
'sort_str':(['vec_str'],'void'),'map_str_i64':([], 'map_str_i64'),
'map_i64_i64':([], 'map_i64_i64'),'imap_store':(['map_i64_i64','i64','i64'],'void'),'imap_add':(['map_i64_i64','i64','i64'],'bool'),'imap_get':(['map_i64_i64','i64','i64'],'i64'),'imap_find':(['map_i64_i64','i64'],'result<i64>'),'imap_erase':(['map_i64_i64','i64'],'bool'),'imap_length':(['map_i64_i64'],'i64'),'imap_keys':(['map_i64_i64'],'vec_i64'),
'map_put':(['map_str_i64','str','i64'],'void'),'map_insert_new':(['map_str_i64','str','i64'],'bool'),'map_get':(['map_str_i64','str','i64'],'i64'),
}
# Program-lifetime ownership: allocations are reclaimed at process exit.
# No deallocation surface until checked ownership and safe borrowing are implemented.
PAT=re.compile(r'(?P<ws>\s+)|(?P<com>//[^\n]*)|(?P<str>"(?:[^"\\\n]|\\.)*")|(?P<float32>(?:0|[1-9][0-9]*)(?:\.[0-9]+(?:[eE][+-]?[0-9]+)?|[eE][+-]?[0-9]+)?f32)|(?P<float>(?:0|[1-9][0-9]*)(?:\.[0-9]+(?:[eE][+-]?[0-9]+)?|[eE][+-]?[0-9]+))|(?P<num>'+INT_TOKEN+r')|(?P<id>[A-Za-z_][A-Za-z0-9_]*)|(?P<op>::|->|==|!=|<=|>=|&&|\|\||[(){}:;,.=+*/%<>!?&|^~\[\]\-])')
@dataclasses.dataclass
class Token:
    kind:str; value:str; line:int; column:int|None=None
def scan(src,filename=None):
    i=0; line=1; line_start=0; out=[]
    while i<len(src):
        m=PAT.match(src,i)
        if not m: raise hints.syntax(Error(f"line {line}: invalid token"),"syntax.token",filename,Token("bad",src[i],line,i-line_start+1))
        k=m.lastgroup; v=m.group()
        if k not in ('ws','com'): out.append(Token(k,v,line,i-line_start+1))
        if '\n' in v:line_start=i+v.rfind('\n')+1
        line+=v.count('\n'); i=m.end()
    out.append(Token('eof','<eof>',line,i-line_start+1)); return out
BUILTINS.update(fw.SIGNATURES)
BUILTINS.update(fp32.SIGNATURES)
class Parser:
    def __init__(self,source,filename=None):self.t=scan(source,filename);self.i=0;self.exports=set();self.foreign={};self.filename=filename
    def tok(self):return self.t[self.i]
    def at(self,v):return self.tok().value==v
    def take(self,v=None):
        t=self.tok()
        if v is not None and t.value!=v:raise hints.syntax(Error(f"line {t.line}: expected {v}, got {t.value}"),"syntax.expected",self.filename,t,expected=v,actual=t.value,previous=self.t[self.i-1] if self.i else None)
        self.i+=1;return t
    def ident(self):
        t=self.take()
        if t.kind!='id':
            shown=repr(t.value[:60])+('...' if len(t.value)>60 else '')
            raise hints.syntax(Error(f"line {t.line}: expected identifier, got {shown} (column {t.column})"),"syntax.identifier",self.filename,t)
        if t.value in {'fn','use','let','var','if','else','while','for','return','break','continue','true','false','record','enum','match','arena','pub','as','extern'}:
            raise hints.syntax(Error(f"line {t.line}: expected identifier; '{t.value}' is a reserved keyword, choose a different name (column {t.column})"),"syntax.identifier",self.filename,t)
        if t.value.startswith(('__m_','__g_')):
            raise hints.syntax(Error(f"line {t.line}: expected identifier; name prefix '{t.value[:4]}' is reserved for generated symbols (column {t.column})"),"syntax.identifier",self.filename,t)
        return t.value
    def ty(self):
        start=self.i
        t=self.presence_payload()
        layers=0
        while self.at('?') or self.at('['):
            layers+=1
            if layers>64:raise Error('too many type suffixes (limit 64)')
            if self.at('?'):
                self.take('?')
                if presence.optional(t):raise Error('directly nested optional values are unsupported')
                t=presence.wrap(t)
            else:
                self.take('[');self.take(']');t=arrays.wrap(t)
        return hints.authored_type(t,self,start)
    def presence_payload(self):
        t=self.ident()
        if self.at('::'):self.take();t+='::'+self.ident()
        if t in ('vec','result','map','box'):
            self.take('<');elem=self.ty();key=None
            if t=='map' and self.at(','):
                self.take(',');key=elem;elem=self.ty()
            if self.at('>='):
                tok=self.tok();self.t[self.i]=Token('op','=',tok.line,tok.column)
            else:self.take('>')
            return int_map_codegen.parse(key,elem,Error) if key is not None else f'{t}<{elem}>'
        return t
    def program(self):
        uses=[]; fs=[]; records=[];self.use_tokens=[]
        while self.at('use'):
            self.take(); t=self.take()
            if t.kind!='str':raise hints.syntax(Error("use requires a quoted local module filename"),"syntax.import",self.filename,t)
            self.use_tokens.append(t)
            filename=hints.module_name(Error,self.filename,t)
            if self.at('as'):
                self.take();uses.append((filename,self.ident()))
            else:uses.append(filename)
            self.take(';')
        while self.at('extern'):
            self.take();lib=self.take()
            if lib.kind!='str':raise Error('extern requires a quoted approved library name')
            library=json.loads(lib.value)
            self.take('fn');name=self.ident();self.take('(');params=[]
            if not self.at(')'):
                while True:
                    pn=self.ident();self.take(':');pt=self.ty();params.append((pn,pt))
                    if not self.at(','):break
                    self.take(',')
            self.take(')');self.take('->');r=self.ty();self.take(';')
            if len({n for n,_ in params})!=len(params):raise Error('duplicate foreign parameter')
            if any(arrays.contains(t) for t in [r]+[v for _,v in params]):
                raise Error('arrays have no native ABI')
            if any(presence.contains(t) for t in [r]+[v for _,v in params]):
                raise Error('optional values have no native ABI')
            key=(library,name);sig=([t for _,t in params],r)
            if library=='local':key=(library,name,tuple(sig[0]),r)
            else:
                if key not in FOREIGN_ABI:raise Error('unsupported native binding '+library+'::'+name)
                if sig!=FOREIGN_ABI[key]:raise Error('foreign signature mismatch '+library+'::'+name)
            if name in self.foreign:raise Error('duplicate foreign declaration '+name)
            self.foreign[name]=key
        capture_declarations=getattr(self,'capture_declarations',False)
        while self.tok().kind!='eof':
            declaration_start=self.tok() if capture_declarations else None
            public=self.at('pub')
            if public:self.take()
            if self.at('enum'):
                self.take();name=self.ident();self.take('{');variants=[]
                while not self.at('}'):
                    v=self.ident();t=ENUM_VARIANT
                    if self.at('('):
                        self.take('(');t=payload_enums.mark(self.ty());self.take(')')
                    variants.append((v,t));self.take(';')
                self.take('}')
                if not variants:raise Error('enum requires at least one variant')
                records.append((name,variants))
                if public:self.exports.add(name)
                continue
            if self.at('record'):
                self.take();name=self.ident();params=[]
                if self.at('<'):
                    self.take('<')
                    while True:
                        params.append(self.ident())
                        if not self.at(','):break
                        self.take(',')
                    self.take('>')
                    if len(set(params))!=len(params):raise Error('duplicate generic record parameter '+name)
                self.take('{');members=[]
                while not self.at('}'):
                    field=self.ident();self.take(':');t=self.ty();self.take(';');members.append((field,t))
                self.take('}');records.append((name+('<'+','.join(params)+'>' if params else ''),members))
                if public:self.exports.add(name)
                continue
            fn_token=self.take('fn'); n=self.ident();type_params=[]
            if self.at('<'):
                self.take('<')
                while True:
                    param=self.ident()
                    if param in type_params:raise Error('duplicate type parameter '+param)
                    type_params.append(param)
                    if not self.at(','):break
                    self.take(',')
                self.take('>')
            self.take('(');params=[]
            if not self.at(')'):
                while True:
                    pn=self.ident();self.take(':');pt=self.ty();params.append((pn,pt))
                    if not self.at(','):break
                    self.take(',')
            self.take(')');self.take('->');r=self.ty();body=self.block()
            function=Located((n+('<'+','.join(type_params)+'>' if type_params else ''),params,r,body),self.filename,fn_token.line,fn_token.column)
            if capture_declarations:
                function.declaration_start=declaration_start;function.declaration_end=self.t[self.i-1]
            fs.append(function)
            if public:self.exports.add(n)
        return uses,records,fs
    def block(self):
        self.take('{');s=[]
        while not self.at('}'):s.append(self.stmt())
        self.take('}');return s
    def stmt(self):
        token=self.tok()
        return Located(self.statement(),self.filename,token.line,token.column)
    def statement(self):
        if self.at('for'):return parse_range(self)
        # Contextual statement: an existing defer(...) call is unchanged.
        if self.at('defer') and self.t[self.i+1].kind=='id':
            self.take();call=self.expr();self.take(';')
            if call[0]!='call':raise Error('defer requires a named void function call')
            return ('defer',call)
        if self.at('arena'):
            self.take();return ('arena',self.block())
        if self.at('let') or self.at('var'):
            k=self.take().value;n=self.ident();self.take(':');t=self.ty();self.take('=');e=self.expr();self.take(';');return ('def',k,n,t,e)
        if self.at('match'):
            self.take();e=self.expr();self.take('{');arms=[]
            while not self.at('}'):
                en=self.ident();self.take('::');v=self.ident()
                if self.at('::'):self.take();en+='::'+v;v=self.ident()
                if self.at('('):
                    self.take('(');v=[v,self.ident()];self.take(')')
                arms.append([en,v,self.block()])
            self.take('}')
            if not arms:raise Error('match requires at least one arm')
            return ('match',e,arms)
        if self.at('if'):
            self.take();e=self.expr();a=self.block();b=[]
            if self.at('else'):
                self.take()
                b=[self.stmt()] if self.at('if') else self.block()
            return ('if',e,a,b)
        if self.at('while'):
            self.take(); e=self.expr();return ('while',e,self.block())
        if self.at('return'):
            self.take();e=None if self.at(';') else self.expr();self.take(';');return ('return',e)
        if self.at('break') or self.at('continue'):
            k=self.take().value;self.take(';');return (k,)
        if self.tok().kind=='id' and self.t[self.i+1].value in ('=','.'):
            before=self.i;n=self.ident();fields=[]
            while self.at('.'):self.take();fields.append(self.ident())
            if self.at('='):
                self.take();e=self.expr();self.take(';');return ('set_field',n,fields,e) if fields else ('set',n,e)
            self.i=before
        e=self.expr();self.take(';');return ('expr',e)
    prec={'||':1,'&&':2,'==':3,'!=':3,'<':4,'>':4,'<=':4,'>=':4,'|':5,'^':6,'&':7,'<<':8,'>>':8,'+':9,'-':9,'*':10,'/':10,'%':10}
    def infix(self):
        # Shifts are recognized only in expression position, so adjacent
        # generic closing brackets (including nested types) remain tokens.
        t=self.tok()
        if t.value in ('<','>') and self.i+1<len(self.t):
            n=self.t[self.i+1]
            if n.value==t.value and n.line==t.line and n.column==t.column+1:
                return t.value*2
        return t.value
    def expr(self,minprec=0):
        t=self.take()
        if t.value=='-' and self.tok().kind=='num' and fw.suffix(self.tok().value):
            literal=self.take()
            try:l=fw.literal(literal.value,True,Error)
            except Error as exc:raise hints.syntax(Error(f"line {t.line}: {exc}"),"syntax.integer",self.filename,t) from exc
        elif t.value in ('!','-','~'):l=('un',t.value,self.expr(11))
        elif t.value=='(':l=self.expr();self.take(')')
        elif t.kind=='num':
            try:l=fw.literal(t.value,False,Error) if fw.suffix(t.value) else ('num',normalize_integer(t.value,Error))
            except Error as exc:raise hints.syntax(Error(f'line {t.line}: {exc}'),'syntax.integer',self.filename,t) from exc
        elif t.kind=='float32':
            try:l=fp32.literal(t.value[:-3],Error)
            except Error as exc:raise hints.syntax(Error(f'line {t.line}: {exc}'),'syntax.float',self.filename,t) from exc
        elif t.kind=='float':l=('float',t.value)
        elif t.kind=='str':l=('str',json.loads(t.value))
        elif t.value in ('true','false'):l=('bool',t.value)
        elif t.kind=='id':
            name=t.value
            if name.startswith(('__m_','__g_')) and not ((name in unicode_codegen.BUILTINS or name in fault_codegen.OPS or name in ('__g_gzip_open','__g_time_wall','__g_time_tick','__g_time_wait')) and self.at('(')):raise Error('reserved generated symbol prefix')
            if self.at('::') and self.t[self.i+1].value!='<':
                self.take();name+='::'+self.ident()
                if self.at('::') and self.t[self.i+1].value!='<':self.take();name+='::'+self.ident()
            if hints.enabled or '::' in name or self.at('('):name=hints.Name(name,self.filename,t,self.t[self.i-1])
            type_args=None
            if self.at('::'):
                self.take('::');self.take('<');type_args=[]
                while True:
                    type_args.append(self.ty())
                    if not self.at(','):break
                    self.take(',')
                self.take('>')
                if not self.at('('):raise Error('explicit type arguments require a function call')
            generic=None
            if type_args is None and t.value in ('vec_new','map_new','ok','err') and self.at('<'):
                self.take('<');generic=self.ty()
                if t.value=='map_new' and self.at(','):
                    self.take(',');key=generic;generic=self.ty();mt=int_map_codegen.parse(key,generic,Error)
                    if int_map_codegen.integer(mt):name=int_map_codegen.NAME
                self.take('>')
            elif type_args is None and (name in ('vec_filled','vec_reuse') or name in json_codec.OPS or name in presence.OPS or name in arrays.OPS or name in wire_vectors.OPS or name in box_codegen.OPS) and self.at('<'):
                # Only the complete intrinsic call form claims this identifier.
                # Type parsing can split >=, so restore tokens as well as cursor.
                before=self.i;tokens=self.t.copy()
                try:
                    self.take('<');candidate=self.ty();self.take('>')
                    if not self.at('('):raise Error('not an intrinsic call')
                    generic=candidate
                except Error:
                    self.i=before;self.t=tokens
            if self.at('('):
                self.take();a=[]
                if not self.at(')'):
                    while True:
                        a.append(self.expr())
                        if not self.at(','):break
                        self.take(',')
                self.take(')');l=('tcall',name,type_args,a) if type_args is not None else ('gcall',name,generic,a) if generic is not None else ('call',name,a)
            else:l=('name',name)
        else:raise hints.syntax(Error(f"line {t.line}: expected expression"),"syntax.expression",self.filename,t)
        while self.at('.') or self.at('?'):
            if self.at('?'):self.take();l=('try',l)
            else:self.take();l=('field',l,self.ident())
        while self.infix() in self.prec and self.prec[self.infix()]>=minprec:
            op=self.infix();token=self.take()
            if op in ('<<','>>'):self.take()
            if op in ('<','<=','>','>='):op=hints.Name(op,self.filename,token,token)
            r=self.expr(self.prec[op]+1);l=('bin',op,l,r)
        return l
def parse_file(path, read_source=None, parser_factory=None):
    try:
        parser=(parser_factory or Parser)(read_source(path) if read_source is not None else path.read_text(encoding='utf8'),path)
        return parser,parser.program()
    except Error as exc:
        if getattr(exc,'project_location',None):raise
        match=re.match(r'line (\d+): (.*)',str(exc))
        if match:raise Error(f'{path}:{match[1]}: {match[2]}') from exc
        raise Error(f'{path}: {exc}') from exc

def load(path,root,seen,stack,modules=None,foreign=None,read_source=None,parser_factory=None,initial=None):
    p=path.resolve()
    if not p.is_relative_to(root):raise Error("module escapes source root")
    if p in stack:raise Error("cyclic module import")
    if p in seen:return [],[]
    seen.add(p);stack.add(p);parser,(uses,records,fs)=initial if initial is not None else parse_file(p,read_source,parser_factory)
    if parser.foreign:
        if foreign is None:raise Error('extern requires ordinary build; incremental native bindings not supported')
        for name,key in parser.foreign.items():
            if name in foreign:raise Error('duplicate foreign declaration '+name)
            foreign[name]=key
    out=[];rec=[]
    for index,u in enumerate(uses):
        if not isinstance(u,str):raise Error('aliased module imports require ordinary build; cache mode supports flat imports only' if modules is not None else 'aliased module imports require aliased imports throughout project')
        if u.startswith('pkg:'):raise Error('named package import requires an explicit module alias')
        rr,ff=hints.imported(Error,p,parser.use_tokens[index],load,p.parent/u,root,seen,stack,modules,foreign,read_source,parser_factory);rec+=rr;out+=ff
    if modules is not None:
        if any(split_template(f[0])[1] for f in fs):raise Error('generic functions require monolithic build; incremental generics not qualified')
        modules.append((p.relative_to(root).as_posix(),[f[0] for f in fs]))
    stack.remove(p);return rec+records,out+fs
def load_project(path,root,foreign=None,read_source=None,*,parser_factory=None,portal_signatures=None,portal_intern=None,package_api=None,package_lock=None,observer=None):
    namespace_codegen.clear_patch_type(TYPES)
    byte_ring_codegen.clear_type(TYPES)
    gzip_encoder_codegen.clear_type(TYPES)

    portal_signatures=portal_signatures if portal_signatures is not None else {}
    initial=parse_file(path,read_source,parser_factory);_,(uses,_,_)=initial
    if observer is None and not any(isinstance(u,tuple) for u in uses):return load(path,root,set(),set(),foreign=foreign,read_source=read_source,parser_factory=parser_factory,initial=initial if path==path.resolve() else None)
    # Explicit module mode: each file has a separate internal symbol table.
    # Import paths are normalized under source root; the same file is compiled once.
    modules={};visiting=set();order=[];named_lock=package_lock
    def visit(p):
        nonlocal named_lock
        p=p.resolve()
        if not p.is_relative_to(root):raise Error('module escapes source root')
        if p in visiting:raise Error('cyclic module import')
        if p in modules:return p
        visiting.add(p)
        parser,(uses,records,fs)=initial if p==path else parse_file(p,read_source,parser_factory)
        names=[split_template(n)[0] for n,_ in records]+[split_template(n)[0] for n,_,_,_ in fs]+list(parser.foreign)
        if len(set(names))!=len(names):raise Error('duplicate module symbol')
        prefix='' if p==path else '__m_'+hashlib.sha256(str(p.relative_to(root)).encode()).hexdigest()[:24]+'_'
        local={n:prefix+n for n in names}
        if parser.foreign:
            if foreign is None:raise Error('extern bindings require explicit compiler foreign metadata')
            for name,key in parser.foreign.items():
                if local[name] in foreign:raise Error('duplicate foreign declaration '+name)
                foreign[local[name]]=key
        aliases={}
        for index,u in enumerate(uses):
            if not isinstance(u,tuple):raise Error('aliased module imports require aliases on every import')
            filename,alias=u
            if alias in aliases or alias in local or alias in TYPES or alias in BUILTINS:raise Error('duplicate/reserved module alias '+alias)
            if filename.startswith('pkg:'):
                # Lazy import avoids packages importing compiler Parser at startup.
                if package_api is None:
                    import packages
                else:packages=package_api
                try:
                    if named_lock is None:named_lock=packages.verify(root)
                    target=packages.named_import(root,p,filename,named_lock)
                except packages.PackageError as exc:raise Error(str(exc)) from exc
                aliases[alias]=visit(target)
            else:aliases[alias]=hints.imported(Error,p,parser.use_tokens[index],visit,p.parent/filename)
        modules[p]=(records,fs,local,aliases,parser.exports)
        order.append(p);visiting.remove(p);return p
    visit(path)
    combined_records=[];combined_fs=[]
    for p in order:
        records,fs,local,aliases,exports=modules[p]
        def resolve(n,visible=(),origin=None):
            if '::' in n:
                alias,symbol=n.split('::',1)
                if alias not in aliases or symbol not in modules[aliases[alias]][4]:
                    raise hints.import_error(Error,n,aliases,modules,origin)
                return modules[aliases[alias]][2][symbol]
            if n in local:return local[n]
            if n in fault_codegen.OPS or n in BUILTINS or n in TYPES or n==namespace_codegen.PATCH_RESULT or n==byte_ring_codegen.TYPE or n==gzip_encoder_codegen.TYPE or n in ('vec_new','map_new','map_store','map_add','map_find','map_erase','map_keys','map_length','map_accumulate','ok','err','push','get','try_get','set','length','same_vec','is_ok','value','error','parallel_map','parallel_read_map','parallel_try_map'):return n
            raise hints.unresolved(Error('unknown local module symbol '+n),'name.symbol',n,(*visible,*local,*BUILTINS))
        def enum_part(owner,variant):
            if '::' in owner:
                alias,name=owner.split('::',1)
                target=resolve(owner)
                declarations=modules[aliases[alias]][0]
            else:
                name=owner;target=local.get(name)
                declarations=records
            variants=next((m for n,m in declarations if n==name and enum_decl(m)),None)
            if target is None or variants is None:raise Error('not an enum '+owner)
            if payload_enums.variant(variant) not in dict(variants):raise Error('unknown enum variant '+owner+'::'+variant)
            return target
        def enum_reference(n):
            owner,variant=n.rsplit('::',1)
            if '::' in owner or any(x==owner and enum_decl(m) for x,m in records):
                return enum_part(owner,variant)+'::'+variant
            return None
        type_params=()
        def ty(t,origin=None):
            if origin is None:origin=t
            if arrays.is_array(t):return arrays.wrap(ty(arrays.inner(t),origin))
            if presence.optional(t):return presence.wrap(ty(presence.inner(t),origin))
            if t in type_params:return t
            if t in portal_signatures:
                args,r=portal_signatures[t]
                return portal_intern([ty(x,origin) for x in args],ty(r,origin))
            if t.startswith('box<') and 'box' not in local:return 'box<'+ty(t[4:-1],origin)+'>'
            if t.startswith('vec<'):return 'vec<'+ty(t[4:-1],origin)+'>'
            if t.startswith('map<'):return 'map<'+ty(t[4:-1],origin)+'>'
            if int_map_codegen.integer(t):return int_map_codegen.typed(ty(int_map_codegen.value(t),origin))
            if t.startswith('result<'):return 'result<'+ty(t[7:-1],origin)+'>'
            if '<' in t:
                n,args=split_type_app(t)
                return type_app(resolve(n,origin=origin),[ty(x,origin) for x in args])
            return resolve(t,origin=origin)
        if foreign is not None:
            for declared in local.values():
                key=foreign.get(declared)
                if key and key[0]=='local':
                    args,r=key[2:4]
                    # Native struct tags retain the declaration's original local
                    # names; language record layouts resolve to module identities.
                    foreign[declared]=(key[0],key[1],tuple(ty(t) for t in args),ty(r),args,r)
        def public_type(t):
            if arrays.is_array(t):return public_type(arrays.inner(t))
            if presence.optional(t):return public_type(presence.inner(t))
            if t in type_params:return
            if t in portal_signatures:
                args,r=portal_signatures[t]
                for x in (*args,r):public_type(x)
                return
            if t.startswith('box<') and 'box' not in local:return public_type(t[4:-1])
            if t.startswith('vec<'):return public_type(t[4:-1])
            if t.startswith('map<'):return public_type(t[4:-1])
            if int_map_codegen.integer(t):return public_type(int_map_codegen.value(t))
            if t.startswith('result<'):return public_type(t[7:-1])
            if '<' in t:
                n,args=split_type_app(t)
                public_type(n)
                for x in args:public_type(x)
                return
            if t in local and t not in exports:raise Error('public signature exposes private module type '+t)
        def expr(e,bound):
            if e is None:return None
            k=e[0]
            if k=='pc_lambda':
                _,captures,params,r,sig,body=e
                # Resolve lexical names without capturing them implicitly. Lower
                # independently checks whether each outer binding was listed.
                names=bound|set(captures)|{n for n,_ in params}
                return carry(e,(k,captures,[(n,ty(t)) for n,t in params],ty(r),ty(sig),block(body,names)))
            if k=='call':
                n,a=e[1:]
                enum=enum_reference(n) if '::' in n else None
                if enum is not None:return (k,enum,[expr(x,bound) for x in a])
                target=n if n in bound else vector_edits.resolve(n,local) or numeric_codegen.resolve(n,local) or parts_codegen.resolve(n,local) or edit_codegen.resolve(n,local) or position_codegen.resolve(n,local) or math_codegen.resolve(n,local) or communicate.resolve(n,local) or affected.resolve(n,local) or environment_codegen.resolve(n,local) or entropy_codegen.resolve(n,local) or namespace_codegen.resolve(n,local) or byte_codec_codegen.resolve(n,local) or buffer_patch_codegen.resolve(n,local) or stage_position_codegen.resolve(n,local) or byte_ring_codegen.resolve(n,local) or gzip_encoder_codegen.resolve(n,local) or buffer_stdout_codegen.resolve(n,local) or float_wire_codegen.resolve(n,local) or map_codegen.resolve(n,local) or resolve(n,bound)
                if observer is not None:
                    if n not in bound:observer.site(p,function,n,target)
                    elif hasattr(observer,'local_site'):observer.local_site(p,function,n)
                return (k,hints.resolved_call(n,target),[expr(x,bound) for x in a])
            if k=='tcall':
                target=resolve(e[1])
                if observer is not None:observer.site(p,function,e[1],target)
                return (k,target,[ty(t) for t in e[2]],[expr(x,bound) for x in e[3]])
            if k=='gcall':return (k,e[1],ty(e[2]),[expr(x,bound) for x in e[3]])
            if k=='field':return (k,expr(e[1],bound),e[2])
            if k=='try':return (k,expr(e[1],bound))
            if k=='un':return (k,e[1],expr(e[2],bound))
            if k=='bin':return (k,e[1],expr(e[2],bound),expr(e[3],bound))
            if k=='name':
                n=e[1]
                if n in bound:return e
                enum=enum_reference(n) if '::' in n else None
                target=enum if enum is not None else resolve(n,bound)
                if observer is not None and enum is None and hasattr(observer,'reference'):observer.reference(p,function,n,target)
                return (k,target)
            return e
        def block(ss,bound):
            bound=set(bound);out=[]
            for s in ss:
                k=s[0]
                try:
                    if k=='def':
                        q=(k,s[1],s[2],ty(s[3]),expr(s[4],bound))
                        bound.add(s[2])
                    elif k=='set':q=(k,s[1],expr(s[2],bound))
                    elif k=='set_field':q=(k,s[1],s[2],expr(s[3],bound))
                    elif k=='arena':q=(k,block(s[1],bound))
                    elif k=='if':q=(k,expr(s[1],bound),block(s[2],bound),block(s[3],bound))
                    elif k=='match':q=(k,expr(s[1],bound),[[enum_part(en,v),v,block(b,bound|payload_enums.bindings(v))] for en,v,b in s[2]])
                    elif k=='while':q=(k,expr(s[1],bound),block(s[2],bound))
                    elif k in ('return','expr','defer'):q=(k,expr(s[1],bound))
                    else:q=s
                    out.append(carry(s,q))
                except Error as exc:
                    where=diagnostic_label(s)
                    if where and not getattr(exc,'located',False):
                        error=Error(f'{where}: {exc}');error.located=True;error.assist_anchor=s;raise error from exc
                    raise
            return out
        for n,m in records:
            if enum_decl(m):
                fields=[]
                for v,t in m:
                    if payload_enums.is_payload(t):
                        t=payload_enums.unmark(t)
                        if n in exports:public_type(t)
                        t=payload_enums.mark(ty(t))
                    fields.append((v,t))
                combined_records.append((local[n],fields));continue
            n,type_params=split_template(n)
            if any(t in local or t in aliases or t in TYPES or t in ('vec','result','map') for t in type_params):raise Error('record type parameter shadows module symbol')
            if n in exports:
                for _,t in m:public_type(t)
            combined_records.append((local[n]+('<'+','.join(type_params)+'>' if type_params else ''),[(f,ty(t)) for f,t in m]))
        if observer is not None:
            # Register all definitions before observing recursive or forward calls.
            for fn in fs:observer.define(p,local[split_template(fn[0])[0]],fn)
        for function in fs:
            n,params,r,b=function
            n,type_params=split_template(n)
            if any(t in local or t in aliases or t in TYPES or t in ('vec','result') for t in type_params):raise Error('type parameter shadows module symbol')
            if n in exports:
                for _,t in params:public_type(t)
                public_type(r)
            combined_fs.append(carry(function,(local[n]+('<'+','.join(type_params)+'>' if type_params else ''),[(v,ty(t)) for v,t in params],ty(r),block(b,{v for v,_ in params}))))
    return combined_records,combined_fs

class Emit:
    """Static types + ordered expression lowering to standard C11.
    Every effectful nested expression executes exactly once in source order.
    """
    def __init__(self,program,foreign=None,debug=False,policy_module=False,diagnostics=False,opaque_resources=None):
        self.opaque_resources=opaque_resources or {}
        self.policy_module=policy_module;self.policy_used=False;self.sqlite_used=False
        self.portal_callables=any(n.startswith("__pc_sig_") for n,_ in program[0])
        self.portal_frozen=TYPES.get("frozen_i64")=="PCFrozenI64 *"
        self.debug=debug;self.diagnostics=diagnostics
        foreign=foreign or {}
        if any(k[0]=='curl' for k in foreign.values()) and (any(k[0]=='local' for k in foreign.values()) or getattr(self,'opaque_resources',None)):
            raise Error('HTTP client cannot mix with local or retained native bindings')
        self.box_plan=None
        box_active=box_codegen.active(program)
        if box_active:
            if TYPES.get('__pc_env')!='PCNode *':raise Error('typed boxes require the local typed or graph-v1 frontend')
            box_codegen.precheck(program,Error,native=bool(foreign or policy_module or self.opaque_resources))
        namespace_codegen.clear_patch_type(TYPES)
        byte_ring_codegen.clear_type(TYPES)
        gzip_encoder_codegen.clear_type(TYPES)

        (records,fs),self.generic_labels=specialize(program,TYPES,{**BUILTINS,**{n:(ffi_local.signature(key) if key[0]=='local' else FOREIGN_ABI[key]) for n,key in foreign.items()}},Error)
        records=presence.materialize(records,fs,Error)
        self.payload_record_types=payload_enums.record_payload_types(records)
        if box_active:
            self.box_plan=box_codegen.Plan((records,fs),Error)
            self.box_plan.register(TYPES)
            records=self.box_plan.ordered(records)
        else:records=payload_enums.declaration_order(records,Error)
        self.array_ops=set()
        self.erased_maps=set()
        self.share_values=False
        self.time_used=False
        self.gzip_used=False
        self.stage_used=False
        self.fs=fs;self.sig=dict(BUILTINS);self.scope=[];self.loop=0;self.loop_regions=[];self.arenas=[];self.counter=0;self.region=0;self.records={'TxnData':{'missing':'bool','data':'str','handle':'file_txn'},'CsvRow':{'done':'bool','fields':'vec_str'},'DirectoryListing':{'names':'vec_str','kinds':'vec_i64','sizes':'vec_i64'},'FileMetadata':{'kind':'i64','size':'i64'},'ProcessResult':{'exit_code':'i64','signal':'i64','timed_out':'bool','output_limited':'bool','stdout':'str','stderr':'str'}};self.native_records={'TxnData','CsvRow','DirectoryListing','FileMetadata','ProcessResult'};self.process_used=False;self.directory_used=False;self.stdin_used=False;self.csv_used=False;self.jdoc_used=False;self.service_used=False;self.vecs=set();self.vec_fills=set();self.maps=set();self.results=set();self.parallel={};self.scoped={};self.task_used=False;self.regular_read_used=False;self.record_read_used=False;self.binary_write_used=False;self.unicode_used=set();self.json_ops=set();self.function_bodies={n:b for n,p,r,b in fs}
        namespace_codegen.activate_patch_type(self,records,fs,foreign,TYPES,Error)
        byte_ring_codegen.activate(records,fs,foreign,TYPES,Error,self.opaque_resources)
        gzip_encoder_codegen.activate(records,fs,foreign,TYPES,Error,self.opaque_resources)
        self.foreign=foreign
        self.enums={};self.enum_values={};self.payload_enums={};self.payload_constructors={}
        for n,key in self.foreign.items():
            if n in self.sig or n in TYPES:raise Error('foreign declaration collides with an existing symbol '+n)
            self.sig[n]=ffi_local.signature(key) if key[0]=='local' else FOREIGN_ABI[key]
        for n,m in records:
            if n in TYPES or n in self.sig or n in ('vec','result','map','vec_new','map_new','map_store','map_add','map_find','map_erase','map_keys','map_length','map_accumulate','push','get','try_get','set','length','same_vec','ok','err','is_ok','value','error','parallel_map','parallel_read_map','parallel_try_map') or not m:raise Error("invalid record name/empty record")
            if enum_decl(m):
                if len(m)>4096 or len({x for x,_ in m})!=len(m):raise Error('duplicate enum variant or too many variants')
                self.enums[n]=tuple(v for v,_ in m);TYPES[n]='Enum_'+n
                if any(payload_enums.is_payload(t) for _,t in m):
                    self.payload_enums[n]={v:payload_enums.unmark(t) if payload_enums.is_payload(t) else None for v,t in m}
                    for v,t in self.payload_enums[n].items():
                        if t is not None:self.payload_constructors[n+'::'+v]=(n,v,t)
                        else:self.enum_values[n+'::'+v]=(n,enum_symbol(n,v))
                else:
                    for v in self.enums[n]:self.enum_values[n+'::'+v]=(n,enum_symbol(n,v))
                continue
            if len({x for x,_ in m})!=len(m):raise Error("duplicate record field")
            for _,t in m:
                if t in self.native_records or t not in TYPES or t not in ('u8','u16','u32','u64','i8','i16','i32','i64','f32','f64','bool','str','__pc_env') and not (self.portal_frozen and t=='frozen_i64') and t not in self.records and t not in self.enums and not (self.box_plan and self.box_plan.direct(t)):raise Error("record field must be a scalar or earlier record/enum")
            self.records[n]=dict(m);TYPES[n]='R_'+n
            self.sig[n]=([t for _,t in m],n)
        payload_enums.validate(self,Error)
        payload_enums.validate_record_fields(self,Error)
        self.local_foreign={n:k for n,k in foreign.items() if k[0]=='local'}
        for n,k in self.local_foreign.items():
            args,r=self.sig[n]
            if 'result<void>' in args+[r]:raise Error('result<void> has no native FFI ABI')
            if any(int_map_codegen.integer(t) for t in args+[r]):raise Error('native integer-key maps have no local C ABI')
            for t in args:self.typecheck(t,False)
            self.typecheck(r,False)
            def has_enum(t):
                if t in self.enums:return True
                if t.startswith('result<'):return has_enum(t[7:-1])
                if t in self.records:return any(has_enum(v) for v in self.records[t].values())
                return False
            if any(has_enum(t) for t in args+[r]):raise Error('enum values are not supported in native FFI signatures')
            self.native_wrapper(k,n)
        for function in fs:
            n,p,r,b=function
            if n in self.sig or n in self.enums:raise Error(f"duplicate/reserved function {n}")
            try:
                for _,t in p:self.typecheck(t,False)
                self.typecheck(r,True)
            except Error as exc:
                detail=str(exc)
                where=diagnostic_label(function) if self.diagnostics and not self.debug else None
                if n in self.generic_labels:
                    detail=f'{self.generic_labels[n]}: {detail}'
                    if where:detail=f'{where}: {detail}'
                    raise Error(detail) from exc
                if where:raise Error(f'{where}: {detail}') from exc
                raise
            if n in ('vec_new','map_new','map_store','map_add','map_find','map_erase','map_keys','map_length','map_accumulate','push','get','try_get','set','length','same_vec','ok','err','is_ok','value','error','parallel_map','parallel_read_map','parallel_try_map'):raise Error("reserved generic collection function")
            if len({x for x,_ in p})!=len(p):raise Error("duplicate parameter")
            self.sig[n]=([t for _,t in p],r)
        if policy_module:
            if self.foreign or 'main' in self.function_bodies or self.sig.get('policy')!=(['i64','i64','i64'],'i64') or 'policy' not in self.function_bodies:raise Error('policy module requires fn policy(i64,i64,i64)->i64 (no main or native bindings)')
            for name in self.function_bodies:self.check_worker(name)
        elif self.sig.get('main')!=([],'i64'):raise Error("expected fn main() -> i64")
    def scalar_vector_result(self,t):
        return t.startswith('vec<') and t.endswith('>') and (t[4:-1] in ('i64','f64','bool','str','f32',*fw.WIDTHS) or (t[4:-1] in self.enums and t[4:-1] not in self.payload_enums))
    def batch_plain(self,t):
        if t in self.payload_enums:return False
        if presence.optional(t) or arrays.is_array(t):return False
        if t in ('u8','u16','u32','u64','i8','i16','i32','i64','f32','f64','bool','str') or t in self.enums:return True
        return t in self.records and t not in self.native_records and all(self.batch_plain(x) for x in self.records[t].values())
    def batch_result(self,t):
        return t.startswith('vec<') and t.endswith('>') and (t[4:-1] in self.payload_enums or (t[4:-1] in self.records and self.batch_plain(t[4:-1])))
    def typecheck(self,t,void=True):
        if self.box_plan:
            self.box_plan.guard(t)
            if self.box_plan.direct(t):return t
            if self.box_plan.vector(t):return self.box_plan.register_vector(t,TYPES)
            if self.box_plan.map(t):
                self.typecheck('vec<i64>' if int_map_codegen.integer(t) else 'vec<str>',False)
                return self.box_plan.register_map(t,TYPES)
            if self.box_plan.checked_result(t):
                payload=t[7:-1]
                self.typecheck(payload,False)
                self.results.add(payload);TYPES[t]=self.box_plan.result_name(t)
                return t
        payload_enums.check_type(self,t,Error)
        if fp32.contains(t,self.records):self.f32_used=True
        if t in ('staged_writer','result<staged_writer>'):self.stage_used=True
        if t in ('ProcessResult','result<ProcessResult>'):self.process_used=True
        if 'FilePatchReceipt' in self.native_records and t in ('FilePatchReceipt','result<FilePatchReceipt>'):self.namespace_used=True;self.namespace_patch_used=True
        if t in ('stdin_reader','result<stdin_reader>'):self.stdin_used=True
        if t in ('DirectoryListing','FileMetadata','result<DirectoryListing>','result<FileMetadata>'):self.directory_used=True
        if t in ('CsvRow','result<CsvRow>'):self.csv_used=True
        if t in ('json_doc','result<json_doc>'):self.jdoc_used=True
        if t=='policy' or t=='result<policy>':self.policy_used=True
        if t in ('database','statement','result<database>','result<statement>'):self.sqlite_used=True
        if t.startswith('vec<') and t.endswith('>'):
            e=t[4:-1]
            if e in self.native_records or e not in ('u8','u16','u32','u64','i8','i16','i32','i64','f32','f64','bool','str') and not (self.portal_frozen and e=='frozen_i64') and e not in self.records and e not in self.enums:raise Error("vector element type is not currently supported")
            self.vecs.add(e);TYPES[t]='GVec_'+e+' *'
        if int_map_codegen.integer(t):
            if self.policy_module:raise Error('native integer-key maps unavailable in live policy modules')
            e=int_map_codegen.value(t)
            if e not in self.payload_enums and not self.immutable_value(e):raise Error('map value must be plain scalar/string/record')
            if not hasattr(self,'intmaps'):self.intmaps=set();self.erased_intmaps=set()
            self.intmaps.add(e);TYPES[t]='GIntMap_'+e+' *'
            self.typecheck('vec<i64>',False)
        if t.startswith('map<') and t.endswith('>'):
            e=t[4:-1]
            if e not in self.payload_enums and not self.immutable_value(e):raise Error("map value must be plain scalar/string/record")
            self.maps.add(e);TYPES[t]='GMap_'+e+' *'
            self.typecheck('vec<str>',False)
        if t.startswith('result<') and t.endswith('>'):
            e=t[7:-1]
            shape=map_storage.owned_shape(e)
            if shape:
                if not self.batch_plain(shape[0]):raise Error('owned map result requires plain scalar/string or nominal plain-data record values')
                self.typecheck(e,False);self.results.add(e);TYPES[t]=shape[4];return t
            if e.startswith('vec<') and fw.has_width(e,self.records) and not self.scalar_vector_result(e) and not self.batch_result(e):raise Error('prototype excludes fixed-width vector ownership results')
            if self.scalar_vector_result(e):
                self.typecheck(e,False);self.results.add(e);TYPES[t]='LTPrimitiveVectorResult_'+e[4:-1];return t
            if self.batch_result(e) or (self.portal_frozen and e.startswith('vec<') and e.endswith('>')):
                item=e[4:-1]
                if item not in self.payload_enums and (item not in self.records or item in self.native_records or not self.plain_owned_record(item)):
                    raise Error("owned vector result requires nominal plain-data record elements")
                self.typecheck(e,False)
                self.results.add(e);TYPES[t]='Result___pc_vec_'+item
                return t
            if e not in ('void','u8','u16','u32','u64','i8','i16','i32','i64','f32','f64','bool','str','reader','stdin_reader','writer','staged_writer','policy','database','statement','http_server','http_request','http_response','json_doc') and not (self.portal_frozen and e=='frozen_i64') and e not in self.records and e not in self.enums and e not in self.opaque_resources and not (e==byte_ring_codegen.TYPE and TYPES.get(e)==byte_ring_codegen.CTYPE) and not (e==gzip_encoder_codegen.TYPE and TYPES.get(e)==gzip_encoder_codegen.CTYPE):raise Error("result payload type is not currently supported")
            self.results.add(e);TYPES[t]='Result_'+e
        if t not in TYPES or (not void and t=='void'):raise Error(f"unknown/invalid type {t}")
        return t
    def reference(self,t):
        if t in self.payload_enums:return any(self.reference(x) for x in self.payload_enums[t].values() if x is not None)
        if t in ('u8','u16','u32','u64','i8','i16','i32','i64','f32','f64','bool','void') or t in self.enums:return False
        if t in self.records:return any(self.reference(x) for x in self.records[t].values())
        if t.startswith('result<'):return True
        return True
    def immutable_value(self,t):
        if t in self.payload_enums:return False
        return t in ('u8','u16','u32','u64','i8','i16','i32','i64','f32','f64','bool','str','__pc_env') or (self.portal_frozen and t=='frozen_i64') or t in self.enums or (t in self.records and t not in self.native_records and all(self.immutable_value(x) for x in self.records[t].values()))
    def plain_owned_record(self,t):
        if t in self.payload_enums:return False
        if t in ('u8','u16','u32','u64','i8','i16','i32','i64','f32','f64','bool','str') or t in self.enums:return True
        return t in self.records and t not in self.native_records and all(self.plain_owned_record(x) for x in self.records[t].values())
    def check_worker(self,name,read=False,scoped=False):
        if self.box_plan:raise Error('typed box profile excludes named worker dispatch')
        # No callbacks, globals, or first-class function values exist. All reachable
        # native calls are constrained to this audited local-only primitive set.
        safe={*byte_codec_codegen.OPS,*byte_codec_codegen.QUALIFIED,buffer_patch_codegen.NAME,buffer_patch_codegen.QUALIFIED,*fw.SIGNATURES,*fp32.SIGNATURES,'__g_fault_number','__g_fault_tag',*unicode_codegen.BUILTINS,'read_u8','read_u16_le','read_u16_be','read_u32_le','read_u32_be','read_i64_le','read_i64_be','read_u64_le','read_u64_be','len','byte','slice','eq','cmp','find_byte','concat','vec_i64','vec_str','push_i64','push_str','get_i64','get_str','set_i64','len_i64','len_str','sort_str','map_str_i64','map_put','map_get','buffer_new','buffer_append','buffer_clear','buffer_integer','buffer_write_int','buffer_write_u64','buffer_value','buffer_take','buffer_byte','valid_utf8','parse_i64','i64_text','parse_f64','i64_to_f64','f64_to_i64','try_i64_add','try_i64_sub','try_i64_mul','try_i64_div','try_i64_mod','try_i64_neg','try_f64_add','try_f64_sub','try_f64_mul','try_f64_div','f64_text','f64_signbit','is_ok','value','error','push','get','set','length','same_vec','map_store','map_add','map_find','map_erase','map_keys','map_length','map_accumulate','csv_encode','jdoc_first','jdoc_next','jdoc_name','jdoc_parse','jdoc_new','jdoc_kind','jdoc_text','jdoc_size','jdoc_at','jdoc_key','jdoc_get','jdoc_set','jdoc_add','jdoc_remove','jdoc_serialize'}
        if read:safe.update(('open_input','read_at','__m_intrinsic_open_input','__m_intrinsic_read_at','buffer_read_at','__m_intrinsic_buffer_read_at','__g_fault_load','try_open_regular','read_chunk','reader_close','csv_read'))
        if scoped:safe.add('task_cancelled')
        seen=set()
        def visit_fn(n):
            if n in seen:return
            seen.add(n)
            if payload_enums.worker_uses(self,n):raise Error('payload enum unavailable in named worker')
            def walk(node):
                if not isinstance(node,(tuple,list)):return
                if isinstance(node,tuple) and len(node)>=2 and node[0]=='gcall' and node[1] in wire_vectors.OPS:raise Error(f'parallel worker {name}: forbidden effect {node[1]}')
                if isinstance(node,tuple) and node and node[:2]==('gcall',int_map_codegen.NAME):raise Error(f'parallel worker {name}: forbidden effect map_new<i64,V>')
                if isinstance(node,tuple) and node and node[0]=='defer':raise Error('defer unavailable in named worker or policy')
                if isinstance(node,tuple) and node and node[0]=='call':
                    target=node[1]
                    if target=='map_accumulate':
                        a=node[2]
                        if len(a)!=5 or a[4][0]!='name' or a[4][1] not in self.function_bodies:raise Error('map_accumulate requires named callback')
                        visit_fn(a[4][1])
                    if target in self.function_bodies:visit_fn(target)
                    elif target not in safe and (target not in self.records or target in self.native_records):raise Error(f'parallel worker {name}: forbidden effect {target}')
                for x in node:walk(x)
            walk(self.function_bodies[n])
        visit_fn(name)
    def fieldtype(self,t,n):
        if t not in self.records or n not in self.records[t]:raise Error(f"unknown field {t}.{n}")
        return self.records[t][n]
    def fresh(self):
        self.counter+=1;return f't_{self.counter}'
    def need(self,got,want):
        if got!=want and (presence.contains(got) or presence.contains(want) or arrays.contains(got) or arrays.contains(want)):
            presence.need(got,want,'optional value',Error)
        if got!=want and (int_map_codegen.integer(got) or int_map_codegen.integer(want)):
            g,w=presence.readable(got),presence.readable(want);raise hints.note(Error(f'expected {w}, got {g}'),"type.mismatch",expected=w,actual=g)
        if got!=want:raise hints.note(Error(f"expected {want}, got {got}"),"type.mismatch",expected=want,actual=got)
    def lookup(self,n):
        for s in reversed(self.scope):
            if n in s:return s[n]
        raise hints.unresolved(Error(f"unknown local {n}"),"name.local",n,(x for scope in self.scope for x in scope))
    def materialize(self,typed):
        t,c,pre=typed
        if t=='void':raise Error("void value")
        v=self.fresh()
        return t,v,pre+[f'{TYPES[t]} {v} = {c};']
    def expr(self,e):
        k=e[0]
        if k=='num':
            n=int(e[1])
            if n>2**63-1:raise Error("i64 literal overflow")
            return 'i64',f'INT64_C({n})',[]
        if k=='float':
            n=float(e[1])
            if not math.isfinite(n):raise Error('f64 literal must be finite')
            return 'f64',n.hex(),[]
        if k=='str':
            b=e[1].encode('utf8');ss=''.join('\\%03o'%c for c in b)
            return 'str',f'lt_s("{ss}",{len(b)})',[]
        if k=='bool':return 'bool',e[1],[]
        if k=='name':
            if e[1] in self.enum_values:
                t,v=self.enum_values[e[1]]
                if t in self.payload_enums:return t,f'(({TYPES[t]}){{.tag={v}}})',[]
                return t,v,[]
            if '::' in e[1]:raise Error('unknown enum variant '+e[1])
            t,_,v,_=self.lookup(e[1]);return t,v,[]
        if k=='field':
            t,c,p=self.materialize(self.expr(e[1]));f=e[2]
            return self.fieldtype(t,f),f'({c}).m_{f}',p
        if k=='try':
            t,v,pre=self.materialize(self.expr(e[1]))
            if not t.startswith('result<'):raise Error('? requires result<T>')
            if not self.ret.startswith('result<'):raise Error('? requires enclosing function to return result<T>')
            self.typecheck(self.ret,False);error=v+'.error'
            pre.append(f'if(!{v}.ok){{')
            if self.arenas:
                saved=self.fresh();pre.append(f'S {saved}=lt_copy_in({self.arenas[0]}.parent,{error});');error=saved
                pre+=self.scope_unwind(0)
            elif self.has_defer():
                saved=self.fresh();pre.append(f'S {saved}={error};');error=saved
                pre+=self.scope_unwind(0)
            pre+=list(reversed(self.deferred_calls))
            carry=f',.code={v}.code' if self.faults else ''
            pre += [f'return ({TYPES[self.ret]}){{.ok=false,.error={error}{carry}}};','}']
            if t=='result<void>':return 'void','(void)0',pre
            return t[7:-1],v+'.value',pre
        if k=='gcall':
            n,e,a=e[1:]
            if n in box_codegen.OPS:
                if not self.box_plan:raise Error('typed boxes require the local typed or graph-v1 frontend')
                return self.box_plan.lower(self,n,e,a,TYPES,Error)
            if n in wire_vectors.OPS:return wire_vectors.lower(self,n,e,a,TYPES,Error)
            if n in arrays.OPS:return arrays.lower(self,n,e,a,TYPES,Error)
            if n in presence.OPS:return presence.lower(self,n,e,a,TYPES,Error)
            if n in json_codec.OPS:return json_codec.lower(self,n,e,a,Error)
            if n=='vec_new':
                t='vec<'+e+'>';self.typecheck(t,False)
                if a:raise Error("vec_new<T>() takes no arguments")
                if self.box_plan and self.box_plan.vector(t):return t,self.box_plan.vector_func(t,'new')+'()',[]
                return t,f'lt_vec_new_{e}()',[]
            if n=='vec_reuse':
                t='vec<'+e+'>';self.typecheck(t,False)
                if a:raise Error('vec_reuse<T>() takes no arguments')
                plain=getattr(self,'plain_owned_record',self.immutable_value)
                if not plain(e) or not reuse_codegen.leaves(self.records,e):
                    raise Error('vec_reuse requires str or plain records with string fields')
                return t,f'lt_vec_reuse_{e}()',[]
            if n=='vec_filled':
                if not self.scalar_vector_result('vec<'+e+'>'):raise Error('vec_filled<T> requires a scalar or nominal enum element type')
                if len(a)!=2:raise Error('vec_filled<T>(count,value) takes two arguments')
                t='result<vec<'+e+'>>';self.typecheck(t,False);self.vec_fills.add(e)
                nt,nc,np=self.materialize(self.expr(a[0]));self.need(nt,'i64')
                xt,xc,xp=self.materialize(self.expr(a[1]));self.need(xt,e)
                return t,f'lt_vec_filled_{e}({nc},{xc})',np+xp
            if n==int_map_codegen.NAME:
                t=int_map_codegen.typed(e);self.typecheck(t,False)
                if a:raise Error('map_new<K,V>() takes no arguments')
                if self.box_plan and self.box_plan.map(t):return t,self.box_plan.map_func(t,'new')+'()',[]
                return t,f'lt_gimap_new_{e}()',[]
            if n=='map_new':
                t='map<'+e+'>';self.typecheck(t,False)
                if a:raise Error('map_new<T>() takes no arguments')
                if self.box_plan and self.box_plan.map(t):return t,self.box_plan.map_func(t,'new')+'()',[]
                return t,f'lt_gmap_new_{e}()',[]
            t='result<'+e+'>';self.typecheck(t,False)
            if n=='ok' and e=='void':
                if a:raise Error('ok<void>() takes no arguments')
                return t,f'(({TYPES[t]}){{.ok=true}})',[]
            if len(a)!=1:raise Error("result constructor takes one argument")
            at,ac,pre=self.materialize(self.expr(a[0]));self.need(at,e if n=='ok' else 'str')
            field='value' if n=='ok' else 'error'
            return t,f'(({TYPES[t]}){{.ok={str(n=="ok").lower()},.{field}={ac}}})',pre
        if k=='call':
            n,a=e[1:]
            if n in self.payload_constructors:return payload_enums.construct(self,n,a,TYPES,Error,enum_symbol)
            if n in float_wire_codegen.QUALIFIED or (n in float_wire_codegen.SIGNATURES and n not in self.sig):return float_wire_codegen.lower(self,n,a,TYPES,Error)
            if n in fp32.SIGNATURES:
                self.f32_used=True
                return fp32.lower_call(self,n,a,TYPES,Error)
            if n in fw.SIGNATURES:
                self.width_used=True
                return fw.lower_call(self,n,a,TYPES,Error)
            if n in ('policy_open','policy_reload','policy_eval','policy_generation'):self.policy_used=True
            if n=='task_cancelled':self.task_used=True
            if n=='freeze_i64' and n in BUILTINS:
                if len(a)!=1:raise Error('freeze_i64: wrong argument count')
                t,v,pre=self.materialize(self.expr(a[0]));self.need(t,'vec<i64>')
                return 'frozen_i64',f'pc_frozen_new(lt_region,{v}->p,{v}->n)',pre
            if n=='parallel_try_map':
                if len(a)==6:return task_codegen.shared(self,a,Error)
                if len(a)!=5 or a[1][0]!='name':raise Error('parallel_try_map requires (input vector, named callback, workers, timeout_ms, output vector)')
                vt,vc,pre=self.materialize(self.expr(a[0]))
                if not vt.startswith('vec<'):raise Error('parallel_try_map input must be typed vector')
                e=vt[4:-1];cb=a[1][1]
                if not self.immutable_value(e):raise Error('task input must be immutable value')
                if cb not in self.function_bodies or self.sig[cb][0]!=[e] or not self.sig[cb][1].startswith('result<'):raise Error('task callback must return typed result')
                rt=self.sig[cb][1];r=rt[7:-1]
                task_codegen.validate_width_workers(self,(e,r),Error)
                if self.reference(r) and not (self.plain_owned_record(r) and self.plain_owned_record(e)):
                    raise Error('task result payload must be non-reference scalar/POD or immutable text data')
                self.typecheck('vec<'+r+'>',False);self.typecheck('result<i64>',False)
                self.check_worker(cb,e=='str',True)
                vals=[]
                for x,t in zip(a[2:],('i64','i64','vec<'+r+'>')):
                    at,ac,ap=self.materialize(self.expr(x));self.need(at,t);pre+=ap;vals.append(ac)
                h='__task_'+cb;self.scoped[h]=(e,r,cb);self.task_used=True
                return 'result<i64>',f'lt_scoped_{h}({vc},{",".join(vals)})',pre
            if n in ('parallel_map','parallel_read_map','parallel_try_map'):
                read=n=='parallel_read_map'
                if len(a)!=3 or a[1][0]!='name':raise Error(n+' requires (typed vector, named callback, workers)')
                vt,vc,pre=self.materialize(self.expr(a[0]))
                if not vt.startswith('vec<'):raise Error(n+' requires generic vector')
                e=vt[4:-1];cb=a[1][1]
                if read and e!='str':raise Error('parallel_read_map input must be vec<str> (immutable local paths)')
                if n=='parallel_map' and not self.plain_owned_record(e):raise Error('typed parallel_map input must be plain immutable scalar/text/record')
                if not self.immutable_value(e):raise Error(n+' input must be immutable value')
                if cb not in self.function_bodies or self.sig[cb][0]!=[e]:raise Error(n+' callback must be fn(Input) -> '+('i64 or bool' if read else 'i64, f64 or bool')+' or non-reference POD')
                r=self.sig[cb][1]
                task_codegen.validate_width_workers(self,(e,r),Error,read=read)
                scalar=r in (('i64','bool') if read else ('u8','u16','u32','u64','i8','i16','i32','i64','f32','f64','bool'))
                pod=(r in self.enums or (r in self.records and r not in self.native_records and not self.reference(r)))
                owned_text=(n=='parallel_map' and self.reference(r) and self.plain_owned_record(r))
                if not (scalar or pod or owned_text):raise Error(n+' callback must be fn(Input) -> '+('i64 or bool' if read else 'i64, f64 or bool')+' or non-reference POD'+(' or immutable owned text record' if n=='parallel_map' else ''))
                self.check_worker(cb,read)
                out='vec<'+r+'>';self.typecheck(out,False)
                wt,wc,wp=self.materialize(self.expr(a[2]));self.need(wt,'i64')
                helper='__m_read_'+cb if read else cb
                self.parallel[helper]=(e,r,cb,read)
                return out,f'lt_parallel_{helper}({vc},{wc})',pre+wp
            if n in fault_codegen.OPS:return fault_codegen.lower(self,n,a,TYPES,Error)
            if n in ('is_ok','value','error'):
                if len(a)!=1:raise Error("result accessor takes one argument")
                t,c,pre=self.materialize(self.expr(a[0]))
                if not t.startswith('result<'):raise Error("expected result")
                if n=='is_ok':return 'bool',f'{c}.ok',pre
                if n=='value' and t=='result<void>':raise Error('result<void> has no success payload')
                pre += [f'if ({"!" if n=="value" else ""}{c}.ok) lt_panic("invalid result accessor");']
                return t[7:-1] if n=='value' else 'str',f'{c}.{n}',pre
            if n.startswith(('db_','stmt_')) and n in BUILTINS:self.sqlite_used=True
            if n in ('parse_i64','i64_text','http_listen_on'):self.service_used=True
            if n in ('csv_read','csv_encode'):self.csv_used=True
            if n.startswith('jdoc_') and n in BUILTINS:self.jdoc_used=True
            if n in unicode_codegen.BUILTINS or n in ('__g_time_wall','__g_time_tick','__g_time_wait','__g_gzip_open','buffer_write_int','buffer_write_u64','process_run','stdin_open','stdin_read_chunk','stdin_read_line','stdin_read_record','stdin_close','list_directory','stat_entry','http_call','parse_i64','http_listen_on','jdoc_first','jdoc_next','jdoc_name','jdoc_parse','jdoc_new','jdoc_kind','jdoc_text','jdoc_size','jdoc_at','jdoc_key','jdoc_get','jdoc_set','jdoc_add','jdoc_remove','jdoc_serialize','csv_read','csv_encode','db_open','db_open_mode','db_close','db_exec','db_prepare','stmt_param_count','stmt_bind_i64','stmt_bind_f64','stmt_bind_text','stmt_bind_blob','stmt_bind_null','stmt_blob','stmt_blob_size','stmt_is_null','stmt_step','stmt_i64','stmt_f64','stmt_text','stmt_reset','stmt_close','policy_open','policy_reload','read_u8','read_u16_le','read_u16_be','read_u32_le','read_u32_be','read_i64_le','read_i64_be','read_u64_le','read_u64_be','try_read_file','try_open','try_open_regular','read_line','read_record','read_line_view','read_chunk','read_chunk_view','reader_close','writer_create','writer_write','writer_flush','writer_close','stage_begin','stage_write','stage_abort','stage_commit','txn_open','txn_write','txn_close','http_listen','http_next','http_pool_next','http_pool_done','parse_f64','i64_to_f64','f64_to_i64','try_i64_add','try_i64_sub','try_i64_mul','try_i64_div','try_i64_mod','try_i64_neg','imap_find','try_f64_add','try_f64_sub','try_f64_mul','try_f64_div'):
                p,rt=BUILTINS[n]
                if n in unicode_codegen.BUILTINS:self.unicode_used.add(n)
                if n in ('__g_time_wall','__g_time_tick','__g_time_wait'):self.time_used=True
                if n=='__g_gzip_open':self.gzip_used=True
                if n in ('buffer_write_int','buffer_write_u64'):
                    self.binary_write_used=True
                    if n=='buffer_write_u64':self.width_type_used=True
                if n=='try_open_regular':self.regular_read_used=True
                if n in ('read_record','stdin_read_record'):self.record_read_used=True
                if n in ('read_line_view','read_chunk_view') and not self.region:raise Error(n+' requires a lexical arena')
                if len(a)!=len(p):raise hints.call_arity(Error(f"{n}: wrong argument count"),n,p,rt,len(a))
                vals=[];pre=[]
                for index,(x,t) in enumerate(zip(a,p)):
                    arg=text_argument(self,n,a,index) if t=="str" and n in BUILTINS else self.expr(x)
                    at,ac,ap=self.materialize(arg);hints.argument_need(self,at,t,n,index,p,rt);vals.append(ac);pre+=ap
                self.typecheck(rt,False);v=self.fresh()
                api='try_'+n if n.startswith('txn_') else n
                args=','.join(vals)
                if args:args+=','
                pre += [f'{TYPES[rt]} {v}={{0}};',f'{v}.ok=lt_{api}({args}&{v}.value,&{v}.error);']
                return rt,v,pre
            if n==map_codegen.QUALIFIED_UNORDERED or (n==map_codegen.UNORDERED and n not in self.sig):
                if len(a)!=1:raise Error('map_keys_unordered wrong argument count')
                mt,m,pre=self.materialize(self.expr(a[0]))
                intmap=int_map_codegen.integer(mt)
                if not intmap and not mt.startswith('map<'):raise Error('map_keys_unordered expects map<T>')
                e=int_map_codegen.value(mt) if intmap else mt[4:-1];self.typecheck(mt,False)
                if self.box_plan and self.box_plan.map(mt):
                    self.box_plan.map_unordered.add(mt)
                    return ('vec<i64>' if intmap else 'vec<str>'),self.box_plan.map_func(mt,'keys_unordered')+f'({m})',pre
                if intmap:
                    if not hasattr(self,'unordered_intmaps'):self.unordered_intmaps=set()
                    self.unordered_intmaps.add(e)
                    return 'vec<i64>',f'lt_gimap_keys_unordered_{e}({m})',pre
                if not hasattr(self,'unordered_maps'):self.unordered_maps=set()
                self.unordered_maps.add(e)
                return 'vec<str>',f'lt_gmap_keys_unordered_{e}({m})',pre
            if n==map_codegen.QUALIFIED or (n==map_codegen.NAME and n not in self.sig):
                if len(a)!=3:raise Error('map_range_keys wrong argument count')
                mt,m,pre=self.materialize(self.expr(a[0]))
                intmap=int_map_codegen.integer(mt)
                if not intmap and not mt.startswith('map<'):raise Error('map_range_keys expects map<T>')
                e=int_map_codegen.value(mt) if intmap else mt[4:-1];self.typecheck(mt,False)
                kt='i64' if intmap else 'str'
                lt,lo,lp=self.materialize(self.expr(a[1]));self.need(lt,kt);pre+=lp
                ht,hi,hp=self.materialize(self.expr(a[2]));self.need(ht,kt);pre+=hp
                if self.box_plan and self.box_plan.map(mt):
                    self.box_plan.map_ranges.add(mt)
                    return ('vec<i64>' if intmap else 'vec<str>'),self.box_plan.map_func(mt,'range')+f'({m},{lo},{hi})',pre
                if intmap:
                    if not hasattr(self,'range_intmaps'):self.range_intmaps=set()
                    self.range_intmaps.add(e)
                    return 'vec<i64>',f'lt_gimap_range_{e}({m},{lo},{hi})',pre
                if not hasattr(self,'range_maps'):self.range_maps=set()
                self.range_maps.add(e)
                return 'vec<str>',f'lt_gmap_range_{e}({m},{lo},{hi})',pre
            if n in ('map_store','map_add','map_find','map_erase','map_keys','map_length','map_accumulate'):
                count={'map_store':3,'map_add':3,'map_find':2,'map_erase':2,'map_keys':1,'map_length':1,'map_accumulate':5}[n]
                if len(a)!=count:raise Error(n+' wrong argument count')
                mt,m,pre=self.materialize(self.expr(a[0]))
                intmap=int_map_codegen.integer(mt)
                if not intmap and not mt.startswith('map<'):raise Error(n+' expects map<T>')
                e=int_map_codegen.value(mt) if intmap else mt[4:-1];self.typecheck(mt,False)
                if self.box_plan and self.box_plan.map(mt):
                    import box_maps
                    return box_maps.lower(self,n,a,mt,m,e,pre,TYPES,Error)
                stem='lt_gimap_' if intmap else 'lt_gmap_';entry_type='GIntEntry_' if intmap else 'GEntry_'
                if n=='map_keys':return ('vec<i64>' if intmap else 'vec<str>'),f'{stem}keys_{e}({m})',pre
                if n=='map_length':return 'i64',f'{stem}length_{e}({m})',pre
                kt,k,kp=self.materialize(self.expr(a[1]));self.need(kt,'i64' if intmap else 'str');pre+=kp
                if n=='map_find':
                    rt='result<'+e+'>';self.typecheck(rt,False);v=self.fresh()
                    pre += [f'{TYPES[rt]} {v}={{0}};',f'{v}.ok={stem}find_{e}({m},{k},&{v}.value);',f'if(!{v}.ok){v}.error=lt_s("map key missing",15);']
                    return rt,v,pre
                if n=='map_erase':
                    (self.erased_intmaps if intmap else self.erased_maps).add(e)
                    return 'bool',f'{stem}erase_{e}({m},{k})',pre
                et,x,xp=self.materialize(self.expr(a[2]));self.need(et,e);pre+=xp
                if n=='map_accumulate':
                    if e in self.payload_enums:raise Error('payload enum map accumulator unavailable')
                    dt,d,dp=self.materialize(self.expr(a[3]));pre+=dp
                    if not self.immutable_value(dt) or a[4][0]!='name' or self.sig.get(a[4][1])!=([e,dt],e) or a[4][1] not in self.function_bodies:
                        raise Error('map_accumulate expects named fn(T,Delta)->T with plain value Delta')
                    present=self.fresh();entry=self.fresh();result=self.fresh();cb=a[4][1]
                    pre += [f'bool {present};',f'{entry_type}{e} *{entry}={stem}entry_{e}({m},{k},&{present});',f'{TYPES[e]} {result}=f_{cb}({present}?{entry}->value:{x},{d});']
                    return 'void',f'{stem}assign_{e}({m},{entry},{result},!{present})',pre
                operation='store' if n=='map_store' else 'add'
                return ('void' if n=='map_store' else 'bool'),f'{stem}{operation}_{e}({m},{k},{x})',pre
            if n in byte_codec_codegen.QUALIFIED or (n in byte_codec_codegen.OPS and n not in self.sig):
                return byte_codec_codegen.lower(self,n,a,TYPES,Error)
            if n in namespace_codegen.QUALIFIED or ((n in namespace_codegen.OPS or n in (namespace_codegen.READ,namespace_codegen.PATCH)) and n not in self.sig):
                return namespace_codegen.lower(self,n,a,TYPES,Error)
            if n==environment_codegen.QUALIFIED or (n==environment_codegen.NAME and n not in self.sig):
                return environment_codegen.lower(self,n,a,TYPES,Error)
            if n==entropy_codegen.QUALIFIED or (n==entropy_codegen.NAME and n not in self.sig):
                return entropy_codegen.lower(self,n,a,TYPES,Error)
            if n==buffer_stdout_codegen.QUALIFIED or (n==buffer_stdout_codegen.NAME and n not in self.sig):
                return buffer_stdout_codegen.lower(self,n,a,TYPES,Error)
            if n in byte_ring_codegen.QUALIFIED or (n in byte_ring_codegen.OPS and n not in self.sig):
                return byte_ring_codegen.lower(self,n,a,TYPES,Error)
            if n in gzip_encoder_codegen.QUALIFIED or (n in gzip_encoder_codegen.OPS and n not in self.sig):
                return gzip_encoder_codegen.lower(self,n,a,TYPES,Error)
            if n==buffer_patch_codegen.QUALIFIED or (n==buffer_patch_codegen.NAME and n not in self.sig):
                return buffer_patch_codegen.lower(self,n,a,TYPES,Error)
            if n==stage_position_codegen.QUALIFIED or (n==stage_position_codegen.NAME and n not in self.sig):
                return stage_position_codegen.lower(self,n,a,TYPES,Error)
            if n==affected.QUALIFIED or (n==affected.NAME and n not in self.sig):
                return affected.lower(self,a,TYPES,Error)
            if n==communicate.QUALIFIED or (n==communicate.NAME and n not in self.sig):
                return communicate.lower(self,a,TYPES,Error)
            if n in math_codegen.QUALIFIED or (n in math_codegen.OPS and n not in self.sig):
                return math_codegen.lower(self,n,a,TYPES,Error)
            if n in position_codegen.QUALIFIED or (n in position_codegen.OPS and n not in self.sig):
                return position_codegen.lower(self,n,a,TYPES,Error)
            if n in edit_codegen.QUALIFIED or (n in edit_codegen.OPS and n not in self.sig):
                return edit_codegen.lower(self,n,a,TYPES,Error)
            if n in parts_codegen.QUALIFIED or (n in parts_codegen.OPS and n not in self.sig):
                return parts_codegen.lower(self,n,a,TYPES,Error)
            if n in numeric_codegen.QUALIFIED or (n in numeric_codegen.OPS and n not in self.sig):
                return numeric_codegen.lower(self,n,a,TYPES,Error)
            if n=='sort_str':
                return order_codegen.lower(self,n,a,Error)
            if n in vector_edits.QUALIFIED or (n in vector_edits.NAMES and n not in self.sig):
                return vector_edits.lower(self,n,a,TYPES,Error)
            if n in ('push','get','try_get','set','length','same_vec'):
                transient=getattr(self,'transient_get',None) is e or id(e) in self.stable_reads
                need={'push':2,'get':2,'try_get':2,'set':3,'length':1,'same_vec':2}[n]
                if len(a)!=need:raise Error(f"{n}: wrong argument count")
                vt,vc,pre=self.materialize(self.expr(a[0]))
                # Legacy primitive vectors retain their runtime representation and
                # distinct types. Common operations dispatch to the matching
                # existing implementation; no implicit conversion or copying.
                legacy=vt in ('vec_i64','vec_str')
                if not legacy and not vt.startswith('vec<'):raise Error("expected vector")
                e=vt[4:] if legacy else vt[4:-1]
                self.typecheck(vt,False)
                if self.box_plan and self.box_plan.vector(vt):
                    import box_vectors
                    return box_vectors.lower(self,n,a,vt,vc,e,pre,TYPES,Error)
                stem='lt_' if legacy else 'lt_vec_'
                length='len' if legacy else 'length'
                if n=='length':return 'i64',f'{stem}{length}_{e}({vc})',pre
                if n=='same_vec':
                    at,ac,ap=self.materialize(self.expr(a[1]));self.need(at,vt);return 'bool',f'({vc}=={ac})',pre+ap
                at,ac,ap=self.materialize(self.expr(a[1]));pre+=ap
                if n=='push':
                    self.need(at,e);return 'void',f'{stem}push_{e}({vc},{ac})',pre
                self.need(at,'i64')
                if n=='get':
                    if transient and not legacy and e in self.reuse:
                        return e,f'lt_vec_view_{e}({vc},{ac})',pre
                    return e,f'{stem}get_{e}({vc},{ac})',pre
                if n=='try_get':
                    getter='lt_vec_view_' if transient and not legacy and e in self.reuse else stem+'get_'
                    rt='result<'+e+'>';self.typecheck(rt,False);v=self.fresh()
                    pre += [f'{TYPES[rt]} {v}={{0}};',
                            f'if ({ac}>=0 && (uint64_t){ac}<{vc}->n) {{ {v}.ok=true; {v}.value={getter}{e}({vc},{ac}); }} else {{ {v}.error=lt_s("vector index",12); }}']
                    return rt,v,pre
                if legacy and e=='str':raise Error('set is not supported for legacy vec_str; use vec<str> for string replacement')
                bt,bc,bp=self.materialize(self.expr(a[2]));self.need(bt,e);pre+=bp
                return 'void',f'{stem}set_{e}({vc},{ac},{bc})',pre
            sig=self.sig.get(n)
            if sig is None:raise hints.unresolved(Error(f"unknown function {n}"),"name.function",n,self.sig)
            p,r=sig
            if len(a)!=len(p):raise hints.call_arity(Error(f"{n}: wrong argument count"),n,p,r,len(a))
            if hasattr(self,"local_constructor"):
                special=self.local_constructor(n,a)
                if special is not None:return special
            if n=='concat' and n in BUILTINS:
                fused=concat_tree(self,a)
                if fused is not None:return fused
            if n=='buffer_append' and n in BUILTINS:
                direct=append_snapshot(self,a,n)
                if direct is not None:return direct
            vals=[];pre=[]
            for index,(x,t) in enumerate(zip(a,p)):
                arg=text_argument(self,n,a,index) if t=="str" and n in BUILTINS else self.expr(x)
                at,ac,ap=self.materialize(arg);hints.argument_need(self,at,t,n,index,p,r);vals.append(ac);pre+=ap
            if n in self.foreign:
                self.typecheck(r,False);v=self.fresh();lib,symbol=self.foreign[n][:2]
                if lib=='local':symbol=n
                pre += [f'{TYPES[r]} {v}={{0}};',f'{v}.ok=lt_ffi_{lib}_{symbol}({",".join(vals+["&"+v+".value","&"+v+".error"])});']
                return r,v,pre
            if n in self.records:return r,'(('+TYPES[n]+'){'+','.join(vals)+'})',pre
            if n=='byte' and n in BUILTINS and self.facts.covers(a):
                return r,f'((I){vals[0]}.p[{vals[1]}])',pre
            return r,('lt_' if n in BUILTINS else 'f_')+n+'('+','.join(vals)+')',pre
        if k=='un':
            if e[1]=='-' and e[2][0]=='num' and int(e[2][1])==2**63:return 'i64','INT64_MIN',[]
            t,c,pre=self.materialize(self.expr(e[2]));op=e[1]
            if t in fw.WIDTHS:
                self.width_used=True
                if op=='~':return t,f'lt_width_{t}_not({c})',pre
                if op=='-' and t[0]=='i':return t,f'lt_width_{t}_neg({c})',pre
                raise Error('invalid unary operation on fixed-width integer')
            if t=='f32':
                self.f32_used=True
                if op=='-':return t,'(-'+c+')',pre
                raise Error('invalid unary operation on f32')
            if op=='-' and t=='f64':return t,'(-'+c+')',pre
            if op=='~':
                self.need(t,'i64');return t,f'lt_bit_not({c})',pre
            self.need(t,'i64' if op=='-' else 'bool')
            return t,('lt_neg('+c+')' if op=='-' else '(!'+c+')'),pre
        if k=='bin':
            op=e[1];t,a,p=self.materialize(self.expr(e[2]));u,b,q=self.materialize(self.expr(e[3]))
            if op in ('&&','||'):
                self.need(t,'bool');self.need(u,'bool')
                # Right-hand expression may fail or mutate data. Only execute
                # it on the non-short-circuited path.
                return 'bool',a,p+[f'if ({"!" if op=="||" else ""}{a}) {{']+q+[f'{a} = {b};','}']
            p+=q
            if t=='f32' or u=='f32':
                self.f32_used=True
                self.need(t,'f32');self.need(u,'f32')
                if op in ('+','-','*','/'):
                    return 'f32','lt_f32_'+{'+':'add','-':'sub','*':'mul','/':'div'}[op]+f'({a},{b})',p
                if op in ('==','!=','<','<=','>','>='):
                    return 'bool',f'({a} {op} {b})',p
                raise Error('invalid f32 binary operation')
            if t in fw.WIDTHS or u in fw.WIDTHS:
                self.width_used=True
                self.need(t,u)
                if op in ('+','-','*','/','%','&','|','^','<<','>>'):
                    return t,'lt_width_'+t+'_'+{'+':'add','-':'sub','*':'mul','/':'div','%':'mod','&':'and','|':'or','^':'xor','<<':'shl','>>':'shr'}[op]+f'({a},{b})',p
                return 'bool',f'({a} {op} {b})',p
            if op in ('&','|','^','<<','>>'):
                self.need(t,'i64');self.need(u,'i64')
                return 'i64','lt_bit_'+{'&':'and','|':'or','^':'xor','<<':'shl','>>':'shr'}[op]+f'({a},{b})',p
            if op in ('+','-','*','/','%'):
                if t=='f64' or u=='f64':
                    self.need(t,'f64');self.need(u,'f64')
                    if op=='%':raise Error('f64 modulo not supported')
                    return 'f64','lt_f64_'+{'+':'add','-':'sub','*':'mul','/':'div'}[op]+f'({a},{b})',p
                self.need(t,'i64');self.need(u,'i64')
                if op in ('+','-','*') and self.facts.bounds(e)!=ANY:
                    return 'i64',f'({a} {op} {b})',p
                return 'i64','lt_'+{'+':'add','-':'sub','*':'mul','/':'div','%':'mod'}[op]+f'({a},{b})',p
            if op in ('==','!='):
                self.need(t,u)
                if t in self.payload_enums:raise Error('payload enum equality is not supported; use match')
                if t not in ('u8','u16','u32','u64','i8','i16','i32','bool','i64','f32','f64') and t not in self.enums:raise Error("use eq() for strings")
            elif t==u=='str':
                detail=f'use cmp(a,b) {op} 0 for bytewise string ordering'
                if isinstance(op,hints.Name):
                    raise hints.positioned(Error(detail),'type.string_order',op.path,op.first,detail)
                raise Error(detail)
            elif t=='f64' or u=='f64':self.need(t,'f64');self.need(u,'f64')
            else:self.need(t,'i64');self.need(u,'i64')
            return 'bool',f'({a} {op} {b})',p
        raise Error("unsupported expression")
    def scope_return_copy(self,t,v,dest):
        if self.box_plan and self.box_plan.direct(t):return self.box_plan.return_copy(t,v,dest)
        if self.box_plan and self.box_plan.vector(t):return [f'{v}={self.box_plan.vector_func(t,"promote")}({dest},{v});']
        if self.box_plan and self.box_plan.map(t):return [f'{v}={self.box_plan.map_func(t,"promote")}({dest},{v});']
        if t in self.payload_enums:return payload_enums.escape(self,t,v,dest,enum_symbol)
        # Only plain data may cross lexical cleanup. Copy all recursive strings
        # (including live borrowed slices and typed error text) into caller arena.
        if t in ('u8','u16','u32','u64','i8','i16','i32','i64','f32','f64','bool') or t in self.enums:return []
        if t=='__pc_env':return [f'{v}=lt___pc_promote({dest},{v});']
        if self.portal_frozen and t=='frozen_i64':return [f'{v}=pc_frozen_promote({dest},{v});']
        if t=='str':
            self.share_values=True
            return [f'{v}=lt_value_in({dest},{v});']
        if t.startswith('result<'):
            payload=t[7:-1]
            if self.box_plan and (self.box_plan.vector(payload) or self.box_plan.map(payload)):copy=self.scope_return_copy(payload,v+'.value',dest)
            elif self.scalar_vector_result(payload):
                copy=[f'{v}.value=lt_result_vec_return_{payload[4:-1]}({dest},{v}.value);']
            elif self.batch_result(payload) or (self.portal_frozen and payload.startswith('vec<')):
                item=payload[4:-1]
                copy=[f'{v}.value=lt_vec_result_escape_{item}({dest},{v}.value);']
            elif map_storage.owned_shape(payload):
                item,_,stem,_,_=map_storage.owned_shape(payload)
                copy=[f'{v}.value={stem}result_escape_{item}({dest},{v}.value);']
            elif payload=='void':copy=[]
            else:copy=self.scope_return_copy(payload,v+'.value',dest)
            return [f'if ({v}.ok) {{']+copy+['} else {',f'{v}.error=lt_copy_in({dest},{v}.error);','}']
        if t in self.records and t not in self.native_records:
            return [line for f,ft in self.records[t].items() for line in self.scope_return_copy(ft,v+'.m_'+f,dest)]
        if int_map_codegen.integer(t):raise Error('owned reference cannot return across arena: '+presence.readable(t))
        raise Error('owned reference cannot return across arena: '+t)
    def has_nested_defer(self):
        return any(calls for _,calls in self.cleanup_frames[1:])
    def has_defer(self):
        return bool(self.deferred_calls or self.has_nested_defer())
    def scope_unwind(self,depth,blocks=1):
        # The top-level function defer list is emitted separately, preserving
        # its established position after arena teardown. For a nested exit,
        # each block cleanup must run before ending the arena active at entry.
        out=[];active=len(self.arenas)
        for frame_depth,calls in reversed(self.cleanup_frames[blocks:]):
            while active>frame_depth:
                active-=1;out.append(f'lt_arena_end(&{self.arenas[active]});')
            out.extend(reversed(calls))
        while active>depth:
            active-=1;out.append(f'lt_arena_end(&{self.arenas[active]});')
        return out
    def block(self,ss,new_scope=True):
        function_body=not new_scope and len(self.scope)==1
        if new_scope:self.scope.append({})
        calls=self.deferred_calls if function_body else []
        self.cleanup_frames.append((len(self.arenas),calls))
        c=['{']
        for pos,s in enumerate(ss):
            before=len(c)
            try:
                k=s[0]
                if k=='defer':
                    _,call=s
                    target,args=call[1:]
                    if any(target in frame for frame in self.scope) or target not in self.function_bodies:
                        raise Error('defer requires a named Portal void function')
                    params,result=self.sig[target]
                    if result!='void' or len(params)!=len(args):raise Error('defer requires matching arguments to a void function')
                    vals=[]
                    for arg,want in zip(args,params):
                        got,temporary,pre=self.materialize(self.expr(arg));self.need(got,want)
                        c+=pre;vals.append(temporary)
                    # Register only after all eager arguments succeeded.
                    calls.append(f'f_{target}({",".join(vals)});')
                elif k=='def':
                    _,m,n,t,e=s
                    self.typecheck(t,False)
                    if n in self.scope[-1] or t=='void':raise Error("invalid local declaration "+n)
                    et,ec,pre=self.expr(e);self.need(et,t);v=self.fresh();c+=pre
                    if m=='let' and t=='i64':
                        self.facts.locals[v]=self.facts.bounds(e)
                    ec=local_storage.lower(self,ss,pos,v,ec,c)
                    if self.reuse:vector_origins.remember(self,s,v)
                    self.scope[-1][n]=(t,m=='var',v,self.region)
                    c.append(f'{TYPES[t]} {v} = {ec};')
                elif k=='set':
                    t,m,v,d=self.lookup(s[1])
                    if not m:raise Error("assignment to immutable binding "+s[1])
                    if d<self.region and self.reference(t):raise Error("arena reference escape to outer binding")
                    et,ec,pre=self.expr(s[2]);self.need(et,t);c+=pre;c.append(f'{v} = {ec};')
                elif k=='set_field':
                    t,m,v,d=self.lookup(s[1])
                    if not m:raise Error("assignment to immutable record "+s[1])
                    for f in s[2]:t=self.fieldtype(t,f);v+='.m_'+f
                    if d<self.region and self.reference(t):raise Error("arena reference escape to outer record")
                    et,ec,pre=self.expr(s[3]);self.need(et,t);c+=pre;c.append(f'{v} = {ec};')
                elif k=='arena':
                    r=self.fresh();self.region+=1;self.arenas.append(r)
                    c += ['{',f'Region {r};lt_arena_begin(&{r});',self.block(s[1]),f'lt_arena_end(&{r});','}'];self.arenas.pop();self.region-=1
                elif k=='if':
                    t,e,pre=self.expr(s[1]);self.need(t,'bool');c+=pre
                    selection=checked_select.lower(self,s,e)
                    if selection is not None:c+=selection
                    else:
                        # The binary expression emitter groups comparisons for
                        # expression contexts. The if syntax supplies this
                        # grouping itself; Clang warns on double equality
                        # parentheses and a warning disqualifies a cache hit.
                        if s[1][0]=='bin' and s[1][1] in ('==','!='):e=e[1:-1]
                        c.append(f'if ({e}) '+reader_paths.emit(self,s[2]))
                        if s[3]:c.append('else '+reader_paths.emit(self,s[3]))
                elif k=='match':
                    t,v,pre=self.materialize(self.expr(s[1]))
                    if t not in self.enums:raise Error('match scrutinee must be an enum')
                    if t in self.payload_enums:
                        c+=pre+payload_enums.match(self,t,v,s[2],TYPES,Error,enum_symbol)
                    else:
                        arms=s[2];seen=set()
                        for en,variant,body in arms:
                            self.need(en,t)
                            if not isinstance(variant,str):raise Error('unit enum arm cannot bind payload')
                            if variant not in self.enums[t]:raise Error('unknown enum variant '+en+'::'+variant)
                            if variant in seen:raise Error('duplicate match arm '+variant)
                            seen.add(variant)
                        missing=set(self.enums[t])-seen
                        if missing:raise Error('non-exhaustive match, missing '+', '.join(sorted(missing)))
                        c+=pre
                        for i,(en,variant,body) in enumerate(arms):
                            # final arm covers every remaining legal value; source
                            # never constructs raw integers as enum values.
                            if len(arms)==1:c.append(self.block(body))
                            elif i==len(arms)-1:c.append('else '+self.block(body))
                            else:c.append(('if ' if i==0 else 'else if ')+f'({v} == {enum_symbol(en,variant)}) '+self.block(body))
                elif k=='while':
                    c+=iteration_scope.emit_loop(self,ss,pos)
                elif k in ('break','continue'):
                    if not self.loop:raise Error(k+" outside loop")
                    c+=self.scope_unwind(self.loop_regions[-1],self.loop_blocks[-1])+[k+';']
                elif k=='return':
                    if s[1] is None:
                        self.need('void',self.ret);c+=self.scope_unwind(0)+list(reversed(self.deferred_calls))+['return;']
                    else:
                        t,e,pre=self.expr(s[1]);self.need(t,self.ret);c+=pre
                        if t=='void' and self.has_defer():
                            c.append(e+';')
                            c+=self.scope_unwind(0)+list(reversed(self.deferred_calls))
                            c.append('return;')
                        else:
                            if self.arenas or self.has_defer():
                                v=self.fresh();c.append(f'{TYPES[t]} {v} = {e};')
                                if self.arenas:
                                    c+=self.scope_return_copy(t,v,self.arenas[0]+'.parent')
                                    c+=self.scope_unwind(0)
                                elif self.has_nested_defer():
                                    c+=self.scope_unwind(0)
                                e=v
                            c+=list(reversed(self.deferred_calls))
                            c.append('return '+e+';')
                elif k=='expr':
                    t,e,pre=self.expr(s[1]);c+=pre
                    if s[1][0]=='try':c.append('(void)('+e+');')
                    else:self.need(t,'void');c.append(e+';')
            except Error as exc:
                where=label(s) if self.debug else diagnostic_label(s) if self.diagnostics else None
                if where and not getattr(exc,'located',False):
                    error=Error(f'{where}: {exc}');error.located=True;error.assist_anchor=s;error.location=where;error.location_detail=str(exc);raise error from exc
                raise
            if self.debug: c[before:]=annotate(s,c[before:])
        if not function_body or self.ret=='void':c+=list(reversed(calls))
        self.cleanup_frames.pop()
        c.append('}')
        if new_scope:self.scope.pop()
        return '\n'.join(c)
    def sigc(self,f):
        n,p,r,_=f
        return f'static {TYPES[r]} f_{n}('+(','.join(f'{TYPES[t]} a_{x}' for x,t in p) or 'void')+')'
    @staticmethod
    def definite(ss):
        for s in ss:
            if s[0]=='return':return True
            if s[0]=='arena' and Emit.definite(s[1]):return True
            if s[0]=='if' and s[3] and Emit.definite(s[2]) and Emit.definite(s[3]):return True
            if s[0]=='match' and s[2] and all(Emit.definite(body) for _,_,body in s[2]):return True
        return False
    def native_wrapper(self,k,n):
        from portal_sync_callback import dispatch_signature, wrapper as callback_wrapper
        if any(t.startswith('__pc_sig_') for t in k[2]):
            if not self.portal_callables or any(t!=dispatch_signature() and t.startswith('__pc_sig_') for t in k[2]):
                raise Error('unsupported synchronous callback type')
            if k[3][7:-1] in self.opaque_resources and 'close' in self.opaque_resources[k[3][7:-1]]:
                from portal_retained import open_wrapper
                return open_wrapper(k,n,self.opaque_resources,TYPES,Error)
            return callback_wrapper(k,n,TYPES,Error)
        if any(t in self.opaque_resources for t in [*k[2], k[3][7:-1]]):
            from portal_opaque import wrapper
            return wrapper(k,n,self.opaque_resources,TYPES,Error)
        return ffi_local.wrapper(k,self.records,TYPES,Error,n)
    def compile(self, partition=False):
        if partition and self.portal_callables and not hasattr(self,"local_thunks"):raise Error("callable mode does not support partitions")
        bridge=partition and self.local_foreign and getattr(self,'prepared',False)
        if partition and self.foreign and not bridge:raise Error('extern requires ordinary build; incremental native bindings not supported')
        self.native_unit=[]
        self.local_partition=partition
        self.reuse=reuse_codegen.constructors(self.fs)
        self.faults=fault_codegen.active(self.fs)
        self.fault_load=False
        fault_field=' I code;' if self.faults else ''
        c=['#include "runtime.h"']
        short_span_reuse=getattr(self,'short_span_reuse',False)
        if short_span_reuse:
            if partition or self.foreign or getattr(self,'policy_module',False) or getattr(self,'opaque_resources',None):raise Error('--short-span-reuse excludes partitioned, policy and native-bound programs')
            # Profile macro is placed immediately before runtime include after all generators finish.
        if self.local_foreign:(self.native_unit if bridge else c).append('#include "lt_local_binding.h"')
        if self.opaque_resources:
            from portal_opaque import declarations
            c.append(declarations(self.opaque_resources,types_only=bool(bridge)))
            if bridge:self.native_unit.append(declarations(self.opaque_resources,drops_only=True))
        for header in ffi_native.headers({n:k for n,k in self.foreign.items() if k[0]!='local'}):c.append('#include "'+header+'"')
        if any(k in ffi_native.SCALARS for k in self.foreign.values()):
            c.append('_Static_assert(sizeof(int)==4 && sizeof(long long)==8,"native scalar C ABI requires 32-bit int and 64-bit long long");')
            for key in dict.fromkeys(self.foreign.values()):
                if key in ffi_native.SCALARS:c.append(ffi_native.wrapper(key))
        if self.debug:c.append('#line 1 "<portal-generated>"')
        for n,variants in self.enums.items():
            if n not in self.payload_enums:c.append('typedef enum {'+','.join(enum_symbol(n,v) for v in variants)+'} '+TYPES[n]+';')
        # An invoke pointer may mention an incomplete tagged struct. Its
        # complete, ordinary Result layout follows the payload declarations.
        # This also runs for the common incremental header, before any thunk.
        callback_results=getattr(self,'local_results',())
        for e in sorted(callback_results):
            name=TYPES['result<'+e+'>']
            c.append(f'typedef struct {name} {name};')
        record_decls=self.local_record_order() if hasattr(self,'local_record_order') else self.records.items()
        if self.box_plan:c.extend(self.box_plan.typedefs())
        layouts=self.box_plan.layout(self) if self.box_plan else payload_enums.layout_order(self,record_decls,Error)
        for n,m in layouts:
            if n in self.native_records:continue
            if n in self.payload_enums:c+=payload_enums.declarations(self,TYPES,enum_symbol,(n,));continue
            special=self.local_record_decl(n) if hasattr(self,'local_record_decl') else None
            c.append(special or 'typedef struct {'+''.join(f'{TYPES[t]} m_{f};' for f,t in m.items())+'} '+TYPES[n]+';')
        if self.box_plan:c.extend(self.box_plan.emit(self,TYPES,enum_symbol))
        for n,k in self.local_foreign.items():
            wrapper=self.native_wrapper(k,n)
            if bridge:
                from portal_prepared import export_wrapper
                prototype,definition=export_wrapper(n,wrapper)
                c.append(prototype);self.native_unit.append(definition)
            else:c.append(wrapper)
        bodies=[]
        for f in self.fs:
            self.local_slots=0
            self.deferred_calls=[]
            self.cleanup_frames=[]
            self.loop_blocks=[]
            self.origins={}
            self.stable_reads=()
            self.facts=Facts(self)
            if partition:self.counter=0
            n,p,r,b=f;self.local_current=n;self.scope=[{x:(t,False,'a_'+x,0) for x,t in p}];self.ret=r
            try:
                if r!='void' and not self.definite(b):raise Error(f"function {n}: not all paths return")
                checked=(directive(f)+'\n' if self.debug else '')+self.sigc(f)+self.block(b,False)
                bodies.append(self.local_body(f,checked) if hasattr(self,'local_body') else checked)
            except Error as exc:
                if self.diagnostics and not self.debug:hints.related_direct_arities(exc,self)
                detail=str(exc)
                where=label(f) if self.debug else diagnostic_label(f) if self.diagnostics else None
                if self.diagnostics and not self.debug and n in self.generic_labels:
                    location=getattr(exc,'location',where)
                    raw=getattr(exc,'location_detail',detail)
                    detail=f'{self.generic_labels[n]}: {raw}'
                    if location:detail=f'{location}: {detail}'
                    raise Error(detail) from exc
                if where and not getattr(exc,'located',False):detail=f'{where}: {detail}'
                if n in self.generic_labels:raise Error(f'{self.generic_labels[n]}: {detail}') from exc
                if detail!=str(exc):raise Error(detail) from exc
                raise
        if getattr(self,'width_used',False):c.insert(1,'#include "fixed_widths.h"')
        if getattr(self,'byte_codec_used',False):c.insert(1,byte_codec_codegen.runtime(getattr(self,'hex_decode_used',False)))
        if getattr(self,'environment_used',False):c.insert(1,environment_codegen.runtime())
        if getattr(self,'entropy_used',False):c.insert(1,entropy_codegen.runtime())
        if getattr(self,'buffer_patch_used',False):c.insert(1,buffer_patch_codegen.runtime())
        if TYPES.get(byte_ring_codegen.TYPE)==byte_ring_codegen.CTYPE:c.insert(1,byte_ring_codegen.runtime())
        if TYPES.get(gzip_encoder_codegen.TYPE)==gzip_encoder_codegen.CTYPE:c.insert(1,gzip_encoder_codegen.runtime())
        if getattr(self,'buffer_stdout_used',False):c.insert(1,buffer_stdout_codegen.runtime())
        if getattr(self,'namespace_used',False):c.insert(1,namespace_codegen.runtime(getattr(self,'namespace_read_used',False),getattr(self,'namespace_patch_used',False),short_span_reuse))
        if getattr(self,'f32_used',False) or any(fp32.contains(t,self.records) for t in self.records) or any(x=='f32' for m in self.payload_enums.values() for x in m.values()):
            c.insert(1,'#include "float32_runtime.h"')
        if self.process_used:
            if partition:raise Error('process_run requires ordinary monolithic build')
            c.insert(1,SOURCE_CORE.joinpath('process_io.h' if getattr(self,'process_input',False) else 'process_runtime.h').read_text())
        if self.unicode_used:
            c.insert(1,unicode_codegen.header(self.unicode_used) if partition else unicode_codegen.runtime(self.unicode_used,False))
        if getattr(self,"float_wire_used",False):c.insert(1,pathlib.Path(__file__).resolve().with_name("float_wire_runtime.h").read_text())
        if self.binary_write_used:c.insert(1,SOURCE_CORE.joinpath('binary_write_runtime.h').read_text())
        if self.stdin_used:c.insert(1,SOURCE_CORE.joinpath('stdin_runtime.h').read_text())
        if self.directory_used:c.insert(1,SOURCE_CORE.joinpath('directory_runtime.h').read_text())
        if self.service_used:c.insert(1,SOURCE_CORE.joinpath('service_runtime.h').read_text())
        if self.csv_used:c.insert(1,SOURCE_CORE.joinpath('csv_runtime.h').read_text())
        if self.jdoc_used:c.insert(1,SOURCE_CORE.joinpath('json_dom_runtime.h').read_text())
        if getattr(self,'tree_edits',False):c.insert(2,edit_codegen.runtime())
        if self.fault_load:
            if self.policy_module:raise Error('file loading unavailable in live policy modules')
            c.insert(1,fault_codegen.runtime())
        if self.time_used:
            if self.policy_module:raise Error('clocks unavailable in live policy modules')
            c.insert(1,pathlib.Path(__file__).resolve().with_name('time_runtime.h').read_text())
        if self.gzip_used:
            if self.policy_module:raise Error('gzip reader unavailable in live policy modules')
            c.insert(1,pathlib.Path(__file__).resolve().with_name('gzip_runtime.h').read_text())
        if self.stage_used:c.insert(1,pathlib.Path(__file__).resolve().with_name('stage_runtime.h').read_text())
        if getattr(self,'stage_position_used',False):c.insert(2,stage_position_codegen.runtime())
        map_fields={e:map_storage.fields(self,e) for e in self.maps}
        intmap_fields={e:map_storage.fields(self,e) for e in getattr(self,'intmaps',())}
        cell_maps=any(map_fields.values()) or any(intmap_fields.values())
        if self.reuse or cell_maps:reuse_codegen.header(c)
        if self.erased_maps or (self.box_plan and any(not int_map_codegen.integer(t) for t in self.box_plan.maps)):c.append(map_storage.KEY)
        if cell_maps:c.append(map_storage.POLICY_SHORT if short_span_reuse else map_storage.POLICY)
        owned_vecs={e[4:-1] for e in self.results if self.scalar_vector_result(e)}
        # Forward declare only used result vector structs; unrelated C output is unchanged.
        for e in sorted(owned_vecs):c.append(f'typedef struct GVec_{e} GVec_{e};')
        if owned_vecs:c.append(r'''static bool lt_result_vec_ancestor(Region *ancestor,Region *child){for(;child;child=child->parent)if(child==ancestor)return true;return false;}
static void lt_result_vec_rehome(Region *dest,Region *owner,void *raw){if(!raw)return;Block *b=(Block*)raw-1;if(b->h.owner!=owner||b->h.drop)lt_panic("invalid result vector block");
 if(b->h.prev)b->h.prev->h.next=b->h.next;else owner->head=b->h.next;if(b->h.next)b->h.next->h.prev=b->h.prev;
 b->h.owner=dest;b->h.prev=NULL;b->h.next=dest->head;if(dest->head)dest->head->h.prev=b;dest->head=b;}
''')
        if not self.portal_frozen and any(self.batch_result(e) for e in self.results):
            c.append('static bool pc_ancestor(Region *ancestor,Region *child){for(;child;child=child->parent)if(child==ancestor)return true;return false;}')
        def result_decl(payload):
            name=TYPES['result<'+payload+'>']
            # Preserve prior nominal pointer declarators byte for byte.
            nominal=payload.startswith('vec<') and payload[4:-1] not in owned_vecs
            if payload=='void':fields=f'{{ bool ok; S error;{fault_field} }}'
            else:
                value=TYPES[payload]+('value' if nominal else ' value')
                fields=f'{{ bool ok; {value}; S error;{fault_field} }}'
            if payload in callback_results:return f'struct {name} {fields};'
            return f'typedef struct {fields} {name};'
        for e in sorted(self.results):
            if map_storage.owned_shape(e):continue
            if not e.startswith('vec<') or e[4:-1] in owned_vecs:c.append(result_decl(e))
        if self.box_plan and self.box_plan.vectors:
            import box_vectors
            c.extend(box_vectors.generate(self,TYPES,enum_symbol,result_decl))
        for e in sorted(self.vecs):
            ct=TYPES[e];v='GVec_'+e
            def copies(t,z):
                if t in self.payload_enums:return payload_enums.escape(self,t,z,'v->owner',enum_symbol)
                if t=='__pc_env':return [f'{z}=lt___pc_promote(v->owner,{z});']
                if self.portal_frozen and t=='frozen_i64':return [f'{z}=pc_frozen_promote(v->owner,{z});']
                if t=='str':
                    self.share_values=True
                    return [f'{z}=lt_value_in(v->owner,{z});']
                return [q for f,ft in self.records.get(t,{}).items() for q in copies(ft,z+'.m_'+f)]
            copy=''.join(copies(e,'x'))
            if e in self.reuse:
                payload='vec<'+e+'>'
                nominal_decl=result_decl(payload) if payload in self.results and e not in owned_vecs else None
                c.extend(reuse_codegen.generate(self.records,e,ct,e in owned_vecs,bool(nominal_decl),copy,fault_field,nominal_decl=nominal_decl))
            elif e in owned_vecs:
                c.append(f'struct {v} {{ {ct} *p; size_t n,c; Region *owner; bool scratch; }};')
                strings='for(size_t i=0;i<v->n;i++)v->p[i]=lt_copy_in(dest,v->p[i]);' if e=='str' else ''
                c.append(f'static {v} *lt_result_vec_return_{e}(Region *dest,{v} *v){{if(!v||!v->owner||v->n>v->c)lt_panic("invalid result vector");Region *owner=v->owner;if(lt_result_vec_ancestor(owner,dest))return v;if(!lt_result_vec_ancestor(dest,owner)||!lt_result_vec_ancestor(owner,lt_region))lt_panic("unrelated result vector region");{strings}lt_result_vec_rehome(dest,owner,v->p);lt_result_vec_rehome(dest,owner,v);v->owner=dest;return v;}}')
            else:
                c.append(f'typedef struct {{ {ct} *p; size_t n,c; Region *owner; bool scratch; }} {v};')
            if e not in self.reuse:c.append(f'static {v} *lt_vec_new_{e}(void){{{v} *v=lt_alloc(sizeof(*v));*v=({v}){{.owner=lt_region}};return v;}}')
            if e in self.vec_fills:
                rt=TYPES['result<vec<'+e+'>>']
                c.append(f'static {rt} lt_vec_filled_{e}(I n,{ct} x){{if(n<0)return ({rt}){{.error=lt_s("negative vector length",22)}};if((uint64_t)n>(SIZE_MAX-sizeof(Block))/sizeof({ct}))return ({rt}){{.error=lt_s("vector allocation overflow",26)}};{v} *v=lt_vec_new_{e}();if(n){{v->n=v->c=(size_t)n;v->p=lt_resize_in(v->owner,NULL,v->n,sizeof({ct}));{copy}for(size_t i=0;i<v->n;i++)v->p[i]=x;}}return ({rt}){{.ok=true,.value=v}};}}')
            if e in self.reuse:continue
            c.append(f'static void lt_vec_push_{e}({v} *v,{ct} x){{if(v->n==v->c){{v->c=lt_grow(v->c);v->p=lt_builder_grow(v->owner,v->p,v->n,v->c,sizeof({ct}),&v->scratch);}}{copy}v->p[v->n++]=x;}}')
            access='#if defined(__GNUC__) || defined(__clang__)\n__attribute__((always_inline))\n#endif\nstatic inline ' if e=='i64' else 'static '
            c.append(f'{access}{ct} lt_vec_get_{e}({v} *v,I i){{if(i<0||(uint64_t)i>=v->n)lt_panic("vector index");return v->p[i];}}')
            c.append(f'{access}void lt_vec_set_{e}({v} *v,I i,{ct} x){{if(i<0||(uint64_t)i>=v->n)lt_panic("vector index");{copy}v->p[i]=x;}}')
            c.append(f'static I lt_vec_length_{e}({v} *v){{if(v->n>INT64_MAX)lt_panic("vector too large");return (I)v->n;}}')
            if 'vec<'+e+'>' in self.results and e not in owned_vecs:
                c.append(f'static {v} *lt_vec_result_escape_{e}(Region *dest,{v} *source){{if(!source)lt_panic("null owned vector result");if(pc_ancestor(source->owner,dest))return source;if(!pc_ancestor(dest,source->owner))lt_panic("unrelated vector result region");{v} *v=lt_alloc_in(dest,sizeof(*v));*v=({v}){{.owner=dest}};if(source->n){{v->p=lt_resize_in(dest,NULL,source->n,sizeof({ct}));v->n=v->c=source->n;for(size_t i=0;i<v->n;i++){{{ct} x=source->p[i];{copy}v->p[i]=x;}}}}return v;}}')
                c.append(result_decl('vec<'+e+'>'))
        c.extend(wire_vectors.generate(self,TYPES))
        c.extend(order_codegen.generate(self))
        c.extend(numeric_codegen.generate(self))
        c.extend(parts_codegen.generate(self))
        c.extend(position_codegen.generate(self))
        def mapcopies(t,z):
            if t in self.payload_enums:return payload_enums.escape(self,t,z,'m->owner',enum_symbol)
            if t=='__pc_env':return [f'{z}=lt___pc_promote(m->owner,{z});']
            if self.portal_frozen and t=='frozen_i64':return [f'{z}=pc_frozen_promote(m->owner,{z});']
            if t=='str':
                self.share_values=True
                return [f'{z}=lt_value_in(m->owner,{z});']
            return [q for f,ft in self.records.get(t,{}).items() for q in mapcopies(ft,z+'.m_'+f)]
        for e in sorted(self.maps):
            c.extend(map_codegen.emit(e,TYPES[e],''.join(mapcopies(e,'x')),map_fields[e],e in self.erased_maps,e in getattr(self,'range_maps',set()),e in getattr(self,'unordered_maps',set())))
        for e in sorted(getattr(self,'intmaps',())):
            c.extend(int_map_codegen.emit(e,TYPES[e],''.join(mapcopies(e,'x')),intmap_fields[e],e in self.erased_intmaps,e in getattr(self,'range_intmaps',set()),e in getattr(self,'unordered_intmaps',set())))
        if self.box_plan and self.box_plan.maps:
            import box_maps
            c.extend(box_maps.generate(self,TYPES,enum_symbol,result_decl))
        for payload in sorted(self.results):
            if self.box_plan and self.box_plan.map(payload):continue
            shape=map_storage.owned_shape(payload)
            if shape:
                erased=self.erased_intmaps if int_map_codegen.integer(payload) else self.erased_maps
                c.extend(map_storage.owned_result(payload,shape[0] in erased,fault_field))
        if self.share_values or any(op=='freeze' for op,_ in self.array_ops):
            c.insert(c.index('#include "runtime.h"')+1,SOURCE_CORE.joinpath('value_storage_short.h' if short_span_reuse else 'value_storage.h').read_text())
        if self.array_ops:c.append(arrays.runtime(self,TYPES,Error))
        if self.json_ops:c.append(json_codec.header(self,TYPES) if partition else json_codec.runtime(self,TYPES,False))
        if self.sqlite_used:
            if self.policy_module or partition:raise Error('SQLite requires ordinary monolithic build')
            c.insert(1,'#include "sqlite_runtime.h"')
            if getattr(self,'affected',False):c.insert(2,affected.SOURCE)
        if self.policy_used:
            if self.policy_module or partition:raise Error('live policy hosts require monolithic build')
            c.insert(1,'#include "policy_runtime.h"')
        if cell_maps or (self.reuse and reuse_codegen.BORROW):c.insert(0,'#define LT_CELL_BORROW 1')
        if partition:
            if self.stdin_used:raise Error('stdin streaming requires monolithic build')
            if self.directory_used:raise Error('directory metadata requires monolithic build')
            if self.portal_callables or self.portal_frozen:
                c.insert(c.index('#include '+chr(34)+'runtime.h'+chr(34))+1,portal_callable_widths.dag_runtime(PORTAL_DIR,self.fs))
            declarations=[f'{TYPES[r]} f_{n}(' + (','.join(TYPES[t] for _,t in p) or 'void') + ');' for n,p,r,_ in self.fs]
            # Exact emitter-owned inventory; consumers must not infer it by
            # parsing arbitrary C declarations from the common runtime.
            self.partition_prototypes=tuple((f'f_{f[0]}',d) for f,d in zip(self.fs,declarations))
            c += declarations
        else:
            c += [self.sigc(f)+';' for f in self.fs]
            if hasattr(self,'local_thunks'):c += [self.local_thunk_sig(key)+';' for key in self.local_thunks]
        if getattr(self,'math_used',False):c.insert(0,'#define LT_FINITE_MATH 1')
        if self.gzip_used:c.insert(0,'#define LT_GZIP_READER 1')
        if getattr(self,'gzip_encoder_used',False):c.insert(0,'#define LT_GZIP_ENCODER 1')
        if self.record_read_used:c.insert(0,'#define LT_RECORD_READ 1')
        if getattr(self,'inputs',False):c.insert(0,'#define LT_INPUTS 1')
        if self.regular_read_used:c.insert(0,'#define LT_REGULAR_READ 1')
        if self.task_used:c.insert(c.index('#include "runtime.h"')+1,'#include "runtime_task.h"')
        if self.parallel or self.task_used:c.insert(0,'#define LT_PARALLEL 1')
        for helper,(e,r,cb,read) in sorted(self.parallel.items()):
            if self.reference(r):
                if read or not self.plain_owned_record(e) or not self.plain_owned_record(r):raise Error("unsupported parallel owned result")
                c.append(task_codegen.generate_owned(helper,e,r,cb,TYPES,self.records))
                continue
            guard=' if(in->n>65536)lt_panic("parallel read job limit");\n' if read else ''
            worker_code=f'''typedef struct {{ GVec_{e} *in; GVec_{r} *out; size_t begin,end; }} LTJob_{helper};
static void *lt_worker_{helper}(void *raw){{
 LTJob_{helper} *j=raw;
 lt_thread_init();
 for(size_t i=j->begin;i<j->end;i++){{
  j->out->p[i]=f_{cb}(j->in->p[i]);
  lt_arena_end(&lt_root);
  lt_thread_init();
 }}
 lt_arena_end(&lt_root);lt_memory_audit();return NULL;
}}
static GVec_{r} *lt_parallel_{helper}(GVec_{e} *in,I workers){{
 if(workers<1||workers>8)lt_panic("parallel workers must be 1..8");
{guard} GVec_{r} *out=lt_vec_new_{r}();
 if(!in->n)return out;
 out->p=lt_resize_in(out->owner,NULL,in->n,sizeof({TYPES[r]}));out->n=out->c=in->n;
 size_t n=(size_t)workers;if(n>in->n)n=in->n;
 pthread_t threads[8];LTJob_{helper} jobs[8];
 size_t off=0;
 for(size_t k=0;k<n;k++){{
  size_t count=in->n/n+(k<in->n%n);
  jobs[k]=(LTJob_{helper}){{in,out,off,off+count}};off+=count;
  if(pthread_create(&threads[k],NULL,lt_worker_{helper},&jobs[k])){{
   for(size_t i=0;i<k;i++)pthread_join(threads[i],NULL);
   lt_panic("worker creation failed");
  }}
 }}
 for(size_t k=0;k<n;k++)if(pthread_join(threads[k],NULL))lt_panic("worker join failed");
 return out;
}}'''
            if r in self.enums or r in self.records:
                # Disjoint ordered result slots, dynamic scheduling for new POD maps.
                worker_code=worker_code.replace('size_t begin,end;', 'size_t *next;')
                worker_code=worker_code.replace('for(size_t i=j->begin;i<j->end;i++){', 'for(;;){ size_t i=__atomic_fetch_add(j->next,1,__ATOMIC_RELAXED); if(i>=j->in->n)break;')
                worker_code=worker_code.replace('size_t off=0;', 'size_t next=0;')
                worker_code=worker_code.replace('  size_t count=in->n/n+(k<in->n%n);\n  jobs[k]=(LTJob_'+helper+'){in,out,off,off+count};off+=count;', '  jobs[k]=(LTJob_'+helper+'){in,out,&next};')
            c.append(worker_code)
        if (self.faults and self.scoped) or any(self.reference(r) for _,r,_ in self.scoped.values()):
            import task_text
            c.append(task_text.header(self.faults))
        for h,(e,r,cb) in self.scoped.items():
            shape=getattr(self,'shared_tasks',{}).get(h)
            if self.faults or self.reference(r):c.append(task_text.generate(h,e,r,cb,TYPES,self.records,self.reuse,self.faults,shape,short_span_reuse))
            else:c.append(task_codegen.generate(h,e,r,cb,TYPES,shape))
        if partition:
            entry='int main(int argc,char **argv){lt_thread_init();lt_argc_=argc;lt_argv_=argv; I r=f_main(); if(fflush(stdout))lt_panic("flush failed"); if(r<0||r>255)lt_panic("invalid exit status"); lt_arena_end(&lt_root); lt_memory_audit(); return (int)r;}'
            if self.json_ops:entry=json_codec.runtime(self,TYPES,True)+entry
            if self.unicode_used:entry=unicode_codegen.runtime(self.unicode_used,True)+entry
            return '\n'.join(c)+'\n',dict((f[0],self.local_partition_body(f,body) if hasattr(self,'local_partition_body') else body.removeprefix('static ')) for f,body in zip(self.fs,bodies)),entry
        c += bodies
        if self.debug:c.append('#line 1 "<portal-generated>"')
        if self.policy_module:
            c.append('__attribute__((visibility("default"))) uint64_t portal_policy_abi(void){return UINT64_C(0x4c54503100000301);}')
            c.append('__attribute__((visibility("default"))) I portal_policy_eval(I a,I b,I c){lt_thread_init();lt_region=&lt_root;I r=f_policy(a,b,c);lt_arena_end(&lt_root);lt_memory_audit();return r;}')
        else:c.append('int main(int argc,char **argv){lt_thread_init();lt_argc_=argc;lt_argv_=argv; I r=f_main(); if(fflush(stdout))lt_panic("flush failed"); if(r<0||r>255)lt_panic("invalid exit status"); lt_arena_end(&lt_root); lt_memory_audit(); return (int)r;}')
        if getattr(self,'closed_program',False):
            # Select internal components from all emitted declarations, helpers
            # and bodies. Only compiler-generated C with direct identifiers is
            # eligible. Text literals may conservatively retain an extra part.
            unit='\n'.join(c)
            if 'lt_http_' not in unit and 'Http' not in unit:
                c[c.index('#include "runtime.h"')]='#include "runtime_base.h"'
            if self.portal_callables or any(marker in unit for marker in
                    ('PCNode','PCFrozen','PCField','pc_', 'lt_frozen_i64_')):
                index=next(i for i,line in enumerate(c)
                           if line in ('#include "runtime.h"','#include "runtime_base.h"'))
                c.insert(index+1,portal_callable_widths.dag_runtime(PORTAL_DIR,self.fs))
        elif self.portal_callables or self.portal_frozen:
            c.insert(c.index('#include "runtime.h"')+1,portal_callable_widths.dag_runtime(PORTAL_DIR,self.fs))
        if short_span_reuse:
            if getattr(self,'policy_used',False):raise Error('--short-span-reuse excludes live policy hosts')
            index=next(i for i,line in enumerate(c) if line in ('#include "runtime.h"','#include "runtime_base.h"'))
            c.insert(index,'#define LT_SHORT_SPAN_REUSE 1')
        return '\n'.join(c)+'\n' 
REQUIRED_C11=('-std=c11','-Werror=return-type','-Werror=implicit-function-declaration',)

def system_links(emitter,foreign,darwin=False):
    emitter=getattr(emitter,'link_view',emitter)
    return (['-lm'] if getattr(emitter,'math_used',False) else [])+(['-lz'] if emitter.gzip_used or getattr(emitter,'gzip_encoder_used',False) else [])+ffi_native.links({n:k for n,k in foreign.items() if k[0]!='local'})+((['-lsqlite3'] if darwin else ['-l:libsqlite3.so.0']) if emitter.sqlite_used else [])+(['-ldl'] if emitter.policy_used else [])

def main(load_program=None, *, check_dependencies=None, native_bundle=None, emitter_type=None, jobs=1, full_driver=None, source_guard=None):
    p=argparse.ArgumentParser(prog='portal compiler');p.add_argument('command',choices=['build','check','emit-c','build-policy','effects']);p.add_argument('source',type=pathlib.Path);p.add_argument('-o',type=pathlib.Path);p.add_argument('--opt',choices=['O0','O1','O2','O3','Os'],default='O2');p.add_argument('--cc',default='gcc');p.add_argument('--incremental-dir',type=pathlib.Path);p.add_argument('--short-span-reuse',action='store_true',help='experimental Linux x86_64 GNU monolithic immutable span profile');p.add_argument('--debug',action='store_true',help='native Linux debug symbols and statement source map (monolithic only)');p.add_argument('--source-root',type=pathlib.Path,help='opt-in local module root (defaults to entry directory)');p.add_argument('--fast-policy',action='store_true',help='opt-in compact scalar native policy lowering, fallback to ordinary runtime');p.add_argument('--allow-effects',help='optional comma-separated entry effect categories (or none)');p.add_argument('--local-header',type=pathlib.Path);p.add_argument('--local-object',type=pathlib.Path);p.add_argument('--local-library',choices=['curl'],action='append',default=[]);p.add_argument('--effects-report-out',type=pathlib.Path,help='emit-c only: atomically write the checked per-function effects JSON report to a NEW path');a=p.parse_args()
    try:
        src=a.source.resolve()
        root=a.source_root.resolve() if a.source_root is not None else src.parent
        if not root.is_dir() or not src.is_relative_to(root):
            raise Error("entry must be inside an existing source root")
        if a.short_span_reuse and (a.command not in ('build','check','emit-c') or a.incremental_dir is not None or a.debug or a.local_header or a.local_object or a.local_library):
            raise Error('--short-span-reuse requires direct monolithic build/check/emit-c without local native bindings or debug')
        if a.effects_report_out is not None and a.command!='emit-c':raise Error('--effects-report-out requires emit-c')
        if a.opt=='O1' and (a.command!='build' or a.incremental_dir is not None or a.debug):raise Error('O1 profile requires ordinary monolithic build')
        if a.fast_policy and a.command!='build-policy':raise Error('--fast-policy requires build-policy')
        if a.command=='build-policy' and (a.debug or a.incremental_dir is not None or not a.o):raise Error('build-policy requires -o NEW_MODULE.so and ordinary build')
        if a.command=='build-policy' and (a.local_header or a.local_object or a.local_library):raise Error('build-policy does not support local C bindings or host libraries')
        if a.incremental_dir is not None:
            if a.local_header or a.local_object or a.local_library:raise Error('local C bindings require ordinary monolithic build')
            if a.debug:raise Error('--debug requires monolithic build; incremental debug not qualified')
            if a.command!='build' or not a.o:raise Error('--incremental-dir requires build -o OUTPUT')
            target=detect_target(a.cc);target.incremental()
            from incremental import build
            # Use the same module resolver and generic specialization as the
            # default build. Concrete bodies carry their definition's source
            # span through both transformations; group them by that file.
            if native_bundle is not None:
                if not getattr(native_bundle,'prepared',False):raise Error('incremental native requires static preparation')
                native_bundle.target(target)
            foreign={};emitter=(emitter_type or Emit)((load_program or load_project)(src,root,foreign),foreign,
                opaque_resources=native_bundle.resources if native_bundle is not None else None)
            if native_bundle is not None:native_bundle.finalize()
            emitted=emitter.compile(partition=True)
            if getattr(emitter,'namespace_used',False) and (target.os,target.libc)!=('linux','gnu'):raise Error('namespace operations require Linux GNU target')
            if a.allow_effects is not None:effect_report.validate(effect_report.report(emitter,root),a.allow_effects,Error)
            modules={}
            for f in emitter.fs:
                origin=getattr(f,'source',None)
                if origin is None:raise Error('incremental function has no source module')
                path=pathlib.Path(origin).resolve()
                if not path.is_relative_to(root):raise Error('incremental function escapes source root')
                modules.setdefault(path.relative_to(root).as_posix(),[]).append(f[0])
            build(a,emitted,list(modules.items()),SOURCE_CORE,native_bundle=native_bundle,
                  native_unit='\n'.join(emitter.native_unit),jobs=jobs,
                  entry_module=src.relative_to(root).as_posix(),prototypes=emitter.partition_prototypes,source_guard=source_guard)
            return
        if a.short_span_reuse and native_bundle is not None:raise Error('--short-span-reuse excludes prepared native bundles')
        foreign={};emitter=(emitter_type or Emit)((load_program or load_project)(src,root,foreign),foreign,debug=a.debug,policy_module=a.command=='build-policy',diagnostics=a.command in ('check','build'),opaque_resources=native_bundle.resources if native_bundle is not None else None);emitter.short_span_reuse=a.short_span_reuse;text=emitter.compile()
        prepared=getattr(native_bundle,'prepared',False)
        if prepared:native_bundle.finalize()
        if a.command=='effects' or a.allow_effects is not None or a.effects_report_out is not None:
            report=effect_report.report(emitter,root)
            effect_report.validate(report,a.allow_effects,Error)
            if a.command=='effects':
                print(json.dumps(report,sort_keys=True));return
        local_files=[]
        if native_bundle is not None:
            if not emitter.local_foreign:raise Error("native manifest needs a local declaration")
            if a.local_header or a.local_object or a.local_library:raise Error("native manifest cannot be combined with local C flags")
            native_bundle.finalize()
        elif emitter.local_foreign:
            if not a.local_header or not a.local_object:raise Error('local C binding requires explicit --local-header and --local-object')
            local_files=[a.local_header.resolve(),a.local_object.resolve()]
            if any(not x.is_relative_to(root) or not x.is_file() for x in local_files) or local_files[0].suffix!='.h' or local_files[1].suffix!='.o':raise Error('local C header/object must be existing .h/.o files under source root')
        elif a.local_header or a.local_object or a.local_library:raise Error('local C files/libraries require local foreign declarations')
        if a.fast_policy:text,_=policy_fast.lower(text,emitter)
        if a.command=='emit-c':
            if a.effects_report_out is not None:
                with tempfile.TemporaryDirectory(prefix='.lt-effects-',dir=a.effects_report_out.parent) as td:
                    out=pathlib.Path(td)/'effects.json'
                    out.write_text(json.dumps(report,sort_keys=True)+'\n',encoding='utf-8')
                    os.link(out,a.effects_report_out)
            print(text,end='');return
        shared=native_bundle.shared if native_bundle is not None else None
        if shared is not None:
            if a.cc not in ('gcc','/usr/bin/gcc') or a.command=='build-policy':raise Error('shared native pilot supports installed GCC ordinary check/build only')
            a.cc='/usr/bin/gcc'
        target=detect_target(a.cc);features=target_features(emitter.fs)
        if a.short_span_reuse and target.triple not in ('x86_64-linux-gnu','x86_64-pc-linux-gnu'):raise Error('--short-span-reuse requires x86_64 Linux GNU target')
        if getattr(emitter,'position_buffer_read',False):features.add('regular-read')
        if prepared:native_bundle.target(target)
        if shared is not None and target.triple!='x86_64-linux-gnu':raise Error('shared native pilot supports Linux x86_64 GNU only')
        if any(k[0]!='local' for k in foreign.values()):features.add('foreign')
        if a.debug:features.add('debug')
        target.validate(features)
        check_driver = getattr(full_driver, 'check_target', None)
        if check_driver is not None:check_driver(target,features,emitter)
        if emitter.process_used and (target.os,target.libc)!=('linux','gnu'):raise Error('process_run requires Linux GNU target')
        if getattr(emitter,'namespace_used',False) and (target.os,target.libc)!=('linux','gnu'):raise Error('namespace operations require Linux GNU target')
        if emitter.gzip_used and (target.os,target.libc)!=('linux','gnu'):raise Error('gzip readers require Linux GNU target')
        if getattr(emitter,'gzip_encoder_used',False) and (target.os,target.libc)!=('linux','gnu'):raise Error('gzip encoder requires Linux GNU target')
        if emitter.stdin_used and not ((target.os=='linux' and target.libc=='gnu') or target.os=='darwin'):raise Error('stdin streaming requires Linux GNU or macOS target')
        if emitter.directory_used and not ((target.os=='linux' and target.libc=='gnu') or target.os=='darwin'):raise Error('directory metadata requires Linux GNU or macOS target')
        if emitter.csv_used and not ((target.os=='linux' and target.libc=='gnu') or target.os=='darwin'):raise Error('CSV streaming requires Linux GNU or macOS target')
        if emitter.task_used and (target.os!='linux' or target.libc!='gnu'):raise Error('structured tasks require Linux GNU target')
        if emitter.local_foreign and not ((target.os,target.libc)==('linux','gnu') or (target.os=='darwin' and target.triple.lower().startswith('arm64-apple-darwin'))):raise Error('local C binding requires Linux GNU or Darwin ARM64 target')
        if a.local_library and (target.os,target.libc)!=('linux','gnu'):raise Error('curl host linkage candidate requires Linux GNU')
        if any(k[0]=='curl' for k in foreign.values()) and (target.os,target.libc)!=('linux','gnu'):raise Error('HTTP client requires Linux GNU target')
        if emitter.sqlite_used and not ((target.os=='linux' and target.libc=='gnu') or target.os=='darwin'):raise Error('SQLite requires Linux GNU or macOS target')
        if (emitter.policy_used or emitter.policy_module) and (target.os!='linux' or target.libc!='gnu'):raise Error('live policy requires Linux GNU target')
        runtime_links=system_links(emitter,foreign,target.os=='darwin')
        if shared is not None and prepared:
            shared.add_runtime(runtime_links)
            runtime_links=[]
        with tempfile.TemporaryDirectory(prefix='ltb-') as d:
            c=pathlib.Path(d)/'program.c';c.write_text(text)
            staged=[]
            if native_bundle is not None:staged=native_bundle.stage(pathlib.Path(d))
            elif local_files:(pathlib.Path(d)/'lt_local_binding.h').write_bytes(local_files[0].read_bytes())
            base=[a.cc,*REQUIRED_C11,'-I',str(SOURCE_CORE),*target.compiler_flags,str(c)]
            if text.startswith('#define LT_PARALLEL 1'):base.append('-pthread')
            if a.command=='check':
                run_check(base,c,check_dependencies)
                if shared is not None:shared.recheck()
                if prepared:native_bundle.recheck()
                return
            if a.command=='build-policy':
                if a.o.suffix!='.so' or a.o.exists():raise Error('policy output must be a new .so path')
                with tempfile.TemporaryDirectory(prefix='.lt-policy-',dir=a.o.parent) as td:
                    out=pathlib.Path(td)/'module.so'
                    subprocess.run(base+['-'+a.opt,'-fPIC','-shared','-fvisibility=hidden','-s','-o',str(out)],check=True)
                    os.link(out,a.o)
                return
            if not a.o:raise Error("build requires -o OUTPUT")
            flags=['-O0','-g','-fno-omit-frame-pointer','-fno-inline','-no-pie','-DLT_DEBUG_SOURCE=1'] if a.debug else ['-'+a.opt,*target.link_flags]
            linkargs=([str(local_files[1])] if local_files else staged)+(['-lcurl'] if a.local_library else [])+runtime_links
            if prepared:
                with tempfile.TemporaryDirectory(prefix='.portal-native-link-',dir=a.o.absolute().parent) as td:
                    out=pathlib.Path(td)/'program';subprocess.run(base+flags+['-o',str(out)]+linkargs,check=True)
                    if shared is not None:shared.validate_output(out);shared.recheck()
                    native_bundle.recheck();os.replace(out,a.o)
            elif shared is None:
                if full_driver is None:
                    subprocess.run(base+flags+['-o',str(a.o)]+linkargs,check=True)
                else:
                    full_driver(base,flags,a.o,linkargs,c,target)
            else:
                # Publish only after final link metadata and installed dependency checks pass.
                with tempfile.TemporaryDirectory(prefix='.portal-shared-link-',dir=a.o.absolute().parent) as td:
                    out=pathlib.Path(td)/'program';subprocess.run(base+flags+['-o',str(out)]+linkargs,check=True)
                    shared.validate_output(out);shared.recheck();os.replace(out,a.o)
    except (Error,TargetError,OSError,ValueError,subprocess.CalledProcessError,RecursionError) as e:
        print('portal:',e,file=sys.stderr);sys.exit(1)
if __name__=='__main__':main()
