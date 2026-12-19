#include "cuphead_opening_targets_3ds.h"
#include <assert.h>

static _Alignas(128) uint32_t raw[CUP_OPENING_RT_BYTES/4],color[CUP_OPENING_RT_BYTES/4],
    depth[CUP_OPENING_RT_BYTES/4],other[CUP_OPENING_RT_BYTES/4];
static uint8_t surface[CUP_OPENING_RT_BYTES],rows[CUP_OPENING_RT_BYTES],screen[CUP_OPENING_SCANOUT_BYTES];
static unsigned char source,dest,cam,renderer,effect;
static uint32_t gen=7,world=3,revision=1;
static CupOriginalDeviceBoot boot;
static CupOpeningCameraInstance camera;
static CupOpeningCameraComponents actual={0};
static CupOpeningSurfaces3ds mount;
#define offscreen (mount.offscreen)
#define scanout (mount.scanout)
static CupOpeningTargetLease lease;

uint32_t cup_u_scene_membership_world_revision(uint32_t g) { return g==gen ? revision : 0; }
uint32_t cup_rt_generation(void) { return gen; }
uint32_t cup_u_scene_membership_world_epoch(uint32_t g) { return g==gen ? world : 0; }
uint32_t cup_rt_typeof(const unsigned char *p)
{ return p==&source || p==&dest ? CUP_U_OPENING_RENDER_TEXTURE : 0; }
int cup_opening_camera_instance_read(const CupOpeningCameraInstance *p,
    const CupBootRendererAwakeState *a,const CupBootRendererSetupLayout *l,CupOpeningCameraComponents *out)
{ (void)a;(void)l;if (p!=&camera) return 0;*out=actual;return 1; }

int main(void)
{
    C3D_RenderTarget target={0};
    target.frameBuf.colorBuf=color;target.frameBuf.depthBuf=depth;
    target.frameBuf.width=CUP_OPENING_RT_WIDTH;target.frameBuf.height=CUP_OPENING_RT_HEIGHT;
    target.frameBuf.colorFmt=GPU_RB_RGBA8;target.frameBuf.depthFmt=GPU_RB_DEPTH24_STENCIL8;
    offscreen=(CupOpeningOffscreen3ds){.owner=&offscreen,.camera=&camera,.target=&target,.linear=raw};
    scanout=(CupOpeningScanout3ds){.owner=&scanout,.scene=&boot.opening_frame,.camera=&camera,.bgr=screen};
    CupOpeningTargets3ds s={0};
    mount.owner=&mount;mount.generation=gen;mount.rows=mount.scratch=rows;mount.rows_bytes=sizeof rows;
    assert(cup_opening_targets_3ds_mount(&s,&boot,&mount,&lease));
    assert(mount.registry==&s && s.source_rows==rows);
    CupOpeningTargets3ds additional={0};CupOpeningTargetLease additional_lease={0};
    assert(!cup_opening_targets_3ds_mount(&additional,&boot,&mount,&additional_lease));
    assert(!additional.owner && !additional_lease.owner);
    CupOpeningRasterSurface dst={surface,400,240,1600,sizeof surface};
    assert(!cup_opening_targets_3ds_register(&s,world,1,&source,&dest,&dst));
    boot.owner=&boot;boot.generation=gen;boot.session.boot_epoch=world;
    boot.session.phase=CUP_ORIGINAL_BOOT_OPENING;
    boot.session.frame=1;boot.session.busy=1;
    camera.generation=gen;camera.epoch=world;
    actual=(CupOpeningCameraComponents){.camera=&cam,.renderer_camera=&renderer,.effect=&effect};
    assert(!cup_opening_targets_3ds_register(&s,world,1,&source,&cam,&dst));
    dst.rgba=(uint8_t *)color;
    assert(!cup_opening_targets_3ds_register(&s,world,1,&source,&dest,&dst));
    dst.rgba=rows;
    assert(!cup_opening_targets_3ds_register(&s,world,1,&source,&dest,&dst));
    dst.rgba=surface;
    dst.stride++;
    assert(!cup_opening_targets_3ds_register(&s,world,1,&source,&dest,&dst));
    dst.stride--;
    assert(!s.pair.revision && cup_opening_targets_3ds_register(&s,world,1,&source,&dest,&dst));
    assert(!cup_opening_targets_3ds_register(&s,world,1,&source,&dest,&dst));
    CupOpeningTargetPair out={0};
    assert(!cup_opening_targets_3ds_read(&s,&actual,gen,world,1,&out) && !out.revision);
    boot.opening_drawing=1;boot.session.busy=1;boot.session.frame=1;
    boot.opening_frame.busy=1;boot.opening_frame.last_frame=1;
    unsigned char *src=0,*dest_out=0;
    assert(cup_opening_target_lease_reserve(&lease,&actual,gen,world,1,&src,&dest_out));
    assert(src==&source && dest_out==&dest);
    assert(!cup_opening_targets_3ds_unmount(&s) && mount.registry==&s);
    const CupOpeningSceneTargets ticket={gen,world,1,&effect,src,dest_out};
    assert(cup_opening_target_lease_matches(&lease,&actual,&ticket));
    const CupOpeningCpuTicket cpu={gen,world,1,0,src,dest_out,&effect};
    CupOpeningRasterSurface fake=dst;fake.rgba=(uint8_t *)other;
    assert(!cup_opening_targets_3ds_output(&s,&cpu,&fake));
    assert(cup_opening_targets_3ds_output(&s,&cpu,&dst));
    target.frameBuf.colorBuf=other;
    assert(!cup_opening_targets_3ds_output(&s,&cpu,&dst));
    assert(!cup_opening_target_lease_matches(&lease,&actual,&ticket));
    target.frameBuf.colorBuf=color;
    dst.rgba=(uint8_t *)other;
    assert(!cup_opening_target_lease_matches(&lease,&actual,&ticket));
    dst.rgba=surface;
    offscreen.linear=other;
    assert(!cup_opening_target_lease_matches(&lease,&actual,&ticket));
    offscreen.linear=raw;
    ++boot.session.frame;
    assert(!cup_opening_target_lease_matches(&lease,&actual,&ticket));
    --boot.session.frame;
    assert(cup_opening_target_lease_matches(&lease,&actual,&ticket));
    ++revision; /* Same camera/epoch/frame and same buffer pointers; lease is stale. */
    assert(!cup_opening_target_lease_matches(&lease,&actual,&ticket));
    assert(!cup_opening_targets_3ds_output(&s,&cpu,&dst));
    boot.opening_frame.targets=ticket;
    CupOpeningRasterSurface borrowed={0};
    assert(!cup_opening_targets_3ds_plain_destination(&s,&boot.opening_frame.targets,&borrowed)
        && !borrowed.rgba);
    ++boot.session.frame;
    ++boot.opening_frame.last_frame;
    assert(!cup_opening_targets_3ds_register(&s,world,2,&source,&dest,&dst));
    cup_opening_target_lease_release(&lease,&ticket);
    assert(!lease.held.frame && !cup_opening_targets_3ds_output(&s,&cpu,&dst));
    assert(!cup_opening_targets_3ds_read(&s,&actual,gen,world,2,&out) && !out.revision);
    dst.rgba=(uint8_t *)other;
    assert(cup_opening_targets_3ds_register(&s,world,2,&dest,&source,&dst));
    assert(!cup_opening_targets_3ds_register(&s,world,2,&source,&dest,&dst));
    assert(cup_opening_target_lease_reserve(&lease,&actual,gen,world,2,&src,&dest_out));
    assert(src==&dest && dest_out==&source && s.pair.revision==2 && s.scene_revision==revision);
    const CupOpeningSceneTargets next={gen,world,2,&effect,src,dest_out};
    assert(!cup_opening_target_lease_matches(&lease,&actual,&ticket));
    assert(cup_opening_target_lease_matches(&lease,&actual,&next));
    ++world;
    assert(!cup_opening_target_lease_matches(&lease,&actual,&next));
    cup_opening_target_lease_release(&lease,&next);
    assert(!lease.held.frame);
    assert(!cup_opening_targets_3ds_unmount(&s));
    boot.opening_drawing=boot.session.busy=boot.opening_frame.busy=0;
    ++gen;
    assert(!cup_opening_targets_3ds_unmount(&s));
    --gen;
    assert(cup_opening_targets_3ds_unmount(&s) && !mount.registry && !s.owner && !lease.owner);
    assert(!cup_opening_target_lease_matches(&lease,&actual,&next));
    return 0;
}
