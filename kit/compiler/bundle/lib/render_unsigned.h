/* uint64_t needs at most 20 decimal digits and no sign. The caller owns
   exactly 20 bytes; S stores a length, not a trailing C terminator. */
static S lt_unsigned_decimal_span(char scratch[20],uint64_t n){
 char *end=scratch+20,*p=end;
 do {
  *--p=(char)('0'+n%10);
  n/=10;
 }while(n);
 return lt_s(p,(size_t)(end-p));
}
