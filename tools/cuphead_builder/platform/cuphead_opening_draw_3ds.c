#include "cuphead_opening_draw_3ds.h"
#include "cuphead_opening_scanout.h"
#include "cuphead_object_arena.h"
#include "cuphead_scene_membership.h"

static int current(const CupOpeningDraw3ds *s,const CupOpeningCameraComponents *camera,
    uint32_t g,uint32_t epoch,uint32_t frame,uint32_t revision)
{
    CupOpeningCameraComponents observed;
    return s->boot->owner==s->boot && s->boot->opening_drawing && s->boot->session.busy &&
        s->boot->session.phase==CUP_ORIGINAL_BOOT_OPENING && s->boot->session.frame==frame &&
        g && g==s->boot->generation && g==cup_rt_generation() && epoch==s->boot->session.boot_epoch &&
        epoch==cup_u_scene_membership_world_epoch(g) && revision &&
        revision==cup_u_scene_membership_world_revision(g) &&
        s->offscreen->owner==s->offscreen && s->offscreen->busy && s->offscreen->generation==g &&
        s->offscreen->last_frame==frame && s->offscreen->target && !s->offscreen->target->linked &&
        s->offscreen->target->frameBuf.width==CUP_OPENING_RT_WIDTH &&
        s->offscreen->target->frameBuf.height==CUP_OPENING_RT_HEIGHT &&
        s->offscreen->target->frameBuf.colorFmt==GPU_RB_RGBA8 &&
        s->offscreen->target->frameBuf.depthFmt==GPU_RB_DEPTH24_STENCIL8 &&
        s->offscreen->target->frameBuf.colorBuf && s->offscreen->target->frameBuf.depthBuf &&
        s->offscreen->target->frameBuf.colorBuf!=s->offscreen->target->frameBuf.depthBuf &&
        cup_opening_camera_instance_read(s->offscreen->camera,s->offscreen->awake,s->offscreen->layout,&observed) &&
        observed.camera==camera->camera && observed.renderer_camera==camera->renderer_camera &&
        observed.effect==camera->effect;
}

int cup_opening_draw_3ds_bind(CupOpeningDraw3ds *s,CupOriginalDeviceBoot *boot,CupOpeningOffscreen3ds *target,
    CupPicaPageCache *pages,CupPicaSpriteVertex *scratch,uint32_t capacity,const CupOpeningDrawOps3ds *ops)
{
    if (!s || s->owner || !boot || !target || !pages || !scratch || !capacity ||
        capacity>CUP_PICA_SPRITE_MAX || !ops || !ops->capture || !ops->authorize ||
        !ops->pipeline.authorize || !ops->pipeline.configure) return 0;
    s->boot=boot;
    s->offscreen=target;
    s->pages=pages;
    s->scratch=scratch;
    s->scratch_capacity=capacity;
    s->ops=*ops;
    s->owner=s;
    return 1;
}

static int key_equal(CupRenderObjectKey a,CupRenderObjectKey b)
{
    return a.file==b.file && a.path_lo==b.path_lo && a.path_hi==b.path_hi;
}

static int matches_source(const CupOpeningDraw3ds *s,CupOpeningPages3ds *bank,
    const CupOpeningPageCatalog *catalog,const CupOpeningPageMeshCatalog *meshes)
{
    if (!s || s->owner!=s || !s->pages || !catalog || catalog->build_index ||
        !meshes || meshes->count>256u || (!!meshes->count!=!!meshes->rows)) return 0;
    if (!catalog->page_count) return !bank && !meshes->count && !catalog->route_count &&
        !catalog->pages && !catalog->routes && !catalog->geometry && !s->pages->owner &&
        !s->pages->issued && !s->pages->sealed && !s->pages->done && !s->pages->open && !s->pages->busy;
    return bank && bank->catalog==catalog && cup_opening_pages_3ds_cache(bank,s->offscreen)==s->pages;
}

int cup_opening_draw_3ds_bind_source(CupOpeningDraw3ds *s,CupOpeningPages3ds *bank,
    const CupOpeningPageCatalog *catalog,const CupOpeningPageMeshCatalog *meshes)
{
    if (!s || s->busy || s->catalog || !s->boot || s->boot->attempted ||
        !matches_source(s,bank,catalog,meshes)) return 0;
    s->bank=bank;s->catalog=catalog;s->meshes=meshes;
    return 1;
}

int cup_opening_draw_3ds_has_source(const CupOpeningDraw3ds *s)
{
    return s && matches_source(s,s->bank,s->catalog,s->meshes);
}

bool cup_opening_draw_3ds_page_permit(void *opaque,const void *texture,CupPicaTextureUse use)
{
    const CupOpeningDraw3ds *s=opaque;
    const uint32_t g=cup_rt_generation();
    if (!s || s->owner!=s || !s->boot || s->boot->owner!=s->boot ||
        !g || s->boot->generation!=g || !s->bank || !s->offscreen ||
        s->offscreen->owner!=s->offscreen || s->bank->offscreen!=s->offscreen ||
        s->bank->owner!=s->bank || s->bank->generation!=g ||
        s->pages!=&s->bank->cache || s->pages->owner!=s->pages ||
        s->pages->texture_ctx!=&s->texture_gate || s->pages->generation!=g) return false;
    const CupPicaPageCache *cache=s->pages;
    const uint32_t frame=s->offscreen->last_frame;
    const bool drawing=s->busy && !s->capturing && s->offscreen->busy &&
        s->offscreen->generation==g && frame && s->boot->opening_drawing &&
        s->boot->session.busy && s->boot->session.frame==frame &&
        s->render.owner==&s->render && cache->open && cache->issued==frame;
    if (use==CUP_PICA_BEFORE_CREATE)
        return drawing && cache->busy && !texture;
    if (!texture) return false;
    for (unsigned i=0;i<CUP_PICA_RESIDENT_SLOTS;++i) {
        const CupPicaResidentPage *row=&cache->entries[i];
        if (!row->bytes || row->texture.owner!=&row->texture || row->texture.handle!=texture ||
            row->texture.ctx!=&s->texture_gate) continue;
        if (use==CUP_PICA_BEFORE_BORROW)
            return drawing && !cache->busy && s->render.submitting && row->last_frame==frame;
        if (use==CUP_PICA_BEFORE_RETIRE)
            return cache->busy && row->last_frame && row->last_frame<=cache->done &&
                s->render.unit0_bound!=texture &&
                (drawing || (!s->busy && !s->offscreen->busy && !s->render.owner && !cache->open));
        break;
    }
    return false;
}

static int row_in_source(const CupOpeningDraw3ds *s,const CupOpeningDrawRow3ds *r)
{
    if (!s->bank || !r->route || !r->mesh) return 0;
    uint32_t i=0,j=0;
    while (i<s->catalog->route_count && s->catalog->routes+i!=r->route) ++i;
    while (j<s->meshes->count && s->meshes->rows+j!=r->mesh) ++j;
    if (i==s->catalog->route_count || j==s->meshes->count) return 0;
    const CupOpeningPageMesh *m=&r->mesh->mesh;
    const CupPicaPageKey p=m->page;
    const CupRenderObjectKey packed={p.file,p.path_lo,p.path_hi};
    if (!key_equal(m->renderer,r->route->renderer) || !key_equal(m->sprite,r->route->sprite) ||
        !key_equal(packed,r->route->color) || r->route->alpha.file ||
        r->route->alpha.path_lo || r->route->alpha.path_hi) return 0;
    for (uint32_t k=0;k<s->catalog->page_count;++k) {
        const CupPicaPageKey page=s->catalog->pages[k].key;
        const CupRenderObjectKey source={page.file,page.path_lo,page.path_hi};
        if (key_equal(packed,source) && p.page==page.page) return 1;
    }
    return 0;
}

int cup_opening_draw_3ds_resolve_row(CupOpeningDraw3ds *s,const CupOpeningCameraComponents *camera,
    uint32_t g,uint32_t epoch,uint32_t frame,uint32_t revision,const CupSpriteOrthoProjection *projection,
    uint32_t ordinal,CupOpeningDrawRow3ds *out)
{
    if (!s || !s->busy || !s->capturing || !cup_opening_draw_3ds_has_source(s) || !s->bank ||
        !camera || !projection || !out || projection->generation!=g ||
        projection->frame!=frame || projection->camera!=camera->camera ||
        !current(s,camera,g,epoch,frame,revision)) return 0;
    const unsigned char *renderer=projection->renderer,*sprite=0,*material=0;
    const CupBoundSpriteLinks *links=cup_original_device_boot_opening_sprite(s->boot,g,epoch,frame,renderer);
    CupRenderObjectKey renderer_id,sprite_id,material_id;
    uint32_t materials=0;
    if (!links || !cup_u_read_renderer_source(links,renderer,&renderer_id) ||
        !cup_u_read_sprite_link(links,renderer,&sprite,&materials) || ordinal>=materials ||
        !cup_u_read_material_link(links,renderer,ordinal,&material) ||
        !cup_u_read_render_asset_key(sprite,CUP_U_SPRITE_ASSET,&sprite_id) ||
        !cup_u_read_render_asset_key(material,CUP_U_MATERIAL_ASSET,&material_id)) return 0;
    const CupStageSpritePageRoute *route=0;
    for (uint32_t i=0;i<s->catalog->route_count;++i) {
        const CupStageSpritePageRoute *candidate=&s->catalog->routes[i];
        if (!key_equal(candidate->renderer,renderer_id)) continue;
        if (route || !key_equal(candidate->sprite,sprite_id)) return 0;
        route=candidate;
    }
    const CupOpeningPageMeshRow *mesh=0;
    for (uint32_t i=0;i<s->meshes->count;++i) {
        const CupOpeningPageMeshRow *candidate=&s->meshes->rows[i];
        if (candidate->material_ordinal!=ordinal || !key_equal(candidate->mesh.renderer,renderer_id)) continue;
        if (mesh || !key_equal(candidate->mesh.sprite,sprite_id) ||
            !key_equal(candidate->mesh.material,material_id)) return 0;
        mesh=candidate;
    }
    const CupOpeningDrawRow3ds selected={projection,mesh,route};
    if (!row_in_source(s,&selected) || !current(s,camera,g,epoch,frame,revision)) return 0;
    *out=selected;
    return 1;
}

int cup_opening_draw_3ds_capture_row(CupOpeningDraw3ds *s,const CupOpeningCameraComponents *camera,
    uint32_t g,uint32_t epoch,uint32_t frame,uint32_t revision,const unsigned char *camera_transform,
    const unsigned char *renderer,const unsigned char *renderer_transform,uint32_t aspect,
    const uint32_t (*matrix)[4],uint32_t ordinal,CupSpriteOrthoProjection *projection,
    CupOpeningDrawRow3ds *out)
{
    if (!s || s->owner!=s || !s->busy || !s->capturing || !camera || !projection || !out ||
        !current(s,camera,g,epoch,frame,revision)) return 0;
    const uintptr_t p=(uintptr_t)projection,r=(uintptr_t)out;
    if (p<=r?r-p<sizeof(*projection):p-r<sizeof(*out)) return 0;
    CupSpriteOrthoProjection staged;
    CupOpeningDrawRow3ds selected;
    if (!cup_u_capture_opening_sprite_projection(g,frame,camera->camera,camera_transform,renderer,
            renderer_transform,aspect,matrix,&staged) ||
        !cup_opening_draw_3ds_resolve_row(s,camera,g,epoch,frame,revision,&staged,ordinal,&selected))
        return 0;
    *projection=staged;
    selected.projection=projection;
    *out=selected;
    return 1;
}

static int distinct_ranges(const void *x,size_t nx,const void *y,size_t ny)
{
    const uintptr_t a=(uintptr_t)x,b=(uintptr_t)y;
    return x && y && nx && ny && nx<=UINTPTR_MAX-a && ny<=UINTPTR_MAX-b &&
        (a<=b?b-a>=nx:a-b>=ny);
}

int cup_opening_draw_3ds_capture_batch(CupOpeningDraw3ds *s,const CupOpeningCameraComponents *camera,
    const CupOpeningObservedPass3ds *input,CupSpriteOrthoProjection *projections,CupOpeningDrawRow3ds *rows,
    uint32_t capacity,CupOpeningDrawPlan3ds *out)
{
    if (!s || s->owner!=s || !s->busy || !s->capturing || !camera || !input || !out ||
        !distinct_ranges(input,sizeof(*input),out,sizeof(*out))) return 0;
    const CupOpeningObservedPass3ds pass=*input;
    const uint32_t g=pass.generation,e=pass.epoch,f=pass.frame,r=pass.revision;
    if (!pass.camera || pass.camera!=camera->camera || !current(s,camera,g,e,f,r)) return 0;
    const uint8_t *rgba=pass.clear_rgba8;
    CupOpeningDrawPlan3ds staged={
        .clear_color=cup_opening_c3d_clear_rgba8(rgba[0],rgba[1],rgba[2],rgba[3])
    };
    if (!cup_opening_c3d_clear_d24s8(pass.clear_native_depth,pass.clear_stencil,
            &staged.clear_depth_stencil)) return 0;
    if (pass.clear_only) {
        if (pass.clear_only!=CUP_OPENING_CLEAR_ONLY_VERIFIED || pass.draws || pass.count ||
            pass.aspect_binary32) return 0;
        staged.clear_only=pass.clear_only;
    } else {
        if (!pass.camera_transform || !pass.draws || !pass.count || pass.count>256u ||
            pass.count>capacity || capacity>256u || !pass.aspect_binary32) return 0;
        const size_t pbytes=pass.count*sizeof(*projections),rbytes=pass.count*sizeof(*rows),
            obytes=pass.count*sizeof(*pass.draws);
        if (!distinct_ranges(projections,pbytes,rows,rbytes) ||
            !distinct_ranges(projections,pbytes,out,sizeof(*out)) ||
            !distinct_ranges(rows,rbytes,out,sizeof(*out)) ||
            !distinct_ranges(pass.draws,obytes,out,sizeof(*out)) ||
            !distinct_ranges(pass.draws,obytes,projections,pbytes) ||
            !distinct_ranges(pass.draws,obytes,rows,rbytes) ||
            !distinct_ranges(input,sizeof(*input),projections,pbytes) ||
            !distinct_ranges(input,sizeof(*input),rows,rbytes)) return 0;
        for (uint32_t i=0;i<pass.count;++i) {
            const CupOpeningObservedDraw3ds *d=pass.draws+i;
            if (!cup_opening_draw_3ds_capture_row(s,camera,g,e,f,r,pass.camera_transform,d->renderer,
                d->transform,pass.aspect_binary32,d->local_to_world,d->material_ordinal,
                projections+i,rows+i)) return 0;
        }
        staged.rows=rows;
        staged.count=pass.count;
        staged.aspect_binary32=pass.aspect_binary32;
    }
    if (!current(s,camera,g,e,f,r)) return 0;
    *out=staged;
    return 1;
}

int cup_opening_draw_3ds_render(void *context,const CupOpeningCameraComponents *camera)
{
    CupOpeningDraw3ds *s=context;
    if (!s || s->owner!=s || s->busy || !camera || !camera->camera || !camera->effect ||
        !camera->renderer_camera) return 0;
    const uint32_t g=s->boot->generation,epoch=s->boot->session.boot_epoch,frame=s->boot->session.frame;
    const uint32_t revision=cup_u_scene_membership_world_revision(g);
    if ((s->catalog && !cup_opening_draw_3ds_has_source(s)) || !frame || !current(s,camera,g,epoch,frame,revision)) return 0;
    s->busy=1;
    int ok=0;
    CupOpeningDrawPlan3ds plan={0};
    s->capturing=1;
    const int captured=s->ops.capture(s->ops.context,camera,g,epoch,frame,revision,&plan);
    s->capturing=0;
    if (captured!=1 || !current(s,camera,g,epoch,frame,revision)) goto done;
    if (plan.clear_only) {
        if (plan.clear_only!=CUP_OPENING_CLEAR_ONLY_VERIFIED || plan.rows || plan.count ||
            plan.aspect_binary32 || s->pages->open || s->render.owner) goto done;
        /* No submitted sprites and no page cache work in this original
         * camera pass. Still refuse if any scoped binding changes. */
        C3D_RenderTargetClear(s->offscreen->target,C3D_CLEAR_ALL,plan.clear_color,plan.clear_depth_stencil);
        ok=current(s,camera,g,epoch,frame,revision);
        goto done;
    }
    if (!plan.rows || !plan.count || plan.count>256u || !plan.aspect_binary32) goto done;
    for (uint32_t i=0;i<plan.count;++i) {
        const CupOpeningDrawRow3ds *r=&plan.rows[i];
        if ((s->catalog && !row_in_source(s,r)) || !r->projection || r->projection->camera!=camera->camera ||
            r->projection->generation!=g || r->projection->frame!=frame || !r->route || !r->mesh ||
            !r->mesh->mesh.vertices || r->mesh->mesh.vertices>s->scratch_capacity ||
            !cup_original_device_boot_opening_sprite(s->boot,g,epoch,frame,r->projection->renderer))
            goto done;
    }
    if (!cup_pica_pages_begin(s->pages,g,frame)) goto done;
    if (cup_pica_sprite_begin(&s->render,&s->ops.pipeline,s->ops.context,0)) {
        C3D_RenderTargetClear(s->offscreen->target,C3D_CLEAR_ALL,plan.clear_color,plan.clear_depth_stencil);
        uint32_t i;
        for (i=0;i<plan.count;++i) {
            const CupOpeningDrawRow3ds *r=&plan.rows[i];
            if (!current(s,camera,g,epoch,frame,revision) ||
                !cup_original_device_boot_submit_opening_mesh(s->boot,g,epoch,frame,r->projection,
                    plan.aspect_binary32,&r->mesh->mesh,r->route,r->mesh->material_ordinal,i,
                    s->scratch,s->scratch_capacity,s->ops.authorize,s->ops.context,s->pages,&s->render))
                break;
        }
        ok=cup_pica_sprite_end(&s->render) && i==plan.count && current(s,camera,g,epoch,frame,revision);
    }
    if (!cup_pica_pages_seal(s->pages,g)) ok=0;
done:
    s->busy=0;
    return ok;
}

int cup_opening_draw_3ds_settle(void *context,uint32_t g,uint32_t frame)
{
    CupOpeningDraw3ds *s=context;
    if (!s || s->owner!=s || s->busy || s->render.owner || !g || !frame ||
        !s->boot || g!=s->boot->generation || s->boot->session.frame!=frame ||
        !cup_opening_offscreen_3ds_device_done(s->offscreen,g,frame)) return 0;
    CupPicaPageCache *pages=s->pages;
    if (!pages || pages->busy || pages->open || pages->issued>frame ||
        (pages->owner && (pages->owner!=pages || pages->generation!=g))) return 0;
    if (pages->issued<frame)
        return pages->issued==pages->sealed && pages->sealed==pages->done;
    if (!pages->owner || pages->sealed!=frame) return 0;
    s->busy=1;
    const int ok=cup_pica_pages_ack(pages,g,frame);
    s->busy=0;
    return ok;
}

int cup_opening_draw_3ds_drain(CupOpeningDraw3ds *s)
{
    if (!s || s->owner!=s || s->busy || s->render.owner || s->render.unit0_bound ||
        !s->offscreen || s->offscreen->owner!=s->offscreen || s->offscreen->busy || !s->boot ||
        !s->pages || s->pages->busy || s->pages->open) return 0;
    const uint32_t g=s->offscreen->generation,frame=s->offscreen->last_frame;
    const uint32_t pending=s->offscreen->pending_frame;
    const CupPicaPageCache *pages=s->pages;
    const uint32_t generation=cup_rt_generation();
    if (!generation || (pages->owner && (pages->owner!=pages || pages->generation!=generation)) ||
        (!pages->owner && (pages->issued || pages->sealed || pages->done)) ||
        pages->issued>frame || pages->done>pages->sealed || pages->sealed>pages->issued)
        return 0;
    const int settled=pages->issued==pages->sealed && pages->sealed==pages->done;
    if (!frame) return !g && !pending && settled;
    if (!g || g!=generation || g!=s->boot->generation || s->boot->owner!=s->boot) return 0;

    /* The opening may already have handed off to the title. Skip any
       frame-specific work only when there is no live GPU/page borrower. */
    if (!pending && settled) return 1;

    if (s->boot->session.frame!=frame || (pending && pending!=frame)) return 0;
    if (pending && !cup_opening_offscreen_3ds_drain(s->offscreen)) return 0;
    if (settled) return 1;
    return cup_opening_draw_3ds_settle(s,g,frame);
}
