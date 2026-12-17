#include <3ds/types.h>
#include <3ds/gpu/enums.h>
#include "cuphead_pica_sprite_draw.h"
#include <assert.h>

static unsigned unbound;
static CupPicaSpriteFrame frame;
static C3D_Tex bound;
void C3D_TexBind(int unit,C3D_Tex *texture)
{
    assert(unit==0 && !texture && frame.owner==&frame && frame.unit0_bound);
    ++unbound;
}
static bool authorize(void *ctx,const CupPicaSpriteDraw *draw,CupPicaSpritePipeline *pipeline)
{ (void)ctx;(void)draw;(void)pipeline;return false; }
static void configure(void *ctx,const CupPicaSpriteDraw *draw,C3D_Tex *texture)
{ (void)ctx;(void)draw;(void)texture; }
int main(void)
{
    const CupPicaSpriteDrawOps ops={authorize,configure};
    assert(cup_pica_sprite_begin(&frame,&ops,&frame,0));
    assert(cup_pica_sprite_end(&frame) && !unbound);
    assert(cup_pica_sprite_begin(&frame,&ops,&frame,0));
    frame.unit0_bound=&bound; /* state recorded by the real sprite submission */
    frame.submitting=true;
    assert(!cup_pica_sprite_end(&frame) && !unbound);
    frame.submitting=false;
    assert(cup_pica_sprite_end(&frame) && unbound==1 && !frame.unit0_bound);
    assert(!cup_pica_sprite_end(&frame) && unbound==1);
    assert(cup_pica_sprite_begin(&frame,&ops,&frame,0));
    assert(cup_pica_sprite_end(&frame) && unbound==1);
    return 0;
}
