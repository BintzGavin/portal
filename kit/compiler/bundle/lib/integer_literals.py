"""Shared integer-literal normalization for all source compiler editions."""
import re

# Read malformed prefixed literals as one token, so diagnostics can identify
# the entire literal instead of treating a bad digit as an unrelated name.
TOKEN=r'(?:0[xXbBoO][A-Za-z0-9_]*|[0-9][0-9_]*(?:u8|u16|u32|u64|i8|i16|i32)?)'
_RADIX={'x':(16,'[0-9a-fA-F]',16),'b':(2,'[01]',64),'o':(8,'[0-7]',22)}
def normalize(text,error):
    radix,digits,width=10,'[0-9]',19
    if len(text)>=2 and text[0]=='0' and text[1].lower() in _RADIX:
        radix,digits,width=_RADIX[text[1].lower()]
        text=text[2:]
    if not re.fullmatch(digits+'(?:_?'+digits+')*',text):
        raise error('invalid integer literal: use digits for its radix and single underscores between digits')
    significant=text.replace('_','').lstrip('0') or '0'
    # Bound the integer conversion before calling Python int(), even for
    # extremely long literals. A signed minimum magnitude is allowed here
    # and accepted only under the existing unary-minus rule.
    if len(significant)>width:
        raise error('i64 literal overflow')
    n=int(significant,radix)
    if n>1<<63:
        raise error('i64 literal overflow')
    return str(n)
