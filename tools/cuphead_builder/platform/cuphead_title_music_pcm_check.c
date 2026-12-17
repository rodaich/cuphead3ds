/* Private host verification executable, never a platform/game entry point. */
#include "cuphead_title_music_pcm.h"
#include "cuphead_sha256.h"

static unsigned char index_packed[512u<<10],index_raw[512u<<10];
static unsigned char block_packed[8u<<20],block_raw[8u<<20],metadata[8u<<20];
static unsigned char samples[CUP_NDSP_PCM16_MAX_SLOT_FRAMES*4u];

static int verify_pcm(const char *directory,const CupTitleMusicPcmTrack *track)
{
    const CupStagePcmDiskCatalog *disk=track->disk;
    if (!disk || !disk->clips || disk->clip_count!=1u || !disk->blocks ||
        !disk->bank_bytes || disk->bank_bytes>(64u<<20) || !disk->block_count ||
        disk->block_count>16384u) return 0;
    const CupStagePcmDiskClip *clip=disk->clips;
    if (clip->first_block || clip->block_count!=disk->block_count ||
        clip->rate<8000u || clip->rate>48000u || (clip->channels!=1u && clip->channels!=2u))
        return 0;
    char path[768];
    const int n=snprintf(path,sizeof path,"%s/%s",directory,track->basename);
    if (n<=0 || (size_t)n>=sizeof path) return 0;
    FILE *f=fopen(path,"rb");
    if (!f) return 0;
    uint32_t offset=0,frames=0;
    int ok=1;
    for (uint32_t i=0;i<disk->block_count;++i) {
        const CupStagePcmDiskBlock *b=disk->blocks+i;
        if (b->offset!=offset || !b->frames || b->frames>CUP_NDSP_PCM16_MAX_SLOT_FRAMES ||
            b->bytes!=b->frames*clip->channels*2u || b->bytes>disk->bank_bytes-offset ||
            fread(samples,1,b->bytes,f)!=b->bytes || !cup_sha256_matches(samples,b->bytes,b->digest)) {
            ok=0;
            break;
        }
        offset+=b->bytes;
        frames+=b->frames;
    }
    ok=ok && offset==disk->bank_bytes && frames==clip->frames && fgetc(f)==EOF && feof(f) && !ferror(f);
    return fclose(f)==0 && ok;
}

int main(int argc,char **argv)
{
    if (argc!=3) return 1;
    const CupTitleMusicWorkspaces w={{index_packed,sizeof index_packed},{index_raw,sizeof index_raw},
        {block_packed,sizeof block_packed},{block_raw,sizeof block_raw},{metadata,sizeof metadata}};
    const CupTitleBundleBank *bank=&cup_original_title_bundles.banks[1];
    if (!bank->rows || !bank->count || bank->count>64u ||
        bank->count!=cup_original_title_music_pcm.count) return 2;
    CupTitleCabObjectWorkspace max_cab={0};
    for (uint32_t i=0;i<bank->count;++i) {
        const CupTitleBundleRow *route=bank->rows+i;
        CupTitleCabObjectWorkspace sizes={0};
        const CupTitleMusicPcmTrack *track=cup_title_music_pcm_authenticate_measured(&cup_original_title_music_pcm,
            &cup_original_title_bundles,i,route->key,route->key_units,route->location,argv[1],&w,&sizes);
        if (!track) return 3;
        if (!verify_pcm(argv[2],track)) return 4;
        if (sizes.packed>max_cab.packed) max_cab.packed=sizes.packed;
        if (sizes.raw>max_cab.raw) max_cab.raw=sizes.raw;
        if (sizes.metadata>max_cab.metadata) max_cab.metadata=sizes.metadata;
    }
    printf("Original title music bank: tracks=%lu authenticated=true playback=false\n",(unsigned long)bank->count);
    printf("Original title music CAB reusable scratch: bytes=%lu\n",
        (unsigned long)(max_cab.packed+max_cab.raw+max_cab.metadata));
    return 0;
}
