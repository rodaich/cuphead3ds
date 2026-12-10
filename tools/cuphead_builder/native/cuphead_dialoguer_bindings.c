#include "cuphead_dialoguer_bindings.h"
#include "cuphead_delegate.h"

static int site_is_original(const CupDialoguerSubscription *s)
{
    if (!s || s->index>=CUP_DIALOGUER_SUBSCRIPTIONS) return 0;
    const uint32_t i=s->index;
    enum CupDialoguerHandlerShape shape=i==3u?CUP_DIALOGUER_TEXT_PHASE:
                                       i==7u?CUP_DIALOGUER_TWO_STRINGS:CUP_DIALOGUER_VOID;
    return s->handler==0x0600460du+3u*i && s->constructor==0x06004665u+4u*i &&
        s->add==0x0600464du+3u*i && s->delegate_type==CUP_DIALOGUER_DELEGATE_FIRST+i &&
        s->static_field==0x04004c62u+i && s->shape==shape;
}

static int bind(void *ctx,const CupDialoguerSubscription *site,unsigned char *events,unsigned char **out)
{
    (void)ctx;
    if (!out || !site_is_original(site)) return 0;
    unsigned char *leaf=cup_delegate_bind_dialoguer(site->delegate_type,events,site->handler);
    if (!leaf) return 0;
    *out=leaf;
    return 1;
}

static int combine(void *ctx,const CupDialoguerSubscription *site,
                   unsigned char *left,unsigned char *right,unsigned char **out)
{
    (void)ctx;
    return left && right && site_is_original(site) && cup_delegate_combine(site->delegate_type,left,right,out);
}

int cup_dialoguer_bind_authored_resource(void *ctx,int (*load_authored_data)(void *,unsigned char **))
{
    const CupDialoguerInitServices services={ctx,load_authored_data,bind,combine};
    return cup_dialoguer_bind_initialize_services(&services);
}
