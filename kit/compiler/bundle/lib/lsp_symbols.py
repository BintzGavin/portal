"""Source locations and signatures for the compiler's explicit module syntax.

Incomplete buffers use the compiler lexer and type grammar, not a guessed set
of export names. Rename is deliberately limited to checked named projects.
"""
import pathlib,re,json
import portal_compiler
from generics import split_template

def tokens(s):
    return [m for m in portal_compiler.PAT.finditer(s) if m.lastgroup not in ('ws','com')]

def imports(s):
    ms=tokens(s);i=0;aliases={};flat=False
    while i<len(ms) and ms[i].group()=='use':
        if i+2>=len(ms) or ms[i+1].lastgroup!='str':break
        name=json.loads(ms[i+1].group())
        if ms[i+2].group()==';':flat=True;i+=3;continue
        if i+4>=len(ms) or ms[i+2].group()!='as' or ms[i+3].lastgroup!='id' or ms[i+4].group()!=';':break
        alias=ms[i+3].group()
        if alias in aliases:raise portal_compiler.Error('duplicate alias')
        aliases[alias]=name;i+=5
    return aliases,flat

def declarations(path,read,public=False):
    parser,(_,records,fs)=portal_compiler.parse_file(path,read)
    out={}
    for n,fields in records:
        if not public or n in parser.exports:
            if portal_compiler.enum_decl(fields):out[n]=(13,'enum '+n+' {'+'; '.join(v+'('+portal_compiler.payload_enums.unmark(t)+')' if portal_compiler.payload_enums.is_payload(t) else v for v,t in fields)+';}',None)
            else:out[n]=(22,'record '+n+' {'+'; '.join(f'{f}: {t}' for f,t in fields)+';}',fields)
    for n,params,r,_ in fs:
        base,_=split_template(n)
        if not public or base in parser.exports:
            out[base]=(3,'fn '+n+'('+', '.join(f'{v}: {t}' for v,t in params)+') -> '+r,None)
    return out

def builtins():
    out={n:(3,'fn '+n+'('+', '.join(args)+') -> '+r,None) for n,(args,r) in portal_compiler.BUILTINS.items()}
    from namespace_codegen import PATCH,PATCH_PARAMS,PATCH_RESULT
    out[PATCH]=(3,'fn '+PATCH+'('+', '.join(PATCH_PARAMS)+') -> '+PATCH_RESULT,None)
    return out

def local_types(prefix):
    """Explicitly typed params and let/var in currently open lexical blocks.

    The compiler's Parser.ty handles the qualified and nested type grammar.
    No inference, no variables declared in a closed/sibling block.
    """
    parser=portal_compiler.Parser(prefix);t=parser.t;scopes=[];pending=None;i=0
    while i<len(t)-1:
        v=t[i].value
        if v=='fn':
            pending={};j=i+2
            if t[j].value=='<':
                while j<len(t)-1 and t[j].value!='>':j+=1
                j+=1
            if j<len(t)-1 and t[j].value=='(':
                j+=1
                while j+2<len(t) and t[j].kind=='id' and t[j+1].value==':':
                    n=t[j].value;parser.i=j+2
                    try:pending[n]=parser.ty()
                    except portal_compiler.Error:break
                    j=parser.i
                    if t[j].value!=',':break
                    j+=1
        elif v=='{':
            scopes.append(pending or {});pending=None
        elif v=='}':
            if scopes:scopes.pop()
        elif v in ('let','var') and scopes and i+3<len(t) and t[i+1].kind=='id' and t[i+2].value==':':
            parser.i=i+3
            try:
                ty=parser.ty();j=parser.i
                # Scope begins after complete initializer and semicolon.
                while j<len(t)-1 and t[j].value not in (';','{','}'):j+=1
                if t[j].value==';':scopes[-1][t[i+1].value]=ty
            except portal_compiler.Error:pass
        i+=1
    return {n:ty for scope in scopes for n,ty in scope.items()}
