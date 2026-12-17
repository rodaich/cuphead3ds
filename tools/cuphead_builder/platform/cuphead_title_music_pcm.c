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
