#include "cuphead_opening_submit_gpu.h"
#include "cuphead_opening_uniform_source.h"
#include <assert.h>
#include <string.h>

static unsigned char src, mat;
static unsigned geometry_calls, builtin_calls, mode;
static uint32_t generation=2, live=3;
uint32_t cup_rt_generation(void) { return generation; }
uint32_t cup_rt_typeof(const unsigned char *p) { return p==&mat; }
unsigned char *cup_rt_intern_string(const uint16_t *p,uint32_t n) { (void)p;(void)n;return 0; }

const CupOpeningMaterialKey cup_original_opening_material_keys[7] = {{0,0,1}};
static const CupOpeningMaterialBinding bound[]={{"Mat","A",0,1}};
const CupOpeningMaterialPass cup_original_opening_material_passes[3] = {{bound,1}};
static const CupOpeningNamedRow routes[]={{1,2,{{"Mat","A",0},{"Unity","B",4}}}};
const CupOpeningNamedPass cup_original_opening_named[3]={{routes,1}};

static int active_owner(void *ctx,uint32_t gen,uint32_t epoch,uint32_t frame,
                        unsigned char *s,unsigned char *d) {
    return ctx==&src && gen==generation && epoch==live && frame==4 && s==&src && !d;
}
static int builtin(void *ctx,uint32_t pass,const char *buffer,const char *variable,
                   uint32_t offset,uint32_t *word) {
    assert(ctx==&src && !pass && !strcmp(buffer,"Unity") && !strcmp(variable,"B") && offset==4);
    ++builtin_calls;
    if (mode==1) live++;
    *word=0x3f800000u;
    return 1;
}
static int geometry_owner(void *ctx,uint32_t pass,unsigned char *s,unsigned char *d,unsigned char *m) {
    assert(ctx==&src && !pass && s==&src && !d && m==&mat);
    ++geometry_calls;
    return 1;
}

/* SDK boundary double: exercise the real route adapter before a GPU draw. */
int cup_opening_vertex_gpu_submit(CupOpeningVertexGpu *gpu,uint32_t pass,uint32_t expect,
    uint32_t frame,CupOpeningVertexEpoch epoch,CupOpeningVertexRead read,CupOpeningVertexFrame active,
    CupOpeningVertexGeometry geometry,shaderProgram_s *restore,void *ctx) {
    (void)gpu;(void)restore;
    uint32_t words[4]={0};
    if (!active(ctx,expect,frame) || epoch(ctx)!=expect || !read(ctx,pass,1,2,words) ||
        epoch(ctx)!=expect) return 0;
    assert(words[0]==0x80000000u && words[1]==0x3f800000u && !words[2] && !words[3]);
    return geometry(ctx,pass);
}

int main(void) {
    CupOpeningSubmitGpu c={.context=&src,.active=active_owner,.builtin=builtin,
                           .geometry=geometry_owner,.frame=4};
    CupOpeningMaterial n={.material=&mat,.generation=2,.epoch=3,.written=1,.sealed=1,
                          .values={{0x80000000u}}};
    assert(cup_opening_submit_gpu(&c,2,3,&src,0,&mat,0,&n));
    n.written=0; /* Authoritative material miss never falls back to built-ins. */
    assert(!cup_opening_submit_gpu(&c,2,3,&src,0,&mat,0,&n) && builtin_calls==1);
    n.written=1;mode=1;
    assert(!cup_opening_submit_gpu(&c,2,3,&src,0,&mat,0,&n));
    assert(!cup_opening_submit_gpu(&c,2,2,&src,0,&mat,0,&n));
    assert(geometry_calls==1 && builtin_calls==2);
    return 0;
}
