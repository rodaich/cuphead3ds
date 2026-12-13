#include "cuphead_start_fx_payload_stdio.h"

static int file_size(void *ctx,uint32_t *out)
{
    CupStartFxPayloadFile *s=ctx;
    if (!s || s->owner!=s || !s->file || !out || fseek(s->file,0,SEEK_END)) return 0;
    long n=ftell(s->file);
    if (n<=0 || (unsigned long)n>CUP_START_FX_PAYLOAD_MAX) return 0;
    *out=(uint32_t)n;
    return 1;
}

static int file_read(void *ctx,uint32_t offset,void *out,uint32_t n)
{
    CupStartFxPayloadFile *s=ctx;
    return s && s->owner==s && s->file && out && n && offset<CUP_START_FX_PAYLOAD_MAX &&
        n<=CUP_START_FX_PAYLOAD_MAX-offset && !fseek(s->file,(long)offset,SEEK_SET) &&
        fread(out,1,n,s->file)==n;
}

int cup_start_fx_payload_file_open(CupStartFxPayloadFile *s,const char *path,CupStartFxPayloadIO *out)
{
    if (!s || s->owner || s->file || !path || !*path || !out) return 0;
    FILE *file=fopen(path,"rb");
    if (!file) return 0;
    s->owner=s;
    s->file=file;
    *out=(CupStartFxPayloadIO){s,file_size,file_read};
    return 1;
}

int cup_start_fx_payload_file_close(CupStartFxPayloadFile *s)
{
    if (!s || s->owner!=s || !s->file) return 0;
    int rc=fclose(s->file);
    s->file=NULL;
    /* This object is never reused while a previously bound bank can read it. */
    return rc==0;
}
