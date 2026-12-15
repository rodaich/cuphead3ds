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
    CupSpriteRendererAppearance presentation={1,0,0,0,0,0,{0x3f800000u,0x3f800000u,0x3f800000u,0x3f800000u}};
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
    if (!cup_rt_bind_arena(other,sizeof other) ||
        cup_u_project_orthographic_sprite(&projected,400,240,22,points,2,out) || out[0][0]!=7)
        return 12;
    return 0;
}
