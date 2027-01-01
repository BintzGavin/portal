/* Fixed-length byte overwrite. Validate before touching any buffer byte.
   An empty patch at the exclusive end succeeds, without pointer arithmetic.
   No allocation, growth or partial result. */
static bool lt_buffer_patch(LB *b,I offset,S bytes,I *out,S *error){
 if(offset<0||bytes.n>PTRDIFF_MAX||(uint64_t)offset>(uint64_t)PTRDIFF_MAX-bytes.n||(uint64_t)offset>b->n||bytes.n>b->n-(size_t)offset){
  *error=lt_s("buffer patch range",18);return false;
 }
 if(bytes.n)memmove(b->p+(size_t)offset,bytes.p,bytes.n);
 *out=(I)bytes.n;return true;
}
