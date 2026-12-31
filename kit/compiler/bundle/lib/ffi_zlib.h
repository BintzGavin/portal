#ifndef LT_FFI_ZLIB_H
#define LT_FFI_ZLIB_H
/* Explicit audited adapter ABI. Inputs are borrowed immutable length-tagged
 * byte spans; output memory is owned by the current Portal lexical region.
 * Foreign pointers, callbacks, dynamic library paths, user-selected C symbols
 * and arbitrary linker flags are intentionally not part of this interface. */
#include <zlib.h>
#define LT_FFI_INPUT_MAX (64u*1024u*1024u)
#define LT_FFI_OUTPUT_MAX (64u*1024u*1024u)
#define LT_FFI_COMPRESS_MAX (16u*1024u*1024u)
static bool lt_ffi_error(S *error,const char *message){
    *error=lt_s(message,strlen(message));return false;
}
static bool lt_ffi_zlib_crc32(I seed,S data,I *out,S *error){
    if(seed<0||(uint64_t)seed>UINT32_MAX)return lt_ffi_error(error,"invalid checksum seed");
    if(data.n>LT_FFI_INPUT_MAX)return lt_ffi_error(error,"zlib input limit");
    const Bytef *p=data.n?data.p:(const Bytef*)"";
    *out=(I)crc32((uLong)seed,p,(uInt)data.n);return true;
}
static bool lt_ffi_zlib_adler32(I seed,S data,I *out,S *error){
    if(seed<0||(uint64_t)seed>UINT32_MAX)return lt_ffi_error(error,"invalid checksum seed");
    if(data.n>LT_FFI_INPUT_MAX)return lt_ffi_error(error,"zlib input limit");
    const Bytef *p=data.n?data.p:(const Bytef*)"";
    *out=(I)adler32((uLong)seed,p,(uInt)data.n);return true;
}
static bool lt_ffi_zlib_compress(S data,I level,S *out,S *error){
    if(level<-1||level>9)return lt_ffi_error(error,"invalid compression level");
    if(data.n>LT_FFI_COMPRESS_MAX)return lt_ffi_error(error,"zlib compression input limit");
    uLongf cap=compressBound((uLong)data.n);
    if(cap>LT_FFI_OUTPUT_MAX)return lt_ffi_error(error,"zlib output limit");
    Bytef *p=lt_alloc((size_t)cap);
    int rc=compress2(p,&cap,data.n?data.p:(const Bytef*)"",(uLong)data.n,(int)level);
    if(rc!=Z_OK){lt_release(p);return lt_ffi_error(error,"zlib compression failed");}
    p=lt_resize(p,(size_t)cap,1);*out=(S){p,(size_t)cap};return true;
}
static bool lt_ffi_zlib_uncompress(S data,I limit,S *out,S *error){
    if(limit<0||(uint64_t)limit>LT_FFI_OUTPUT_MAX)return lt_ffi_error(error,"invalid decompression limit");
    if(data.n>LT_FFI_INPUT_MAX)return lt_ffi_error(error,"zlib input limit");
    uLongf cap=limit?(uLongf)limit:1;uLong in=(uLong)data.n;
    Bytef *p=lt_alloc((size_t)cap);
    int rc=uncompress2(p,&cap,data.n?data.p:(const Bytef*)"",&in);
    if(rc!=Z_OK||cap>(uLongf)limit||in!=(uLong)data.n){
        lt_release(p);
        if(rc==Z_BUF_ERROR||cap>(uLongf)limit)return lt_ffi_error(error,"zlib output limit");
        return lt_ffi_error(error,"invalid zlib stream");
    }
    p=lt_resize(p,(size_t)cap,1);*out=(S){p,(size_t)cap};return true;
}
#endif
