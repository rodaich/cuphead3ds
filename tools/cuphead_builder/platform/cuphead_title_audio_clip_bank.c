#include "cuphead_title_audio_clip_bank.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
#include "cuphead_arena_fresh_internal.h"

#define MUSIC_LOADER UINT32_C(0x020003af)
/* Two 32-bit managed callback references, null for serialized clips.
 * The trailing identity slot is native-only and never exposed to CLR. */
#define CALLBACK_BYTES 8u
#define PAYLOAD 12u

static int live(const CupTitleAudioClipBank *b)
{
    return b && b->owner==b && b->generation && b->generation==cup_rt_generation() &&
        b->bundles==&cup_original_title_bundles && b->pcm==&cup_original_title_music_pcm &&
        b->pcm->count && b->pcm->count<=CUP_TITLE_AUDIO_CLIP_LIMIT;
}

int cup_title_audio_clip_bank_bind(CupTitleAudioClipBank *b,uint32_t generation)
{
    const CupTitleAudioClipType *t=&cup_original_title_audio_clip_type;
    const CupTitleBundleBank *music=&cup_original_title_bundles.banks[1];
    const CupTitleMusicPcmCatalog *pcm=&cup_original_title_music_pcm;
    if (!b || b->owner || b->generation || b->busy || b->completing || !generation || generation!=cup_rt_generation() ||
        t->serialized_class!=83u || t->game_element_ref<=0x01000000u || t->game_element_ref>0x01ffffffu ||
        t->clip_definition<=0x02000000u || t->clip_definition>0x02ffffffu ||
        t->object_definition<=0x02000000u || t->object_definition>0x02ffffffu ||
        music->loader_tag!=MUSIC_LOADER || !music->rows || !music->count ||
        music->count>CUP_TITLE_AUDIO_CLIP_LIMIT || !pcm->tracks ||
        !pcm->sources || pcm->count!=music->count) return 0;
    for (uint32_t i=0;i<music->count;++i) {
        const CupTitleAudioClipEntry *e=b->entries+i;
        if (e->handle || e->prepared.owner || e->prepared.generation ||
            e->prepared.source || e->prepared.track || e->prepared.preparing) return 0;
    }
    b->owner=b;
    b->bundles=&cup_original_title_bundles;
    b->pcm=pcm;
    b->generation=generation;
    return 1;
}

static const CupTitleAudioClipEntry *find(const CupTitleAudioClipBank *b,const unsigned char *clip)
{
    if (!live(b) || b->busy || !cup_rt_matches_payload(clip,CUP_TITLE_AUDIO_CLIP_HANDLE,PAYLOAD) ||
        !cup_u_is_known_object(clip,CUP_TITLE_AUDIO_CLIP_HANDLE) || cup_u_equal((unsigned char *)clip,0)) return 0;
    for (uint32_t k=0;k<CALLBACK_BYTES;++k) if (clip[k]) return 0;
    const uint32_t i=clip[CALLBACK_BYTES];
    if (i>=b->pcm->count || clip[9] || clip[10] || clip[11]) return 0;
    const CupTitleAudioClipEntry *e=b->entries+i;
    return e->handle==clip && e->prepared.owner==&e->prepared &&
        e->prepared.generation==b->generation && e->prepared.source==b->bundles->banks[1].rows+i &&
        e->prepared.track==b->pcm->tracks+i ? e:0;
}

typedef struct { uint32_t ordinal; unsigned char *handle; } Pending;
static int publish(unsigned char *const *objects,uint32_t n,void *ctx)
{
    Pending *p=ctx;
    if (n!=1u || p->ordinal>=CUP_TITLE_AUDIO_CLIP_LIMIT) return 0;
    unsigned char *o=objects[0];
    o[CALLBACK_BYTES]=(unsigned char)p->ordinal;
    if (!cup_u_register(o,o)) return 0;
    p->handle=o;
    return 1;
}

int cup_title_audio_clip_bank_load(CupTitleAudioClipBank *b,const CupTitleBundleRequest *request,
    const char *directory,const CupTitleMusicWorkspaces *work,unsigned char **out)
{
    if (!live(b) || b->busy || !request || !out || request->generation!=b->generation ||
        request->loader!=MUSIC_LOADER || request->ordinal>=b->pcm->count ||
        request->row!=b->bundles->banks[1].rows+request->ordinal) return 0;
    CupTitleAudioClipEntry *e=b->entries+request->ordinal;
    if (e->handle) {
        if (!find(b,e->handle)) return 0;
        *out=e->handle;
        return 1;
    }
    b->busy=1;
    const int checked=cup_title_music_prepare_fields(&e->prepared,request,b->bundles,b->pcm,directory,work,&e->fields);
    Pending p={request->ordinal,0};
    const CupArenaFreshSpec spec={CUP_TITLE_AUDIO_CLIP_HANDLE,PAYLOAD};
    if (checked!=CUP_NDSP_PCM16_OK || !live(b) ||
        !cup_rt_publish_fresh_batch(b->generation,&spec,1,publish,&p)) {
        *e=(CupTitleAudioClipEntry){0};
        b->busy=0;
        return 0;
    }
    e->handle=p.handle;
    b->busy=0;
    *out=p.handle;
    return 1;
}

int cup_title_audio_clip_bank_read(const CupTitleAudioClipBank *b,const unsigned char *clip,CupTitleAudioClipFields *out)
{
    const CupTitleAudioClipEntry *e=find(b,clip);
    if (!out || !e) return 0;
    *out=e->fields;
    return 1;
}

int cup_title_audio_clip_bank_matches(const CupTitleAudioClipBank *b,const CupTitleBundleRequest *r,
    const unsigned char *clip)
{
    const CupTitleAudioClipEntry *e=find(b,clip);
    return e && r && r->generation==b->generation && r->loader==MUSIC_LOADER &&
        r->ordinal<b->pcm->count && e==b->entries+r->ordinal && r->row==e->prepared.source;
}

static int attest(void *opaque,const unsigned char *clip,uint32_t generation,uint32_t type,
                  const CupTitleBundleRow *row)
{
    const CupTitleAudioClipBank *b=opaque;
    const CupTitleAudioClipEntry *e=find(b,clip);
    return e && generation==b->generation && type==CUP_TITLE_AUDIO_CLIP_HANDLE && row==e->prepared.source;
}

int cup_title_audio_clip_bank_bind_playback(CupTitleAudioClipBank *b,const unsigned char *clip,
    CupTitleMusicClipBinding *binding)
{
    const CupTitleAudioClipEntry *e=find(b,clip);
    return e && cup_title_music_bind_clip(binding,&e->prepared,clip,attest,b);
}
