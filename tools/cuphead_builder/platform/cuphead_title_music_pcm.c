#include "cuphead_title_music_pcm.h"
#include <string.h>

#define AUDIO_LOADER UINT32_C(0x020003af)
#define UNITY_AUDIO_CLIP 83u

static const CupTitleMusicPcmTrack *select_object(const CupTitleMusicPcmCatalog *pcm,
    const CupTitleBundleCatalog *original,uint32_t ordinal,const CupTitleBundleRow *r,
    const CupTitleCabObject *object)
{
    if (!pcm || !pcm->sources || !pcm->tracks || !pcm->count || pcm->count>64u ||
        ordinal>=pcm->count || !original || !r || !object || object->class_id!=UNITY_AUDIO_CLIP ||
        !object->path_id_bits || !object->bytes) return NULL;
    const CupTitleBundleBank *a=&pcm->sources->banks[1],*b=&original->banks[1];
    if (a->loader_tag!=AUDIO_LOADER || b->loader_tag!=AUDIO_LOADER ||
        a->count!=pcm->count || b->count!=pcm->count ||
        !a->rows || !b->rows || r!=b->rows+ordinal) return NULL;
    const CupTitleBundleRow *x=a->rows+ordinal;
    if (x->path_id_bits!=r->path_id_bits || r->path_id_bits!=object->path_id_bits ||
        !x->bytes || x->bytes!=r->bytes || x->location!=r->location ||
        !x->key || !r->key || !x->key_units || x->key_units>320u || x->key_units!=r->key_units ||
        !x->cab || !r->cab || strcmp(x->cab,r->cab) ||
        !x->bundle || !r->bundle || strcmp(x->bundle,r->bundle) ||
        memcmp(x->digest,r->digest,sizeof x->digest)) return NULL;
    for (uint32_t i=0;i<x->key_units;++i)
        if (x->key[i]!=r->key[i]) return NULL;
    const CupTitleMusicPcmTrack *track=pcm->tracks+ordinal;
    char name[]="music-0000.pcm16";
    name[8]=(char)('0'+ordinal/10u);
    name[9]=(char)('0'+ordinal%10u);
    if (!track->basename || strcmp(track->basename,name) || !track->disk || track->disk->clip_count!=1u)
        return NULL;
    return track;
}

const CupTitleMusicPcmTrack *cup_title_music_pcm_select(const CupTitleMusicPcmCatalog *pcm,
    const CupTitleBundleCatalog *original,uint32_t ordinal,const CupTitleBundleFile *bundle,
    const CupTitleCabObject *object)
{
    if (!bundle || !bundle->stream || bundle->loader_tag!=AUDIO_LOADER) return NULL;
    return select_object(pcm,original,ordinal,bundle->row,object);
}

typedef struct {
    const CupTitleMusicPcmCatalog *pcm;
    const CupTitleBundleCatalog *original;
    const CupTitleMusicPcmTrack *selected;
    uint32_t ordinal;
    CupTitleBundleVisitObject visit;
    void *context;
} CupTitleMusicSelection;

static int select_pcm(void *context,const CupTitleBundleRow *row,const CupTitleCabObject *object,
    CupTitleBundleReadObject read_bytes,void *reader)
{
    CupTitleMusicSelection *s=context;
    s->selected=select_object(s->pcm,s->original,s->ordinal,row,object);
    return s->selected && (!s->visit || s->visit(s->context,row,object,read_bytes,reader)==1);
}

const CupTitleMusicPcmTrack *cup_title_music_pcm_visit(const CupTitleMusicPcmCatalog *pcm,
    const CupTitleBundleCatalog *original,uint32_t ordinal,const uint16_t *key,uint32_t units,
    uint32_t location,const char *directory,const CupTitleMusicWorkspaces *w,
    CupTitleBundleVisitObject visit,void *context,CupTitleCabObjectWorkspace *measured)
{
    if (!pcm || !pcm->count || pcm->count>64u || ordinal>=pcm->count) return NULL;
    CupTitleMusicSelection selection={pcm,original,NULL,ordinal,visit,context};
    if (!cup_title_bundle_visit_object(original,AUDIO_LOADER,ordinal,key,units,location,directory,w,
            select_pcm,&selection,measured)) return NULL;
    return selection.selected;
}

const CupTitleMusicPcmTrack *cup_title_music_pcm_authenticate_measured(const CupTitleMusicPcmCatalog *pcm,
    const CupTitleBundleCatalog *original,uint32_t ordinal,const uint16_t *key,uint32_t units,
    uint32_t location,const char *directory,const CupTitleMusicWorkspaces *w,CupTitleCabObjectWorkspace *measured)
{
    return cup_title_music_pcm_visit(pcm,original,ordinal,key,units,location,directory,w,NULL,NULL,measured);
}

const CupTitleMusicPcmTrack *cup_title_music_pcm_authenticate(const CupTitleMusicPcmCatalog *pcm,
    const CupTitleBundleCatalog *original,uint32_t ordinal,const uint16_t *key,uint32_t units,
    uint32_t location,const char *directory,const CupTitleMusicWorkspaces *w)
{
    return cup_title_music_pcm_authenticate_measured(pcm,original,ordinal,key,units,location,directory,w,NULL);
}
