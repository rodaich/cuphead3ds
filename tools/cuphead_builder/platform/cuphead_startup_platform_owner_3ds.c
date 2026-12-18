#include "cuphead_original_startup_provider_3ds.h"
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


enum { MOUNT_ATTACHING=1, MOUNT_ATTACHED, MOUNT_PARTIAL, MOUNT_DETACHING, MOUNT_DRAINED };

int cup_startup_provider_mount_3ds_open(CupStartupProviderMount3ds *m,CupOriginalDeviceBoot *boot,
    CupOriginalDeviceBootServices *services,uint32_t bytes,size_t commands,
    const CupStartupProviderMountOps3ds *ops)
{
    if (!m || m->owner || m->state || !boot || boot->owner || boot->attempted || boot->generation ||
        !services || !ops || !ops->attach || !ops->detach) return 0;
    m->owner=m;
    m->state=MOUNT_ATTACHING;
    m->boot=boot;
    m->services=services;
    m->ops=*ops;
    if (!cup_startup_platform_owner_3ds_open(&m->platform,bytes,commands)) {
        *m=(CupStartupProviderMount3ds){0};
        return 0;
    }
    *services=(CupOriginalDeviceBootServices){0};
    const uint32_t generation=m->platform.generation;
    const int ok=m->ops.attach(m->ops.context,boot,services,generation)==1 &&
        cup_rt_generation()==generation && !boot->owner && !boot->attempted && !boot->generation;
    m->state=ok?MOUNT_ATTACHED:MOUNT_PARTIAL;
    return ok;
}

int cup_startup_provider_mount_3ds_close(CupStartupProviderMount3ds *m,CupOriginalDeviceBoot *boot,
    CupOriginalDeviceBootServices *services)
{
    if (!m || !boot || !services) return 0;
    if (!m->owner && !m->state) return 1; /* SDK init never completed/already released */
    if (m->owner!=m || m->boot!=boot || m->services!=services ||
        !m->platform.generation || cup_rt_generation()!=m->platform.generation ||
        (m->state!=MOUNT_ATTACHED && m->state!=MOUNT_PARTIAL && m->state!=MOUNT_DRAINED))
        return 0;
    if (m->state!=MOUNT_DRAINED) {
        const uint32_t prior=m->state,g=m->platform.generation;
        m->state=MOUNT_DETACHING;
        const int drained=m->ops.detach(m->ops.context,boot,services,g);
        if (drained!=1 || cup_rt_generation()!=g) {
            m->state=prior;
            return 0;
        }
        *services=(CupOriginalDeviceBootServices){0};
        m->state=MOUNT_DRAINED;
    }
    if (!cup_startup_platform_owner_3ds_close(&m->platform)) return 0;
    *m=(CupStartupProviderMount3ds){0};
    return 1;
}
