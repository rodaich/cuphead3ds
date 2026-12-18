#include "cuphead_title_music_pcm.h"
#include <string.h>

#define AUDIO_LOADER UINT32_C(0x020003af)
#define UNITY_AUDIO_CLIP 83u

static uint32_t little32(const unsigned char *p)
{
    return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}

static uint64_t little64(const unsigned char *p)
{
    return (uint64_t)little32(p)|(uint64_t)little32(p+4)<<32;
}

static int string_extent(uint32_t bytes,CupTitleBundleReadObject read,void *reader,
    uint32_t field,uint32_t *length,uint32_t *next)
{
    unsigned char word[4];
    if (field>bytes || bytes-field<4u || read(reader,field,word,sizeof word)!=1) return 0;
    const uint32_t n=little32(word);
    if (n>4096u || n>bytes-field-4u) return 0;
    const uint32_t aligned=(n+3u)&~3u;
    if (aligned>bytes-field-4u) return 0;
    *length=n;
    *next=field+4u+aligned;
    return 1;
}

int cup_title_music_read_clip_fields(const CupTitleCabObject *object,CupTitleBundleReadObject read,
    void *reader,CupTitleAudioClipFields *out)
{
    /* Unity 2017.4 TPK class 83: each of the two strings is aligned to 4;
     * the paired leading bools and the three post-subsound bools follow
     * the same alignment rule. StreamedResource offsets are byte counts. */
    uint32_t name,source,fields_at,tail_at;
    unsigned char fields[32],tail[20];
    if (!object || !read || !out || object->class_id!=UNITY_AUDIO_CLIP || !object->path_id_bits ||
        !string_extent(object->bytes,read,reader,0,&name,&fields_at) ||
        object->bytes-fields_at<sizeof fields ||
        read(reader,fields_at,fields,sizeof fields)!=1 ||
        !string_extent(object->bytes,read,reader,fields_at+sizeof fields,&source,&tail_at) ||
        object->bytes-tail_at!=sizeof tail || read(reader,tail_at,tail,sizeof tail)!=1)
        return 0;
    const uint32_t length=little32(fields+16);
    const uint64_t offset=little64(tail),size=little64(tail+8);
    if ((length>UINT32_C(0x7f7fffff) && length!=UINT32_C(0x80000000)) ||
        fields[20]>1u || fields[21]>1u || fields[28]>1u || fields[29]>1u || fields[30]>1u ||
        size>UINT64_MAX-offset) return 0;
    *out=(CupTitleAudioClipFields){
        .name_bytes=name,.source_offset=fields_at+sizeof fields+4u,.source_bytes=source,
        .load_type=little32(fields),.channels=little32(fields+4),.rate=little32(fields+8),
        .bits_per_sample=little32(fields+12),.length_binary32=length,
        .subsound_index=little32(fields+24),.compression_format=little32(tail+16),
        .resource_offset=offset,.resource_size=size,.tracker=fields[20],.ambisonic=fields[21],
        .preload=fields[28],.background=fields[29],.legacy3d=fields[30]
    };
    return 1;
}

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
