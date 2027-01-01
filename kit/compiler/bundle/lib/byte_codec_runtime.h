/* RFC 4648 byte encodings. Immutable region-owned results; no locale or I/O.
 * Standard alphabet, obligatory padding as needed, canonical zero pad bits. */
static int lt_codec_b64_digit(unsigned char c){
 if(c>='A'&&c<='Z')return c-'A';
 if(c>='a'&&c<='z')return c-'a'+26;
 if(c>='0'&&c<='9')return c-'0'+52;
 if(c=='+')return 62;
 if(c=='/')return 63;
 return -1;
}
static S lt_codec_base64_encode(S in){
 static const unsigned char alphabet[]="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
 if(!in.n)return lt_s("",0);
 size_t groups=in.n/3+(in.n%3!=0);
 if(groups>(SIZE_MAX-sizeof(Block))/4)lt_panic("base64 output overflow");
 size_t n=groups*4;unsigned char *out=lt_alloc(n);
 size_t i=0,j=0;
 while(in.n-i>=3){
  unsigned a=in.p[i++],b=in.p[i++],c=in.p[i++];
  out[j++]=alphabet[a>>2];out[j++]=alphabet[((a&3)<<4)|(b>>4)];
  out[j++]=alphabet[((b&15)<<2)|(c>>6)];out[j++]=alphabet[c&63];
 }
 if(i<in.n){
  unsigned a=in.p[i++],b=i<in.n?in.p[i]:0;
  out[j++]=alphabet[a>>2];out[j++]=alphabet[((a&3)<<4)|(b>>4)];
  out[j++]=i<in.n?alphabet[(b&15)<<2]:'=';out[j]='=';
 }
 return (S){out,n};
}
static bool lt_codec_base64_decode(S in,S *out,S *error){
 if(!in.n){*out=lt_s("",0);return true;}
 if(in.n%4)goto invalid;
 size_t padding=(in.p[in.n-1]=='=')+(in.p[in.n-2]=='=');
 size_t payload=in.n-padding;
 for(size_t i=0;i<payload;i++)if(lt_codec_b64_digit(in.p[i])<0)goto invalid;
 if(padding==1&&(lt_codec_b64_digit(in.p[payload-1])&3))goto invalid;
 if(padding==2&&(lt_codec_b64_digit(in.p[payload-1])&15))goto invalid;
 /* Validated payload and padding before any allocation. */
 size_t n=(in.n/4)*3-padding;unsigned char *p=lt_alloc(n);
 size_t i=0,j=0;
 while(payload-i>=4){
  unsigned a=(unsigned)lt_codec_b64_digit(in.p[i++]);
  unsigned b=(unsigned)lt_codec_b64_digit(in.p[i++]);
  unsigned c=(unsigned)lt_codec_b64_digit(in.p[i++]);
  unsigned d=(unsigned)lt_codec_b64_digit(in.p[i++]);
  p[j++]=(unsigned char)((a<<2)|(b>>4));p[j++]=(unsigned char)((b<<4)|(c>>2));p[j++]=(unsigned char)((c<<6)|d);
 }
 if(padding){
  unsigned a=(unsigned)lt_codec_b64_digit(in.p[i++]);
  unsigned b=(unsigned)lt_codec_b64_digit(in.p[i++]);
  p[j++]=(unsigned char)((a<<2)|(b>>4));
  if(padding==1)p[j]=(unsigned char)((b<<4)|((unsigned)lt_codec_b64_digit(in.p[i])>>2));
 }
 *out=(S){p,n};return true;
 invalid:*error=lt_s("invalid base64",14);return false;
}
static int lt_codec_hex_digit(unsigned char c){
 if(c>='0'&&c<='9')return c-'0';
 if(c>='A'&&c<='F')return c-'A'+10;
 if(c>='a'&&c<='f')return c-'a'+10;
 return -1;
}
static S lt_codec_hex_encode(S in){
 static const unsigned char alphabet[]="0123456789abcdef";
 if(!in.n)return lt_s("",0);
 if(in.n>(SIZE_MAX-sizeof(Block))/2)lt_panic("hex output overflow");
 size_t n=in.n*2;unsigned char *p=lt_alloc(n);
 for(size_t i=0;i<in.n;i++){unsigned c=in.p[i];p[2*i]=alphabet[c>>4];p[2*i+1]=alphabet[c&15];}
 return (S){p,n};
}
static bool lt_codec_hex_decode(S in,S *out,S *error){
 if(!in.n){*out=lt_s("",0);return true;}
 if(in.n%2)goto invalid;
 for(size_t i=0;i<in.n;i++)if(lt_codec_hex_digit(in.p[i])<0)goto invalid;
 size_t n=in.n/2;unsigned char *p=lt_alloc(n);
 for(size_t i=0;i<n;i++)p[i]=(unsigned char)((lt_codec_hex_digit(in.p[2*i])<<4)|lt_codec_hex_digit(in.p[2*i+1]));
 *out=(S){p,n};return true;
 invalid:*error=lt_s("invalid hex",11);return false;
}
