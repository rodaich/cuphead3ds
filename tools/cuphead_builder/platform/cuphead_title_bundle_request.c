#include "cuphead_title_bundle_request.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"

int cup_title_bundle_resolve_request(const CupTitlePreloadNames *names,const CupTitleBundleCatalog *catalog,
    uint32_t loader,const unsigned char *key,const unsigned char *option,CupTitleBundleRequest *out)
{
    const uint32_t atlas=UINT32_C(0x020003b2),music=UINT32_C(0x020003af);
    uint32_t n,length;
    if (!out || !names || !catalog || (loader!=atlas && loader!=music) ||
        catalog->banks[0].loader_tag!=atlas || catalog->banks[1].loader_tag!=music ||
        !cup_rt_matches_payload(option,CUP_START_ASSET_OPTION,8u) ||
        !cup_title_preload_names_ordinal(names,loader,key,&n) ||
        !cup_rt_string_length(key,&length)) return 0;
    /* Original None() has enum 0 and no AssetLoadContext. */
    for (unsigned i=0;i<8u;++i) if (option[i]) return 0;
    const uint32_t i=(loader==music);
    const CupTitleBundleBank *bank=catalog->banks+i;
    if (!bank->rows || bank->count!=names->catalog->rows[i].count || n>=bank->count) return 0;
    const CupTitleBundleRow *row=bank->rows+n;
    if (!row->key || row->key_units!=length || !length || length>160u || row->location>1u) return 0;
    for (uint32_t j=0;j<length;++j) {
        uint16_t unit;
        if (!cup_rt_string_char_at(key,j,&unit) || row->key[j]!=unit) return 0;
    }
    *out=(CupTitleBundleRequest){row,loader,n,names->generation};
    return 1;
}
