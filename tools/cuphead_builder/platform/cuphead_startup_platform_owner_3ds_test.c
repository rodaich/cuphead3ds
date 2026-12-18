#include "cuphead_original_startup_provider_3ds.h"
#include "cuphead_object_arena.h"
#include <3ds/gfx.h>
#include <3ds/gpu/enums.h>
#include <3ds/gpu/shaderProgram.h>
#include <c3d/base.h>
#include <assert.h>

static CupStartupPlatformOwner3ds one,two;
static unsigned gfx,graphics,failed,init_gpu,close_gpu,close_gfx;
static const unsigned char *old;

void gfxInitDefault(void)
{
    assert(!gfx && !graphics && !cup_rt_generation());
    gfx=1;
}
void gfxExit(void)
{
    assert(gfx && !graphics);
    assert(!cup_startup_platform_owner_3ds_open(&two,1024,4096));
    ++close_gfx;
    gfx=0;
}
bool C3D_Init(size_t commands)
{
    assert(gfx && !graphics && commands==4096);
    assert(!cup_startup_platform_owner_3ds_open(&two,1024,4096));
    ++init_gpu;
    if (failed) return false;
    graphics=1;
    return true;
}
void C3D_Fini(void)
{
    assert(gfx && graphics);
    assert(!cup_rt_generation() && !cup_rt_typeof(old));
    assert(!cup_startup_platform_owner_3ds_close(&one));
    ++close_gpu;
    graphics=0;
}
static CupStartupProviderMount3ds mount;
static CupOriginalDeviceBoot boot,unexpected;
static CupOriginalDeviceBootServices services;
static unsigned attaching,detaching,asset_failure,lease_pending;

static int attach_assets(void *context,CupOriginalDeviceBoot *d,CupOriginalDeviceBootServices *v,uint32_t g);
static int detach_assets(void *context,CupOriginalDeviceBoot *d,CupOriginalDeviceBootServices *v,uint32_t g);
static const CupStartupProviderMountOps3ds ops={&mount,attach_assets,detach_assets};

static int attach_assets(void *context,CupOriginalDeviceBoot *d,CupOriginalDeviceBootServices *v,uint32_t g)
{
    assert(context==&mount && d==&boot && v==&services && !v->context && g==cup_rt_generation());
    assert(graphics && gfx && !d->attempted);
    ++attaching;
    assert(!cup_startup_provider_mount_3ds_open(&mount,d,v,1024,4096,&ops));
    assert(!cup_startup_provider_mount_3ds_close(&mount,d,v));
    v->context=context;
    old=cup_rt_new(0x02000001u,4);
    assert(old);
    return !asset_failure;
}
static int detach_assets(void *context,CupOriginalDeviceBoot *d,CupOriginalDeviceBootServices *v,uint32_t g)
{
    assert(context==&mount && d==&boot && v==&services && v->context==context && g==cup_rt_generation());
    assert(graphics && gfx && cup_rt_typeof(old)==0x02000001u);
    assert(!cup_startup_provider_mount_3ds_close(&mount,d,v));
    ++detaching;
    return !lease_pending;
}

int main(void)
{
    assert(!cup_startup_platform_owner_3ds_open(&one,8,4096));
    assert(!cup_startup_platform_owner_3ds_open(&one,1024,10));
    failed=1;
    assert(!cup_startup_platform_owner_3ds_open(&one,1024,4096));
    assert(init_gpu==1 && close_gfx==1 && !close_gpu && !cup_rt_generation());
    failed=0;
    assert(cup_startup_platform_owner_3ds_open(&one,1024,4096));
    uint32_t first=cup_rt_generation();
    assert(one.generation==first && first && graphics && gfx);
    old=cup_rt_new(0x02000001u,4);
    assert(old && cup_rt_typeof(old)==0x02000001u);
    assert(!cup_rt_unbind_arena(one.arena,first+1));
    assert(!cup_rt_unbind_arena(&two,first));
    assert(!cup_startup_platform_owner_3ds_close(&two));
    assert(!cup_startup_platform_owner_3ds_open(&two,1024,4096));
    assert(cup_startup_platform_owner_3ds_close(&one));
    assert(!one.owner && !cup_rt_new(0x02000001u,4) && !cup_rt_generation());
    assert(!cup_startup_platform_owner_3ds_close(&one));
    assert(close_gpu==1 && close_gfx==2);
    assert(cup_startup_platform_owner_3ds_open(&one,1024,4096));
    assert(cup_rt_generation()>first);
    old=cup_rt_new(0x02000001u,4);
    assert(old && cup_startup_platform_owner_3ds_close(&one));
    assert(!cup_rt_generation() && close_gpu==2 && close_gfx==3);
    failed=1;
    assert(!cup_startup_provider_mount_3ds_open(&mount,&boot,&services,1024,4096,&ops));
    assert(cup_startup_provider_mount_3ds_close(&mount,&boot,&services));
    assert(!attaching && !detaching && !cup_rt_generation());
    failed=0;
    asset_failure=1;
    assert(!cup_startup_provider_mount_3ds_open(&mount,&boot,&services,1024,4096,&ops));
    assert(attaching==1 && !detaching && graphics && services.context==&mount);
    assert(!cup_startup_provider_mount_3ds_close(&mount,&unexpected,&services));
    const uint32_t g=mount.platform.generation;
    const unsigned gpu_closed=close_gpu;
    lease_pending=1;
    assert(!cup_startup_provider_mount_3ds_close(&mount,&boot,&services));
    assert(detaching==1 && services.context==&mount && cup_rt_generation()==g &&
        close_gpu==gpu_closed && graphics && cup_rt_typeof(old)==0x02000001u);
    assert(!cup_startup_platform_owner_3ds_open(&two,1024,4096));
    lease_pending=0;
    assert(cup_startup_provider_mount_3ds_close(&mount,&boot,&services));
    assert(cup_startup_provider_mount_3ds_close(&mount,&boot,&services));
    assert(detaching==2 && !graphics && !cup_rt_generation() && !services.context);
    asset_failure=0;
    assert(cup_startup_provider_mount_3ds_open(&mount,&boot,&services,1024,4096,&ops));
    assert(attaching==2 && !boot.attempted && !boot.generation);
    assert(cup_startup_provider_mount_3ds_close(&mount,&boot,&services));
    assert(detaching==3 && !mount.owner && !graphics && !services.context);
    return 0;
}
