#ifndef CUPHEAD_BOOT_ASSET_LOADER_H
#define CUPHEAD_BOOT_ASSET_LOADER_H

#include <stdint.h>

#define CUP_BOOT_MUSIC_LOADER UINT32_C(0x020003af)
#define CUP_BOOT_ATLAS_LOADER UINT32_C(0x020003b2)
#define CUP_BOOT_TEXTURE_LOADER UINT32_C(0x020003b3)

typedef enum {
    CUP_BOOT_LOADER_FAULT=0,
    CUP_BOOT_LOADER_PUBLISHED=1,
    CUP_BOOT_LOADER_DUPLICATE_THROW=2
} CupBootLoaderAwake;

/* Exact AssetLoader<T>.Awake publication in each verified closed type.
 * DUPLICATE_THROW is the original managed exception edge, not successful
 * Awake and not replace-or-ignore. The lifecycle owner handles that edge. */
CupBootLoaderAwake cup_aot_boot_asset_loader_awake(uint32_t generation,unsigned char *receiver);

/* The original closed ldsfld, retaining a destroyed CLR wrapper until
 * replaced by a later successful Awake. No scene search or App singleton. */
int cup_aot_boot_asset_loader_current(uint32_t generation,uint32_t tag,unsigned char **);

/* Scoped service for invoking the actual loaded MusicLoader. This requires
 * a live receiver, unlike the raw field load above. Context is unused. */
int cup_aot_boot_music_loader_current(void *,unsigned char **);

#endif
