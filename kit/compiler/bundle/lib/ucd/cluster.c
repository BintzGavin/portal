/* UAX #29 rev. 43 default extended clusters. Start a new suffix at offset.
   Low 4 bits GCB, bit 4 Extended_Pictographic, bits 5-6 Indic conjunct. */
static bool uc_cluster(S s,I offset,I *out,S *err){
    if(offset<0 || (uint64_t)offset>s.n)UC_FAIL("grapheme offset outside string");
    size_t i=(size_t)offset;
    unsigned last=0,indic=0,pict=0,odd=0;
    while(i<s.n){
        size_t before=i;uint32_t c;
        if(!uc_read(s,&i,&c))UC_FAIL("invalid UTF-8");
        unsigned tag=uc_gcb(c),g=tag&15,ic=tag>>5,ep=tag&16;
        if(before!=(size_t)offset){
            bool join;
            if(last==UC_CR && g==UC_LF)join=true;
            else if((last>=UC_CR && last<=UC_Control)||(g>=UC_CR && g<=UC_Control))join=false;
            else if(last==UC_L && (g==UC_L||g==UC_V||g==UC_LV||g==UC_LVT))join=true;
            else if((last==UC_LV||last==UC_V) && (g==UC_V||g==UC_T))join=true;
            else if((last==UC_LVT||last==UC_T) && g==UC_T)join=true;
            else if(g==UC_Extend||g==UC_ZWJ||g==UC_SpacingMark||last==UC_Prepend)join=true;
            else if(indic==2 && ic==1)join=true;
            else if(pict==2 && ep)join=true;
            else join=odd && g==UC_Regional_Indicator;
            if(!join){i=before;break;}
        }
        if(ic==1)indic=1;
        else if(ic==2 && indic)indic=2;
        else if(ic!=3)indic=0;
        if(ep)pict=1;
        else if(pict==1 && g==UC_ZWJ)pict=2;
        else if(pict!=1 || g!=UC_Extend)pict=0;
        odd=g==UC_Regional_Indicator?!odd:0;
        last=g;
    }
    if(i>INT64_MAX)UC_FAIL("grapheme offset overflow");
    *out=(I)i;return true;
}
