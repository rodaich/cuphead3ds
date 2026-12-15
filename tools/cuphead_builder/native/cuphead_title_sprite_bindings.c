#include "cuphead_title_sprite_bindings.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

static int valid_row(const CupTitleSpriteRow *row,const CupSceneForestContract *p,
                     const CupVerifiedSceneForestInstance *scene)
{
    const uint32_t oi=row->owner_slot,ci=row->component_slot;
    if (oi>=p->owner_count || ci>=p->component_count) return 0;
    const CupPrefabComponentSpec *spec=p->components+ci;
    const unsigned char *owner=scene->owners[oi], *renderer=scene->components[ci];
    unsigned char *actual=0;
    CupSpriteRendererAppearance old;
    return spec->owner_index==oi && spec->exact_native_tag==CUP_NATIVE_SPRITE_RENDERER &&
        spec->payload_bytes==cup_u_sprite_renderer_payload_bytes() &&
        cup_rt_matches_payload(renderer,spec->exact_native_tag,spec->payload_bytes) &&
        cup_u_read_component_gameobject(renderer,&actual) && actual==owner &&
        !cup_u_read_sprite_renderer_appearance(renderer,&old) &&
        cup_u_sprite_renderer_valid_appearance(&row->appearance);
}

static int bind(uint32_t index,CupTitleSpriteBindings *s,const CupTitleSpriteCatalog *catalog,
    const CupVerifiedSceneForestInstance *scene,const CupSceneForestContract *p,
    CupBoundSpriteLinks *links,uint32_t capacity,CupResolveRenderAsset resolve,void *context)
{
    const uint32_t g=cup_rt_generation();
    if (!s || s->owner || s->busy || s->broken || !g || !catalog || (catalog->count && !catalog->rows) ||
        !scene || scene->generation!=g || (index==1u ? !scene->loader_handle : scene->loader_handle!=0u) || !scene->owners || !scene->components ||
        !p || p->build_index!=index || !p->components || !p->owners ||
        (catalog->count && (!resolve || !links)) || (index==1u && !catalog->count) ||
        catalog->count>capacity || catalog->count>256u ||
        catalog->owner_count!=p->owner_count || catalog->component_count!=p->component_count ||
        p->owner_count!=scene->owner_count || p->component_count!=scene->component_count ||
        p->component_count>256u) return 0;
    uint32_t expected=0;
    for (uint32_t i=0;i<p->component_count;++i)
        expected+=(uint32_t)(p->components[i].exact_native_tag==CUP_NATIVE_SPRITE_RENDERER);
    if (expected!=catalog->count) return 0;
    for (uint32_t i=0;i<catalog->count;++i) {
        const CupTitleSpriteRow *r=&catalog->rows[i];
        if (links[i].generation || !valid_row(r,p,scene)) return 0;
        for (uint32_t j=0;j<i;++j) {
            const uint32_t a=r->component_slot,b=catalog->rows[j].component_slot;
            if (a==b || scene->components[a]==scene->components[b]) return 0;
        }
    }
    const uint32_t checkpoint=cup_rt_allocation_checkpoint();
    s->busy=1;
    uint32_t filled=0;
    for (uint32_t i=0;i<catalog->count;++i) {
        const CupTitleSpriteRow *r=&catalog->rows[i];
        if (!cup_u_bind_sprite_links(&links[i],scene->components[r->component_slot],r->source.renderer,
                                     &r->source,resolve,context)) goto reject;
        ++filled;
        if (g!=cup_rt_generation() || checkpoint!=cup_rt_allocation_checkpoint()) goto reject;
    }
    /* Recheck scene identity after the final asset resolver. Publication then
     * executes without callbacks and cannot open an incomplete renderer set. */
    for (uint32_t i=0;i<catalog->count;++i) {
        const CupTitleSpriteRow *r=&catalog->rows[i];
        if (!valid_row(r,p,scene) || links[i].renderer!=scene->components[r->component_slot]) goto reject;
    }
    for (uint32_t i=0;i<catalog->count;++i) {
        const CupTitleSpriteRow *r=&catalog->rows[i];
        if (!cup_u_publish_sprite_renderer_appearance(scene->components[r->component_slot],&r->appearance)) {
            s->broken=1;
            goto reject;
        }
    }
    s->generation=g;
    s->ticket=scene->loader_handle;
    s->scene_index=index;
    s->catalog=catalog;
    s->links=links;
    s->completed=filled;
    s->owner=s;
    s->busy=0;
    return 1;
reject:
    /* Each output row remains unbound; authored appearance is not published
     * unless all original resource identities and renderer slots are ready. */
    for (uint32_t i=0;i<filled;++i)
        links[i].generation=0;
    s->busy=0;
    return 0;
}

int cup_title_sprites_bind(CupTitleSpriteBindings *s,const CupTitleSpriteCatalog *catalog,
    const CupVerifiedSceneForestInstance *scene,const CupSceneForestContract *p,
    CupBoundSpriteLinks *links,uint32_t capacity,CupResolveRenderAsset resolve,void *context)
{
    return bind(1u,s,catalog,scene,p,links,capacity,resolve,context);
}

int cup_boot_sprites_bind(CupTitleSpriteBindings *s,const CupTitleSpriteCatalog *catalog,
    const CupVerifiedSceneForestInstance *scene,const CupSceneForestContract *p,
    CupBoundSpriteLinks *links,uint32_t capacity,CupResolveRenderAsset resolve,void *context)
{
    return bind(0u,s,catalog,scene,p,links,capacity,resolve,context);
}

static const CupBoundSpriteLinks *read(const CupTitleSpriteBindings *s,uint32_t index,
    uint32_t ticket,const unsigned char *renderer)
{
    if (!s || s->owner!=s || s->busy || s->broken || s->generation!=cup_rt_generation() ||
        s->scene_index!=index || ticket!=s->ticket || !renderer || !s->catalog || !s->links ||
        s->completed!=s->catalog->count) return 0;
    for (uint32_t i=0;i<s->completed;++i) {
        const CupBoundSpriteLinks *r=&s->links[i];
        const unsigned char *sprite=0;
        uint32_t count=0;
        if (r->renderer==renderer && cup_u_read_sprite_link(r,renderer,&sprite,&count)) return r;
    }
    return 0;
}

const CupBoundSpriteLinks *cup_title_sprites_read(const CupTitleSpriteBindings *s,
    uint32_t ticket,const unsigned char *renderer)
{
    return ticket ? read(s,1u,ticket,renderer) : 0;
}

const CupBoundSpriteLinks *cup_boot_sprites_read(const CupTitleSpriteBindings *s,
    const unsigned char *renderer)
{
    return read(s,0u,0u,renderer);
}
