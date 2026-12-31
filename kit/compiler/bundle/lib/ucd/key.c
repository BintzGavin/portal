/* Unicode D145. Canonical ordering before folding matters e.g. U+0345.
   Keep scalars until both normalization passes have completed. */
static bool uc_key(S s,S *out,S *err){
    UcText first={0},key={0};
    size_t pos=0;
    while(pos<s.n){
        uint32_t c;
        if(!uc_read(s,&pos,&c)){lt_release(first.v);UC_FAIL("invalid UTF-8");}
        uc_expand(&first,c,false);
    }
    uc_order(&first);
    for(size_t i=0;i<first.n;i++){
        uint32_t c=first.v[i];
        if(c<128){uc_add(&key,c>=65 && c<=90?c+32:c);continue;}
        const UcMapping *m=uc_lookup(c,uc_fold,UC_LEN(uc_fold));
        /* A scalar left unchanged here was already fully decomposed. */
        if(!m)uc_add(&key,c);
        else for(unsigned j=0;j<m->len;j++)uc_expand(&key,uc_fold_data[m->offset+j],false);
    }
    lt_release(first.v);
    uc_order(&key);
    *out=uc_emit(key);return true;
}
