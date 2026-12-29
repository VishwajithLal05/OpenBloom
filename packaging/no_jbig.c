/* Stands in for libjbig in the Linux download. The image library inside tesserocr links to it for reading JBIG fax
   pictures, which OpenBloom never does, and libjbig is under the GPL, so it can't be passed on with an MIT app. */
#include <stdlib.h>
#define ABSENT(name) void name(void) { abort(); }
ABSENT(jbg_dec_free) ABSENT(jbg_dec_getimage) ABSENT(jbg_dec_getsize) ABSENT(jbg_dec_in) ABSENT(jbg_dec_init)
ABSENT(jbg_enc_free) ABSENT(jbg_enc_init) ABSENT(jbg_enc_out) ABSENT(jbg_newlen) ABSENT(jbg_strerror)
