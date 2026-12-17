#include "cuphead_title_music_pcm.h"
#include <string.h>

#define AUDIO_LOADER UINT32_C(0x020003af)
#define UNITY_AUDIO_CLIP 83u

const CupTitleMusicPcmTrack *cup_title_music_pcm_select(const CupTitleMusicPcmCatalog *pcm,
    const CupTitleBundleCatalog *original,uint32_t ordinal,const CupTitleBundleFile *bundle,
    const CupTitleCabObject *object)
{
    if (!pcm || !pcm->sources || !pcm->tracks || !pcm->count || pcm->count>64u ||
        ordinal>=pcm->count || !original || !bundle || !bundle->stream ||
        bundle->loader_tag!=AUDIO_LOADER || !object || object->class_id!=UNITY_AUDIO_CLIP ||
        !object->path_id_bits || !object->bytes) return NULL;
    const CupTitleBundleBank *a=&pcm->sources->banks[1],*b=&original->banks[1];
    if (a->loader_tag!=AUDIO_LOADER || b->loader_tag!=AUDIO_LOADER ||
        a->count!=pcm->count || b->count!=pcm->count ||
        !a->rows || !b->rows || bundle->row!=b->rows+ordinal) return NULL;
    const CupTitleBundleRow *x=a->rows+ordinal,*r=bundle->row;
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

const CupTitleMusicPcmTrack *cup_title_music_pcm_authenticate_measured(const CupTitleMusicPcmCatalog *pcm,
    const CupTitleBundleCatalog *original,uint32_t ordinal,const uint16_t *key,uint32_t units,
    uint32_t location,const char *directory,const CupTitleMusicWorkspaces *w,CupTitleCabObjectWorkspace *measured)
{
    if (!pcm || !original || !w || !pcm->count || pcm->count>64u || ordinal>=pcm->count)
        return NULL;
    const CupTitleMusicWorkspaces work=*w;
    w=&work;
    const CupTitleMusicScratch spans[]={w->index_packed,w->index,w->block_packed,w->block,w->metadata};
    uintptr_t starts[5],ends[5];
    for (uint32_t i=0;i<5;++i) {
        starts[i]=(uintptr_t)spans[i].data;
        if (!starts[i] || !spans[i].capacity || spans[i].capacity>UINTPTR_MAX-starts[i]) return NULL;
        ends[i]=starts[i]+spans[i].capacity;
        for (uint32_t j=0;j<i;++j)
            if (starts[i]<ends[j] && starts[j]<ends[i]) return NULL;
    }
    CupTitleBundleFile file={0};
    if (!cup_title_bundle_open(&file,original,AUDIO_LOADER,ordinal,key,units,location,directory,
            w->index_packed.data,w->index_packed.capacity)) return NULL;
    CupTitleBundleCab cab={0};
    CupTitleCabObject object={0};
    const CupTitleMusicPcmTrack *selected=NULL;
    CupTitleCabObjectWorkspace needed={0};
    if (cup_title_bundle_locate_cab(&file,w->index_packed.data,w->index_packed.capacity,
            w->index.data,w->index.capacity,&cab) &&
        (!measured || (cup_title_cab_object_workspace(&cab,
            w->block_packed.data,w->block_packed.capacity,w->block.data,w->block.capacity,&needed) &&
            needed.metadata<=w->metadata.capacity && needed.packed<=w->block_packed.capacity &&
            needed.raw<=w->block.capacity)) &&
        cup_title_cab_find_object(&cab,w->metadata.data,measured?needed.metadata:w->metadata.capacity,
            w->block_packed.data,measured?needed.packed:w->block_packed.capacity,
            w->block.data,measured?needed.raw:w->block.capacity,&object))
        selected=cup_title_music_pcm_select(pcm,original,ordinal,&file,&object);
    if (!cup_title_bundle_close(&file) || !selected) return NULL;
    if (measured) *measured=needed;
    return selected;
}

const CupTitleMusicPcmTrack *cup_title_music_pcm_authenticate(const CupTitleMusicPcmCatalog *pcm,
    const CupTitleBundleCatalog *original,uint32_t ordinal,const uint16_t *key,uint32_t units,
    uint32_t location,const char *directory,const CupTitleMusicWorkspaces *w)
{
    return cup_title_music_pcm_authenticate_measured(pcm,original,ordinal,key,units,location,directory,w,NULL);
}
