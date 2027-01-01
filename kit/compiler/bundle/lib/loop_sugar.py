"""Lower counted integer loops into existing located lexical control flow."""
from source_locations import Located

def parse_range(parser):
    # Unique, unspellable source names keep cursor/limit separate from the
    # user iteration binding (which is immutable and scoped to the body).
    token=parser.tok()
    identity=parser.i
    parser.take('for')
    name=parser.ident()
    parser.take('in')
    parser.take('range')
    parser.take('(')
    start=parser.expr()
    parser.take(',')
    end=parser.expr()
    parser.take(')')
    body=parser.block()
    cursor=f'__g_range_cursor_{identity}'
    limit=f'__g_range_limit_{identity}'
    def at(node):
        return Located(node,parser.filename,token.line,token.column)
    # Bounds execute left to right once in a fresh ordinary lexical block.
    # Increment first, after binding the immutable current value, so break,
    # continue and any normal arena unwind retain their existing semantics.
    # The increment is safe even at I64_MAX: cursor is strictly below limit.
    loop=at(('while',('bin','<',('name',cursor),('name',limit)),[
        at(('def','let',name,'i64',('name',cursor))),
        at(('set',cursor,('bin','+',('name',cursor),('num','1')))),
        *body]))
    return ('if',('bool','true'),[
        at(('def','var',cursor,'i64',start)),
        at(('def','let',limit,'i64',end)),
        loop],[])
