#ifndef CUPHEAD_STARTUP_PLATFORM_OWNER_3DS_H
#define CUPHEAD_STARTUP_PLATFORM_OWNER_3DS_H
#include <stdint.h>
#include <stddef.h>

typedef struct CupStartupPlatformOwner3ds {
    const struct CupStartupPlatformOwner3ds *owner;
    void *arena;
    uint32_t generation;
} CupStartupPlatformOwner3ds;

/* Single startup owner. The private builder/engine supplies its measured arena
 * and SDK command budget. No asset mounting, device audio, or scene is implied.
 * Turn this owner on before creating render targets. */
int cup_startup_platform_owner_3ds_open(CupStartupPlatformOwner3ds *,uint32_t arena_bytes,size_t commands);
/* Stop rendering and release all target/asset borrowers before closing. A
 * changed arena generation is an ownership violation and nothing is freed. */
int cup_startup_platform_owner_3ds_close(CupStartupPlatformOwner3ds *);
#endif
