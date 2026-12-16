#include "cuphead_startup_platform_owner_3ds.h"
#include "cuphead_object_arena.h"
#include <3ds/gfx.h>
#include <3ds/gpu/enums.h>
#include <3ds/gpu/shaderProgram.h>
#include <c3d/base.h>
#include <stdlib.h>

static CupStartupPlatformOwner3ds *exclusive;

int cup_startup_platform_owner_3ds_open(CupStartupPlatformOwner3ds *s,uint32_t bytes,size_t commands)
{
    if (!s || s->owner || s->arena || s->generation || exclusive ||
        cup_rt_generation() || bytes<16u || commands<16u || (commands&15u)) return 0;
    exclusive=s;
    void *arena=malloc(bytes);
    if (!arena) goto failed;
    gfxInitDefault();
    if (!C3D_Init(commands)) {
        gfxExit();
        free(arena);
        goto failed;
    }
    if (cup_rt_generation() || !cup_rt_bind_arena(arena,bytes)) {
        C3D_Fini();
        gfxExit();
        free(arena);
        goto failed;
    }
    *s=(CupStartupPlatformOwner3ds){s,arena,cup_rt_generation()};
    return 1;

failed:
    exclusive=NULL;
    return 0;
}

int cup_startup_platform_owner_3ds_close(CupStartupPlatformOwner3ds *s)
{
    if (!s || exclusive!=s || s->owner!=s ||
        !cup_rt_unbind_arena(s->arena,s->generation)) return 0;
    void *arena=s->arena;
    /* Stop further operations before calling SDK destructors. */
    *s=(CupStartupPlatformOwner3ds){0};
    C3D_Fini();
    gfxExit();
    free(arena);
    exclusive=NULL;
    return 1;
}
