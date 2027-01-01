"""Conservative scalar policy runtime selection after real compiler checking.
Every unsupported AST operation falls back to the ordinary runtime, not a
second parser or alternate language. Shared checked i64 helpers preserve errors.
"""
def eligible(emitter):
    if not emitter.policy_module or emitter.debug or emitter.foreign or emitter.enums or set(emitter.records)!=emitter.native_records:return False
    scalar={'i64','bool'};names={n for n,_,_,_ in emitter.fs}
    def expr(e):
        if e is None:return True
        k=e[0]
        if k in ('num','bool','name'):return True
        if k=='un':return expr(e[2])
        if k=='bin':return expr(e[2]) and expr(e[3])
        if k=='call':return e[1] in names and all(expr(a) for a in e[2])
        return False
    def block(ss):
        for s in ss:
            k=s[0]
            if k=='def':ok=s[3] in scalar and expr(s[4])
            elif k=='set':ok=expr(s[2])
            elif k=='if':ok=expr(s[1]) and block(s[2]) and block(s[3])
            elif k=='while':ok=expr(s[1]) and block(s[2])
            elif k in ('break','continue'):ok=True
            elif k in ('return','expr'):ok=expr(s[1])
            else:return False
            if not ok:return False
        return True
    return all(r in scalar|{'void'} and all(t in scalar for _,t in p) and block(b) for _,p,r,b in emitter.fs)

def lower(text,emitter):
    if not eligible(emitter):return text,False
    old='#include "runtime.h"'
    wrapper='lt_thread_init();lt_region=&lt_root;I r=f_policy(a,b,c);lt_arena_end(&lt_root);lt_memory_audit();return r;'
    if text.count(old)!=1 or text.count(wrapper)!=1:return text,False
    return text.replace(old,'#include "runtime_policy_scalar.h"',1).replace(wrapper,'return f_policy(a,b,c);',1),True
