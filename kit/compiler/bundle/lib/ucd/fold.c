static bool uc_casefold(S s,S *out,S *err){
    UcText t={0};size_t i=0;
    while(i<s.n){
        uint32_t c;
        if(!uc_read(s,&i,&c)){lt_release(t.v);UC_FAIL("invalid UTF-8");}
        if(c<128){uc_add(&t,c>=65 && c<=90?c+32:c);continue;}
        const UcMapping *m=uc_lookup(c,uc_fold,UC_LEN(uc_fold));
        if(!m)uc_add(&t,c);
        else for(unsigned j=0;j<m->len;j++)uc_add(&t,uc_fold_data[m->offset+j]);
    }
    *out=uc_emit(t);return true;
}
