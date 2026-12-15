#include "cuphead_opening_camera_projection.h"

typedef union { uint32_t bits; float value; } F32;
_Static_assert(sizeof(float)==sizeof(uint32_t),"binary32 projection");
static int finite_f32(float x) { return (((F32){.value=x}).bits&0x7f800000u)!=0x7f800000u; }
static float word(uint32_t bits) { return ((F32){.bits=bits}).value; }
static float dot(const float v[3],const float u[3]) { return (v[0]*u[0]+v[1]*u[1])+v[2]*u[2]; }

int cup_opening_ortho_projection(const CupCameraAuthoredState *s,
    const CupTransformPoseWords *pose,uint32_t aspect_binary32,CupOpeningOrthoProjection *out)
{
    if (!s || !pose || !out || s->enabled!=1u || s->orthographic!=1u) return 0;
    const float aspect=word(aspect_binary32),size=word(s->orthographic_size),
        near=word(s->near_clip),far=word(s->far_clip);
    if (!finite_f32(aspect) || !finite_f32(size) || !finite_f32(near) || !finite_f32(far) ||
        !(aspect>0.0f && size>0.0f && far>near) || !finite_f32(far-near)) return 0;
    const float width=aspect*size;
    if (!finite_f32(width) || !(width>0.0f)) return 0;
    CupOpeningOrthoProjection p;
    for (unsigned i=0;i<3u;++i) {
        p.origin[i]=word(pose->position[i]);
        if (!finite_f32(p.origin[i]) || pose->scale[i]!=0x3f800000u) return 0;
    }
    const float x=word(pose->rotation[0]),y=word(pose->rotation[1]),
        z=word(pose->rotation[2]),w=word(pose->rotation[3]);
    if (!finite_f32(x) || !finite_f32(y) || !finite_f32(z) || !finite_f32(w)) return 0;
    const float norm=(x*x+y*y)+(z*z+w*w);
    if (!(norm>=0.999998f && norm<=1.000002f)) return 0;
    p.right[0]=1.0f-2.0f*(y*y+z*z);
    p.right[1]=2.0f*(x*y+z*w);
    p.right[2]=2.0f*(x*z-y*w);
    p.up[0]=2.0f*(x*y-z*w);
    p.up[1]=1.0f-2.0f*(x*x+z*z);
    p.up[2]=2.0f*(y*z+x*w);
    p.forward[0]=2.0f*(x*z+y*w);
    p.forward[1]=2.0f*(y*z-x*w);
    p.forward[2]=1.0f-2.0f*(x*x+y*y);
    p.half_width=width;
    p.half_height=size;
    p.near_clip=near;
    p.far_clip=far;
    *out=p;
    return 1;
}

int cup_opening_ortho_clip(const CupOpeningOrthoProjection *p,const float world[3],float clip[4])
{
    if (!p || !world || !clip || !(p->half_width>0.0f && p->half_height>0.0f &&
        p->far_clip>p->near_clip)) return 0;
    float delta[3];
    for (unsigned i=0;i<3u;++i) {
        if (!finite_f32(world[i])) return 0;
        delta[i]=world[i]-p->origin[i];
        if (!finite_f32(delta[i])) return 0;
    }
    /* Match the quarter-turn used by the tested Citro3D viewport: camera Y
       becomes PICA X, and camera X becomes negative PICA Y. */
    const float x=dot(delta,p->up)/p->half_height,
        y=-dot(delta,p->right)/p->half_width,
        z=(dot(delta,p->forward)-p->far_clip)/(p->far_clip-p->near_clip);
    if (!finite_f32(x) || !finite_f32(y) || !finite_f32(z)) return 0;
    clip[0]=x; clip[1]=y; clip[2]=z; clip[3]=1.0f;
    return 1;
}
