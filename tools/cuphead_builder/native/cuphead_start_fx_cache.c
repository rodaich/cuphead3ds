#include "cuphead_start_fx_cache.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"

static int key_ok(const unsigned char *key)
{
    static const uint16_t name[]={'s','c','r','e','e','n','_','f','x'};
    uint32_t count=0;
    if (!cup_rt_string_length(key,&count) || count!=9u) return 0;
    for (uint32_t i=0;i<count;++i) {
        uint16_t u=0;
        if (!cup_rt_string_char_at(key,i,&u) || u!=name[i]) return 0;
    }
    return 1;
}

static int hash_ok(const char *s)
{
    if (!s) return 0;
    for (uint32_t i=0;i<64u;++i)
        if (!((s[i]>='0' && s[i]<='9') || (s[i]>='a' && s[i]<='f'))) return 0;
    return !s[64];
}

static uint32_t word(const unsigned char *p)
{
    return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}

static int live(const CupStartFxTextureCache *s,const unsigned char *key,unsigned char **out)
{
    return s && out && s->generation && s->generation==cup_rt_generation() &&
        !s->busy && s->plan && key_ok(key);
}

int cup_start_fx_bind(CupStartFxTextureCache *s,uint32_t g,const CupStartFxTexturePlan *plan,
                      const CupStartFxTextureInput *input)
{
    if (!s || !g || g!=cup_rt_generation() || s->generation || s->busy || s->plan || s->cached ||
        !plan || !plan->order || !plan->count || plan->count>CUP_START_FX_ORDER_MAX ||
        !hash_ok(plan->bundle_sha256) || !input || !input->open || !input->get) return 0;
    for (uint32_t i=0;i<plan->count;++i) {
        const CupStartFxTextureId *r=plan->order+i;
        if (!r->cab || !*r->cab || !r->path || !r->width || r->width>32768u ||
            !r->height || r->height>32768u || !r->mips || r->mips>32u) return 0;
    }
    s->plan=plan;
    s->input=*input;
    s->generation=g;
    return 1;
}

int cup_start_fx_get_cached(void *opaque,const unsigned char *key,unsigned char **out)
{
    CupStartFxTextureCache *s=opaque;
    uint32_t n=0;
    if (!live(s,key,out) || !cup_rt_read_mapped_array_count(s->cached,CUP_START_FX_TEXTURES,4,0,&n) ||
        n!=s->plan->count) return 0;
    *out=s->cached;
    return 1;
}

int cup_start_fx_load_retained(void *opaque,const unsigned char *key,unsigned char **out)
{
    CupStartFxTextureCache *s=opaque;
    if (!live(s,key,out)) return 0;
    if (s->cached) return cup_start_fx_get_cached(s,key,out);
    const uint32_t g=s->generation;
    const CupStartFxTexturePlan *plan=s->plan;
    const CupStartFxTextureInput in=s->input;
    s->busy=1u;
    unsigned char *array=0;
    if (!in.open(in.context,plan->bundle_sha256) || g!=cup_rt_generation() ||
        !(array=cup_rt_new_mapped_array(CUP_START_FX_TEXTURES,plan->count,4,0))) goto failed;
    for (uint32_t i=0;i<plan->count;++i) {
        unsigned char *texture=0;
        if (!in.get(in.context,plan->order+i,&texture) || g!=cup_rt_generation() ||
            cup_rt_typeof(texture)!=CUP_START_FX_TEXTURE) goto failed;
        for (uint32_t k=0;k<i;++k) {
            const unsigned char *prior=cup_rt_array_reference_slot(array,CUP_START_FX_TEXTURES,k);
            if (!prior || (unsigned char *)(uintptr_t)word(prior)==texture) goto failed;
        }
        unsigned char *slot=cup_rt_array_reference_slot(array,CUP_START_FX_TEXTURES,i);
        if (!slot || !cup_rt_store_ref(slot,texture,CUP_START_FX_TEXTURE)) goto failed;
    }
    s->cached=array;
    s->busy=0;
    *out=array;
    return 1;
failed:
    s->busy=0;
    return 0;
}
