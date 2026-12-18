#include "cuphead_sprite_projection.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_sprite_state.h"

static _Alignas(8) unsigned char arena[2048],other[512];

static unsigned char *make(uint32_t tag,uint32_t bytes,unsigned char *owner)
{
    unsigned char *p=cup_rt_new(tag,bytes);
    return p && cup_u_register(p,owner?owner:p) ? p : 0;
}

static unsigned char *asset_s,*asset_m;
static const unsigned char *resolve(void *ctx,uint32_t type,CupRenderObjectKey key)
{
    if (ctx || key.file!=2 || key.path_hi) return 0;
    if (type==CUP_U_SPRITE_ASSET && key.path_lo==9) return asset_s;
    if (type==CUP_U_MATERIAL_ASSET && key.path_lo==11) return asset_m;
    return 0;
}
static CupBoundSpriteLinks links;
static CupPicaSpriteVertex packet_vertices[3];
static CupPicaSpriteDraw packet;
static const uint32_t mesh_xyz[3][3]={{0x40000000u,0x40800000u,0},{0,0,0},{0x3f800000u,0,0}};
static uint32_t mesh_uv[3][2]={{0x3e800000u,0x3f400000u},{0,0x3f800000u},{0x3f800000u,0}};
static uint16_t mesh_indices[3]={0,2,1};
static const CupRenderObjectKey materials[]={{2,11,0}};
static const CupSpriteAuthoredLinks authored={{1,3,0},{2,9,0},materials,1u};
static const CupStageSpritePageRoute route={{1,3,0},{2,9,0},{4,5,0},{0,0,0}};
static CupOpeningPageMesh mesh={{1,3,0},{2,9,0},{2,11,0},{4,5,0,2},
                               mesh_xyz,mesh_uv,mesh_indices,3,3};

static int prepare_packet(CupSpriteOrthoProjection *view,uint64_t frame)
{
    return cup_u_prepare_opening_sprite_packet(view,frame,0x40000000u,&mesh,&route,&links,0,7,
                                               packet_vertices,3,&packet);
}

static int prepare_orthographic(CupSpriteOrthoProjection *view,uint64_t frame,uint32_t width)
{
    return cup_u_prepare_orthographic_sprite_packet(view,frame,width,240,&mesh,&route,&links,0,8,
                                                    packet_vertices,3,&packet);
}

static int check_packet(CupSpriteOrthoProjection *view)
{
    asset_s=cup_u_new_render_asset_identity(CUP_U_SPRITE_ASSET,mesh.sprite);
    asset_m=cup_u_new_render_asset_identity(CUP_U_MATERIAL_ASSET,mesh.material);
    if (!asset_s || !asset_m ||
        !cup_u_bind_sprite_links(&links,view->renderer,mesh.renderer,&authored,resolve,0) ||
        !prepare_packet(view,22) || packet.vertices!=packet_vertices ||
        packet.renderer!=view->renderer || packet.sprite!=asset_s || packet.material!=asset_m ||
        packet.order!=7 || packet.indices!=mesh_indices || packet.indices[1]!=2 ||
        packet.vertices[0].clip[0]!=2.0f || packet.vertices[0].uv[1]!=0.75f ||
        packet.vertices[0].color[1]!=0.5f)
        return 0;
    packet.order=77;
    packet_vertices[0].clip[0]=7.0f;
    if (prepare_packet(view,23)) return 0;
    mesh.page.path_lo++;
    if (prepare_packet(view,22)) return 0;
    mesh.page.path_lo--;
    mesh.material.path_lo++;
    if (prepare_packet(view,22)) return 0;
    mesh.material.path_lo--;
    mesh_indices[2]=3;
    if (prepare_packet(view,22)) return 0;
    mesh_indices[2]=1;
    mesh_uv[2][1]=0x3f800001u;
    if (prepare_packet(view,22) || packet.order!=77 || packet_vertices[0].clip[0]!=7.0f) return 0;
    mesh_uv[2][1]=0;
    if (!prepare_orthographic(view,22,400) || packet.order!=8 ||
        packet.vertices[0].clip[0]!=1.0f || packet.vertices[0].clip[1]!=0.5f ||
        packet.vertices[0].clip[2]!=-0.5f || packet.vertices[0].clip[3]!=1.0f ||
        packet.vertices[0].uv[1]!=0.75f || packet.vertices[0].color[1]!=0.5f)
        return 0;
    packet.order=77;
    packet_vertices[0].clip[0]=7.0f;
    if (prepare_orthographic(view,23,400) || prepare_orthographic(view,22,320)) return 0;
    view->world_to_gpu_clip[2][2]=0;
    if (prepare_orthographic(view,22,400)) return 0;
    view->world_to_gpu_clip[2][2]=0x3e000000u;
    unsigned char *owner=0;
    if (!cup_u_read_component_gameobject(view->camera,&owner) ||
        !cup_u_publish_gameobject_active_self(owner,0) || prepare_orthographic(view,22,400) ||
        !cup_u_publish_gameobject_active_self(owner,1) ||
        packet.order!=77 || packet_vertices[0].clip[0]!=7.0f)
        return 0;
    return 1;
}

int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *co=make(CUP_NATIVE_GAMEOBJECT,4,0),*ro=make(CUP_NATIVE_GAMEOBJECT,4,0);
    if (!co || !ro) return 2;
    unsigned char *c=make(CUP_NATIVE_CAMERA,cup_u_camera_payload_bytes(),co),
        *r=make(CUP_NATIVE_SPRITE_RENDERER,cup_u_sprite_renderer_payload_bytes(),ro),
        *ct=make(CUP_NATIVE_TRANSFORM,4,co),*rt=make(CUP_NATIVE_TRANSFORM,4,ro);
    if (!c || !r || !ct || !rt ||
        !cup_u_publish_transform_parent(ct,0,CUP_NATIVE_TRANSFORM) ||
        !cup_u_publish_transform_parent(rt,0,CUP_NATIVE_TRANSFORM) ||
        !cup_u_set_gameobject_layer(ro,17)) return 3;
    const CupTransformPoseWords cp={{0,0,0xc1200000u},{0,0,0,0x3f800000u},
                                     {0x3f800000u,0x3f800000u,0x3f800000u}};
    const CupTransformPoseWords rp={{0x41200000u,0x41a00000u,0x40800000u},{0,0,0,0x3f800000u},
                                     {0x40000000u,0xbf800000u,0x3f800000u}};
    const CupCameraAuthoredState settings={1,1,0x41000000u,0x42b40000u,0,0x42000000u,0,1u<<17};
    CupSpriteRendererAppearance presentation={1,0,0,0,0,0,{0x3f800000u,0x3f000000u,0x3f800000u,0x3f800000u}};
    CupSpriteOrthoProjection projected={
        cup_rt_generation(),400,240,22,c,ct,r,rt,settings,cp,rp,
        /* This fixture deliberately includes an observed shear; the runtime
         * must not reconstruct by multiplying the lossy Transform scale. */
        {{0x40000000u,0x3f000000u,0,0x41200000u},
         {0,0xbf800000u,0,0x41a00000u},{0,0,0x3f800000u,0x40800000u}},
        {{0x3e000000u,0,0,0xbf800000u},
         {0,0x3d800000u,0,0xbf000000u},{0,0,0x3e000000u,0xbf800000u}}
    };
    uint32_t points[][3]={{0x40000000u,0x40800000u,0},{0,0,0}};
    float out[][4]={{7,7,7,7},{7,7,7,7}};
    if (cup_u_project_orthographic_sprite(&projected,400,240,22,points,2,out) || out[0][0]!=7)
        return 4;
    if (!cup_u_publish_complete_world_pose(ct,&cp) || !cup_u_publish_complete_world_pose(rt,&rp) ||
        !cup_u_publish_camera_state(c,&settings) || !cup_u_publish_sprite_renderer_appearance(r,&presentation))
        return 5;
    if (!cup_u_project_orthographic_sprite(&projected,400,240,22,points,2,out) ||
        out[0][0]!=1.0f || out[0][1]!=0.5f || out[0][2]!=-0.5f || out[0][3]!=1.0f ||
        out[1][0]!=0.25f || out[1][1]!=0.75f || out[1][2]!=-0.5f || out[1][3]!=1.0f)
        return 6;
    out[0][0]=7;
    points[1][1]=0x7fc00000u;
    if (cup_u_project_orthographic_sprite(&projected,400,240,22,points,2,out) || out[0][0]!=7)
        return 7;
    points[1][1]=0;
    if (cup_u_project_orthographic_sprite(&projected,400,240,23,points,2,out) ||
        cup_u_project_orthographic_sprite(&projected,320,240,22,points,2,out) ||
        !cup_u_set_gameobject_layer(ro,0) ||
        cup_u_project_orthographic_sprite(&projected,400,240,22,points,2,out) ||
        !cup_u_set_gameobject_layer(ro,17)) return 8;
    projected.camera_transform=rt;
    if (cup_u_project_orthographic_sprite(&projected,400,240,22,points,2,out)) return 9;
    projected.camera_transform=ct;
    CupTransformPoseWords changed=cp;
    changed.position[0]=0x80000000u;
    if (!cup_u_publish_complete_world_pose(ct,&changed) ||
        cup_u_project_orthographic_sprite(&projected,400,240,22,points,2,out) ||
        !cup_u_publish_complete_world_pose(ct,&cp)) return 10;
    projected.world_to_gpu_clip[2][2]=0;
    if (cup_u_project_orthographic_sprite(&projected,400,240,22,points,2,out)) return 11;
    projected.world_to_gpu_clip[2][2]=0x3e000000u;
    CupOpeningSpriteAttributes attributes[2]={
        {{0x3e800000u,0x3f400000u},{0x3f800000u,0x3f000000u,0x3e800000u,0x3f800000u}},
        {{0,0x3f800000u},{0,0,0,0x3f800000u}}
    };
    CupPicaSpriteVertex pica[2];
    pica[0].clip[0]=7.0f;
    if (!cup_u_publish_gameobject_active_self(ro,0) ||
        cup_u_pack_opening_sprite_vertices(&projected,22,0x40000000u,points,attributes,2,pica) ||
        !cup_u_publish_gameobject_active_self(ro,1) ||
        cup_u_pack_opening_sprite_vertices(&projected,23,0x40000000u,points,attributes,2,pica) ||
        pica[0].clip[0]!=7.0f ||
        !cup_u_pack_opening_sprite_vertices(&projected,22,0x40000000u,points,attributes,2,pica) ||
        pica[0].clip[0]!=2.0f || pica[0].clip[1]!=-1.0f || pica[0].clip[2]!=-0.5625f ||
        pica[0].clip[3]!=1.0f || pica[0].uv[0]!=0.25f || pica[0].uv[1]!=0.75f ||
        pica[0].color[1]!=0.5f || pica[0].color[2]!=0.25f || pica[1].clip[0]!=2.5f)
        return 13;
    attributes[1].uv[0]=0x7fc00000u;
    pica[0].clip[0]=7.0f;
    if (cup_u_pack_opening_sprite_vertices(&projected,22,0x40000000u,points,attributes,2,pica) ||
        pica[0].clip[0]!=7.0f) return 14;
    const uint32_t g=cup_rt_generation();
    static CupSpriteOrthoProjection captured;
    captured.frame=99;
    if (!cup_u_publish_gameobject_active_self(co,0) ||
        cup_u_capture_opening_sprite_projection(g,22,c,ct,r,rt,0x40000000u,projected.sprite_local_to_world,&captured) ||
        captured.frame!=99 || !cup_u_publish_gameobject_active_self(co,1) ||
        cup_u_capture_opening_sprite_projection(g,22,c,rt,r,ct,0x40000000u,projected.sprite_local_to_world,&captured) ||
        cup_u_capture_opening_sprite_projection(g,22,c,ct,r,rt,0,projected.sprite_local_to_world,&captured) ||
        cup_u_capture_opening_sprite_projection(g+1,22,c,ct,r,rt,0x40000000u,projected.sprite_local_to_world,&captured) ||
        captured.frame!=99 ||
        !cup_u_capture_opening_sprite_projection(g,22,c,ct,r,rt,0x40000000u,projected.sprite_local_to_world,&captured) ||
        captured.sprite_local_to_world[0][1]!=0x3f000000u || captured.world_to_gpu_clip[0][0] ||
        captured.frame!=22 || captured.camera_transform!=ct || captured.renderer_transform!=rt ||
        cup_u_project_orthographic_sprite(&captured,400,240,22,points,2,out))
        return 16;
    attributes[1].uv[0]=0;
    if (!cup_u_pack_opening_sprite_vertices(&captured,22,0x40000000u,points,attributes,2,pica) ||
        pica[0].clip[0]!=2.0f || pica[1].clip[0]!=2.5f)
        return 17;
    if (!check_packet(&projected)) return 15;
    if (!cup_rt_bind_arena(other,sizeof other) ||
        cup_u_project_orthographic_sprite(&projected,400,240,22,points,2,out) || out[0][0]!=7)
        return 12;
    return 0;
}
