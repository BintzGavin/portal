#ifndef LT_FFI_CRYPTO_H
#define LT_FFI_CRYPTO_H
/* Explicit trusted host adapter; OpenSSL provides the complete SHA-256
 * implementation. The language passes an immutable byte span and receives
 * exactly 32 region-owned raw digest bytes on success. */
#include <openssl/evp.h>
#define LT_FFI_SHA256_INPUT_MAX (64u*1024u*1024u)
static bool lt_ffi_crypto_sha256(S data,S *out,S *error){
    if(data.n>LT_FFI_SHA256_INPUT_MAX){
        *error=lt_s("sha256 input limit",sizeof("sha256 input limit")-1);
        return false;
    }
    unsigned char digest[EVP_MAX_MD_SIZE];unsigned int n=0;
    if(EVP_Digest(data.n?data.p:(const unsigned char*)"",data.n,digest,&n,EVP_sha256(),NULL)!=1||n!=32){
        *error=lt_s("sha256 digest failed",sizeof("sha256 digest failed")-1);
        return false;
    }
    *out=lt_copy_in(lt_region,(S){digest,n});
    return true;
}
#endif
