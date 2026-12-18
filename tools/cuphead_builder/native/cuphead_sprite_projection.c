#include "cuphead_sprite_projection.h"
#include "cuphead_opening_camera_projection.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_sprite_state.h"

static float f32(uint32_t word)
{
    _Static_assert(sizeof(float)==sizeof(uint32_t),"binary32 graphics ABI");
    union { uint32_t word; float number; } u;
    u.word=word;
    return u.number;
}

static int bounded(float x)
{
    /* PICA float24 finite exponent range. Compare bits so NaN and infinity
     * cannot pass due to a later graphics target's float comparison flags. */
    union { uint32_t word; float number; } u;
    u.number=x;
    return (u.word&0x7fffffffu)<0x5f800000u;
}

static float mul(float a,float b) { volatile float f=a*b; return f; }
static float add(float a,float b) { volatile float f=a+b; return f; }

static int affine_matrix(const uint32_t m[3][4])
{
    for (unsigned row=0;row<3;++row) {
        uint32_t xyz=0;
        for (unsigned col=0;col<4;++col) {
            if (!bounded(f32(m[row][col]))) return 0;
            if (col<3) xyz|=m[row][col]&0x7fffffffu;
        }
        if (!xyz) return 0;
    }
    return 1;
}

static float axis(const uint32_t row[4],const float v[3])
{
    return add(add(add(mul(f32(row[0]),v[0]),mul(f32(row[1]),v[1])),
                   mul(f32(row[2]),v[2])),f32(row[3]));
}

static int same_pose(const CupTransformPoseWords *a,const CupTransformPoseWords *b)
{
    for (unsigned i=0;i<3;++i)
        if (a->position[i]!=b->position[i] || a->scale[i]!=b->scale[i])
            return 0;
    for (unsigned i=0;i<4;++i)
        if (a->rotation[i]!=b->rotation[i])
            return 0;
    return 1;
}

static int exact_owner_pose(const unsigned char *component,const unsigned char *transform,
                            const CupTransformPoseWords *expected,unsigned char **owner)
{
    unsigned char *who=0,*transform_owner=0;
    CupTransformPoseWords pose;
    if (!cup_u_read_component_gameobject(component,&who) ||
        !cup_u_read_component_gameobject(transform,&transform_owner) || transform_owner!=who ||
        !cup_u_read_complete_world_pose(transform,&pose) || !same_pose(&pose,expected))
        return 0;
    *owner=who;
    return 1;
}

static int camera_matches(const CupCameraAuthoredState *a,const CupCameraAuthoredState *b)
{
    return a->enabled==1 && a->orthographic==1 && a->enabled==b->enabled &&
        a->orthographic==b->orthographic && a->orthographic_size==b->orthographic_size &&
        a->fov==b->fov && a->near_clip==b->near_clip && a->far_clip==b->far_clip &&
        a->depth==b->depth && a->culling_mask==b->culling_mask &&
        f32(a->orthographic_size)>0.0f && f32(a->near_clip)<f32(a->far_clip);
}

static int calculate(const CupSpriteOrthoProjection *p,const uint32_t point[3],float result[3])
{
    float local[3],world[3];
    for (unsigned i=0;i<3;++i) {
        local[i]=f32(point[i]);
        if (!bounded(local[i])) return 0;
    }
    for (unsigned i=0;i<3;++i) {
        world[i]=axis(p->sprite_local_to_world[i],local);
        if (!bounded(world[i])) return 0;
    }
    for (unsigned i=0;i<3;++i) {
        result[i]=axis(p->world_to_gpu_clip[i],world);
        if (!bounded(result[i])) return 0;
    }
    return 1;
}

static int snapshot(const CupSpriteOrthoProjection *p,uint32_t width,uint32_t height,uint64_t frame)
{
    CupCameraAuthoredState camera;
    CupSpriteRendererAppearance sprite;
    unsigned char *scope=0;
    uint32_t layer;
    return p && p->generation && p->generation==cup_rt_generation() &&
        frame && frame==p->frame && width && width==p->width && height && height==p->height &&
        cup_u_read_camera_state(p->camera,&camera) && camera_matches(&camera,&p->camera_state) &&
        exact_owner_pose(p->camera,p->camera_transform,&p->camera_pose,&scope) &&
        cup_u_read_sprite_renderer_appearance(p->renderer,&sprite) && sprite.enabled==1 &&
        exact_owner_pose(p->renderer,p->renderer_transform,&p->renderer_pose,&scope) &&
        cup_u_read_gameobject_layer(scope,&layer) && layer<32u &&
        (camera.culling_mask&(UINT32_C(1)<<layer)) && affine_matrix(p->sprite_local_to_world);
}

int cup_u_capture_opening_sprite_projection(uint32_t generation,uint64_t frame,
    const unsigned char *camera,const unsigned char *camera_transform,
    const unsigned char *renderer,const unsigned char *renderer_transform,
    uint32_t aspect_binary32,const uint32_t (*observed_local_to_world)[4],
    CupSpriteOrthoProjection *out)
{
    if (!out || !observed_local_to_world || !generation || generation!=cup_rt_generation() ||
        !frame || !camera || !camera_transform || !renderer || !renderer_transform ||
        !affine_matrix(observed_local_to_world)) return 0;
    CupSpriteOrthoProjection staged;
    /* This path also links in the freestanding ARM11 witness, without libc. */
    volatile unsigned char *bytes=(volatile unsigned char *)&staged;
    for (unsigned i=0;i<sizeof(staged);++i) bytes[i]=0;
    staged.generation=generation;
    staged.width=400u;
    staged.height=240u;
    staged.frame=frame;
    staged.camera=camera;
    staged.camera_transform=camera_transform;
    staged.renderer=renderer;
    staged.renderer_transform=renderer_transform;
    uint32_t camera_active,renderer_active;
    CupOpeningOrthoProjection verified;
    if (!cup_u_read_camera_state(camera,&staged.camera_state) ||
        !cup_u_read_complete_world_pose(camera_transform,&staged.camera_pose) ||
        !cup_u_read_complete_world_pose(renderer_transform,&staged.renderer_pose) ||
        !cup_u_read_transform_owner_active_in_hierarchy(camera_transform,CUP_NATIVE_TRANSFORM,&camera_active) ||
        !cup_u_read_transform_owner_active_in_hierarchy(renderer_transform,CUP_NATIVE_TRANSFORM,&renderer_active) ||
        camera_active!=1u || renderer_active!=1u ||
        !cup_opening_ortho_projection(&staged.camera_state,&staged.camera_pose,aspect_binary32,&verified))
        return 0;
    for (unsigned row=0;row<3u;++row)
        for (unsigned col=0;col<4u;++col)
            staged.sprite_local_to_world[row][col]=observed_local_to_world[row][col];
    if (!snapshot(&staged,400u,240u,frame)) return 0;
    unsigned char *dest=(unsigned char *)out;
    for (unsigned i=0;i<sizeof(staged);++i) dest[i]=bytes[i];
    return 1;
}

int cup_u_project_orthographic_sprite(const CupSpriteOrthoProjection *p,uint32_t width,uint32_t height,
    uint64_t frame,const uint32_t (*local_xyz)[3],uint32_t count,float (*clip)[4])
{
    if (!local_xyz || !clip || !count || count>CUP_SPRITE_PROJECT_LIMIT ||
        !snapshot(p,width,height,frame) || !affine_matrix(p->world_to_gpu_clip)) return 0;
    /* No callbacks occur between validation and publication. Recompute the
     * bounded math instead of consuming up to 12 KiB extra temporary stack. */
    for (uint32_t n=0;n<count;++n) {
        float r[3];
        if (!calculate(p,local_xyz[n],r)) return 0;
    }
    for (uint32_t n=0;n<count;++n) {
        float r[3];
        (void)calculate(p,local_xyz[n],r);
        clip[n][0]=r[0];clip[n][1]=r[1];clip[n][2]=r[2];clip[n][3]=1.0f;
    }
    return 1;
}

static int opening_vertex(const CupSpriteOrthoProjection *p,const CupOpeningOrthoProjection *camera,
    const uint32_t point[3],const CupOpeningSpriteAttributes *attr,CupPicaSpriteVertex *out)
{
    float local[3],world[3];
    for (unsigned i=0;i<3u;++i) {
        local[i]=f32(point[i]);
        if (!bounded(local[i])) return 0;
    }
    for (unsigned i=0;i<3u;++i) {
        world[i]=axis(p->sprite_local_to_world[i],local);
        if (!bounded(world[i])) return 0;
    }
    if (!cup_opening_ortho_clip(camera,world,out->clip)) return 0;
    for (unsigned i=0;i<4u;++i) {
        out->color[i]=f32(attr->rgba[i]);
        if (!bounded(out->clip[i]) || !bounded(out->color[i])) return 0;
    }
    for (unsigned i=0;i<2u;++i) {
        out->uv[i]=f32(attr->uv[i]);
        if (!bounded(out->uv[i])) return 0;
    }
    return 1;
}

int cup_u_pack_opening_sprite_vertices(const CupSpriteOrthoProjection *p,uint64_t frame,
    uint32_t aspect_binary32,const uint32_t (*xyz)[3],const CupOpeningSpriteAttributes *attr,
    uint32_t count,CupPicaSpriteVertex *out)
{
    CupOpeningOrthoProjection camera;
    uint32_t active;
    if (!xyz || !attr || !out || !count || count>CUP_PICA_SPRITE_MAX ||
        !snapshot(p,400u,240u,frame) ||
        !cup_u_read_transform_owner_active_in_hierarchy(p->renderer_transform,CUP_NATIVE_TRANSFORM,&active) ||
        active!=1u ||
        !cup_opening_ortho_projection(&p->camera_state,&p->camera_pose,aspect_binary32,&camera))
        return 0;
    for (uint32_t n=0;n<count;++n) {
        CupPicaSpriteVertex candidate;
        if (!opening_vertex(p,&camera,xyz[n],attr+n,&candidate)) return 0;
    }
    for (uint32_t n=0;n<count;++n)
        (void)opening_vertex(p,&camera,xyz[n],attr+n,out+n);
    return 1;
}

static int same_render_key(CupRenderObjectKey a,CupRenderObjectKey b)
{
    return a.file==b.file && a.path_lo==b.path_lo && a.path_hi==b.path_hi;
}

static int packet_vertex(const CupSpriteOrthoProjection *p,const CupOpeningOrthoProjection *opening,
    const uint32_t point[3],const CupOpeningSpriteAttributes *attr,CupPicaSpriteVertex *out)
{
    if (opening) return opening_vertex(p,opening,point,attr,out);
    if (!calculate(p,point,out->clip)) return 0;
    out->clip[3]=1.0f;
    for (unsigned i=0;i<4u;++i) {
        out->color[i]=f32(attr->rgba[i]);
        if (!bounded(out->color[i])) return 0;
    }
    for (unsigned i=0;i<2u;++i) out->uv[i]=f32(attr->uv[i]);
    return 1;
}

static int prepare_packet(const CupSpriteOrthoProjection *p,uint64_t frame,
    uint32_t width,uint32_t height,const CupOpeningOrthoProjection *opening,const CupOpeningPageMesh *mesh,const CupStageSpritePageRoute *route,
    const CupBoundSpriteLinks *links,uint32_t ordinal,uint32_t order,
    CupPicaSpriteVertex *vertices,uint32_t capacity,CupPicaSpriteDraw *out)
{
    CupSpriteRendererAppearance a;
    CupRenderObjectKey key;
    const unsigned char *sprite=0,*material=0;
    uint32_t count,active;
    if (!p || !mesh || !route || !vertices || !out ||
        !mesh->xyz || !mesh->uv || !mesh->indices || !mesh->vertices || mesh->vertices>capacity ||
        mesh->vertices>CUP_PICA_SPRITE_MAX || !mesh->index_count ||
        mesh->index_count>CUP_PICA_SPRITE_MAX || mesh->index_count%3u || order==UINT32_MAX ||
        mesh->page.page>=256u || !route->color.file || !(route->color.path_lo||route->color.path_hi) ||
        route->alpha.file || route->alpha.path_lo || route->alpha.path_hi ||
        mesh->page.file!=route->color.file || mesh->page.path_lo!=route->color.path_lo ||
        mesh->page.path_hi!=route->color.path_hi ||
        !same_render_key(mesh->renderer,route->renderer) || !same_render_key(mesh->sprite,route->sprite) ||
        !cup_u_read_renderer_source(links,p->renderer,&key) || !same_render_key(key,mesh->renderer) ||
        !cup_u_read_sprite_link(links,p->renderer,&sprite,&count) || ordinal>=count ||
        !cup_u_read_render_asset_key(sprite,CUP_U_SPRITE_ASSET,&key) || !same_render_key(key,mesh->sprite) ||
        !cup_u_read_material_link(links,p->renderer,ordinal,&material) ||
        !cup_u_read_render_asset_key(material,CUP_U_MATERIAL_ASSET,&key) || !same_render_key(key,mesh->material) ||
        !snapshot(p,width,height,frame) || (!opening && !affine_matrix(p->world_to_gpu_clip)) ||
        !cup_u_read_transform_owner_active_in_hierarchy(p->renderer_transform,CUP_NATIVE_TRANSFORM,&active) ||
        active!=1u || !cup_u_read_sprite_renderer_appearance(p->renderer,&a))
        return 0;
    for (uint32_t i=0;i<mesh->index_count;++i)
        if (mesh->indices[i]>=mesh->vertices) return 0;
    CupOpeningSpriteAttributes attr;
    for (unsigned i=0;i<4;++i) attr.rgba[i]=a.rgba[i];
    for (uint32_t n=0;n<mesh->vertices;++n) {
        CupPicaSpriteVertex v;
        if (mesh->xyz[n][2]&UINT32_C(0x7fffffff)) return 0;
        for (unsigned i=0;i<2;++i) {
            const uint32_t uv=mesh->uv[n][i];
            if (uv>UINT32_C(0x3f800000) && uv!=UINT32_C(0x80000000)) return 0;
            attr.uv[i]=uv;
        }
        if (!packet_vertex(p,opening,mesh->xyz[n],&attr,&v)) return 0;
    }
    for (uint32_t n=0;n<mesh->vertices;++n) {
        attr.uv[0]=mesh->uv[n][0];attr.uv[1]=mesh->uv[n][1];
        (void)packet_vertex(p,opening,mesh->xyz[n],&attr,vertices+n);
    }
    *out=(CupPicaSpriteDraw){links,p->renderer,sprite,material,ordinal,order,vertices,mesh->indices,
                            mesh->vertices,mesh->index_count};
    return 1;
}

int cup_u_prepare_opening_sprite_packet(const CupSpriteOrthoProjection *p,uint64_t frame,
    uint32_t aspect_binary32,const CupOpeningPageMesh *mesh,const CupStageSpritePageRoute *route,
    const CupBoundSpriteLinks *links,uint32_t ordinal,uint32_t order,
    CupPicaSpriteVertex *vertices,uint32_t capacity,CupPicaSpriteDraw *out)
{
    CupOpeningOrthoProjection camera;
    return p && cup_opening_ortho_projection(&p->camera_state,&p->camera_pose,aspect_binary32,&camera) &&
        prepare_packet(p,frame,400u,240u,&camera,mesh,route,links,ordinal,order,vertices,capacity,out);
}

int cup_u_prepare_orthographic_sprite_packet(const CupSpriteOrthoProjection *p,uint64_t frame,
    uint32_t width,uint32_t height,const CupOpeningPageMesh *mesh,const CupStageSpritePageRoute *route,
    const CupBoundSpriteLinks *links,uint32_t ordinal,uint32_t order,
    CupPicaSpriteVertex *vertices,uint32_t capacity,CupPicaSpriteDraw *out)
{
    uint32_t active=0;
    return p && cup_u_read_transform_owner_active_in_hierarchy(p->camera_transform,CUP_NATIVE_TRANSFORM,&active) &&
        active==1u && prepare_packet(p,frame,width,height,0,mesh,route,links,ordinal,order,vertices,capacity,out);
}
