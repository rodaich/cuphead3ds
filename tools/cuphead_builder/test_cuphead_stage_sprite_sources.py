from dataclasses import replace
import hashlib
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from tools.cuphead_builder.cuphead_prefab_sprite_links import LocalExternalResolver, SpriteLinkError
from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11
from tools.cuphead_builder.cuphead_stage_sprite_sources import (
    bind_stage_renderer_indices, load_original_stage_renderers, render_private_boot_sprite_catalog, render_private_title_sprite_catalog,
    stage_renderer_sources)


def ptr(pid,file=0):
    return {"m_FileID":file,"m_PathID":pid}


class StageSpriteSourceTests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root=Path(td.name)/'Cuphead_Data'
        self.root.mkdir()
        self.renderer={"m_GameObject":ptr(1),"m_Sprite":ptr(42,1),
            "m_Materials":[ptr(43,1),ptr(0),ptr(44),ptr(43,1)],
            "m_Enabled":True,"m_FlipX":True,"m_FlipY":False,"m_DrawMode":0,
            "m_SortingLayerID":-34,"m_SortingOrder":-2,
            "m_Color":{"r":-0.0,"g":0.5,"b":1.0,"a":0.25}}
        self.owner={"m_Component":[{"component":ptr(2)},{"component":ptr(3)}]}
        sprite={"m_SpriteAtlas":ptr(0),"m_RD":{"texture":ptr(44),"alphaTexture":ptr(0),
                "textureRect":{"x":0.,"y":0.,"width":8.,"height":16.},"settingsRaw":0}}
        self.tables={}
        self.table("level12",[(1,"GameObject",self.owner),(2,"Transform",{}),
                              (3,"SpriteRenderer",self.renderer),(44,"Material",{})],
                   [SimpleNamespace(path="sharedassets12.assets",guid=bytes(16),type=0)])
        self.table("sharedassets12.assets",[(42,"Sprite",sprite),(43,"Material",{}),(44,"Texture2D",{})],[])
        self.plan={"schema":1,"status":"verified_original_root_pack_structure","build_index":12,
                   "serialized_file":"level12","roots":[{"owners":[{"game_object":1,"components":[
                       {"type":"Transform","path_id":2,"source_status":"decoded"},
                       {"type":"SpriteRenderer","path_id":3,"source_status":"decoded"}]}]}]}

    def table(self,name,rows,externals):
        (self.root/name).touch()
        source=SimpleNamespace(name=name,externals=externals)
        def reader(tree):
            def strict(*,check_read):
                self.assertIs(check_read,True)
                return tree
            return strict
        self.tables[name]=SimpleNamespace(file=source,objects=[
            SimpleNamespace(path_id=pid,type=SimpleNamespace(name=kind),assets_file=source,
                            parse_as_dict=reader(tree)) for pid,kind,tree in rows])

    def rows(self):
        resolver=LocalExternalResolver(self.root,lambda p:self.tables[Path(p).name])
        return stage_renderer_sources(self.plan,resolver)

    def test_exact_forest_component_slot_state_and_texture_namespace(self):
        row,=self.rows()
        self.assertEqual(row.ordinal,1)
        self.assertEqual(row.appearance,(1,1,0,0,0xffffffde,0xfffffffe,
                                        (0x80000000,0x3f000000,0x3f800000,0x3e800000)))
        self.assertEqual(row.texture_receipt["texture"],("sharedassets12.assets",44,"Texture2D"))
        self.assertEqual([p.target for p in row.links.materials],[
            ("sharedassets12.assets",43,"Material"),None,("level12",44,"Material"),
            ("sharedassets12.assets",43,"Material")])
        self.assertNotIn("sharedassets",repr(row))

    def test_wrong_component_slot_or_pointer_refuses(self):
        self.owner["m_Component"].reverse()
        with self.assertRaisesRegex(SpriteLinkError,"owner_slot_unverified"):
            self.rows()
        self.owner["m_Component"].reverse()
        self.renderer["m_Materials"]=[ptr(0,1)]
        with self.assertRaisesRegex(SpriteLinkError,"asset_pointer_unverified"):
            self.rows()

    def test_original_source_requires_same_private_world_digest(self):
        plan=dict(self.plan,serialized_sha256=hashlib.sha256(b"").hexdigest())
        rows=load_original_stage_renderers(self.root.parent,plan,loader=lambda p:self.tables[Path(p).name])
        self.assertEqual(rows,self.rows())
        (self.root/"level12").write_bytes(b"changed")
        with self.assertRaisesRegex(SpriteLinkError,"world_source_changed"):
            load_original_stage_renderers(self.root.parent,plan,loader=lambda p:self.tables[Path(p).name])

    def test_title_has_its_own_namespace_and_requires_exact_scene_digest(self):
        old=self.tables["level12"]
        self.table("level1",[(r.path_id,r.type.name,r.parse_as_dict(check_read=True))
                             for r in old.objects],old.file.externals)
        p=self.plan|{"build_index":1,"serialized_file":"level1","status":"verified_original_title_structure",
                     "serialized_sha256":hashlib.sha256(b"").hexdigest()}
        load=lambda p:self.tables[Path(p).name]
        rows=load_original_stage_renderers(self.root.parent,p,loader=load)
        self.assertEqual(rows[0].links.renderer,("level1",3,"SpriteRenderer"))
        self.assertEqual(rows[0].links.materials[2].target,("level1",44,"Material"))
        fixture=SimpleNamespace(build_index=1,owners=(None,),member_paths=(1,2,3),components=(
            (0,0x02fffffe,4),(0,0x02fffff6,28)))
        self.assertEqual(bind_stage_renderer_indices(fixture,rows)[0][0][1],1)
        fixture.build_index=12
        with self.assertRaisesRegex(SpriteLinkError,"forest_owner_unverified"):
            bind_stage_renderer_indices(fixture,rows)
        with self.assertRaisesRegex(SpriteLinkError,"wrong_scene"):
            load_original_stage_renderers(self.root.parent,p|{"serialized_file":"level12"},loader=load)

    def test_opening_uses_exact_level0_slots_and_can_represent_no_sprite(self):
        old=self.tables["level12"]
        self.table("level0",[(r.path_id,r.type.name,r.parse_as_dict(check_read=True))
                             for r in old.objects],old.file.externals)
        p=self.plan|{"build_index":0,"serialized_file":"level0","status":"verified_original_boot_structure",
                     "serialized_sha256":hashlib.sha256(b"").hexdigest()}
        rows=load_original_stage_renderers(self.root.parent,p,loader=lambda p:self.tables[Path(p).name])
        self.assertEqual(rows[0].links.renderer,("level0",3,"SpriteRenderer"))
        fixture=SimpleNamespace(build_index=0,owners=(None,),member_paths=(1,2,3),components=(
            (0,0x02fffffe,4),(0,0x02fffff6,28)))
        self.assertIn(b"cup_boot_scene_forest_contract",render_private_boot_sprite_catalog(fixture,rows))
        with self.assertRaisesRegex(SpriteLinkError,"inventory_incomplete"):
            render_private_boot_sprite_catalog(fixture,())
        fixture.components=((0,0x02fffffe,4),)
        fixture.member_paths=(1,2)
        self.assertIn(b"cup_original_boot_sprites={1u,1u,0u,0}",render_private_boot_sprite_catalog(fixture,()))
        with self.assertRaisesRegex(SpriteLinkError,"wrong_scene"):
            render_private_title_sprite_catalog(fixture,())

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_title_catalog_hydrates_before_any_renderer_appears(self):
        self.verify_catalog(1)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_boot_catalog_hydrates_before_any_renderer_appears(self):
        self.verify_catalog(0)

    def verify_catalog(self,index):
        scope=f"level{index}"
        one,=self.rows()
        orig=one.links
        def title_scope(link):
            if not link.target or link.target[0]!="level12":
                return link
            return replace(link,target=(scope,*link.target[1:]))
        one=replace(one,owner=(scope,1,"GameObject"),links=replace(orig,
            renderer=(scope,3,"SpriteRenderer"),materials=tuple(map(title_scope,orig.materials))))
        # Two renderers share assets, but the last original material in the
        # second row is unavailable at first. No renderer publishes early.
        two=replace(one,ordinal=2,links=replace(one.links,renderer=(scope,4,"SpriteRenderer"),
            materials=(replace(one.links.materials[0],target=("sharedassets12.assets",55,"Material")),)))
        forest=SimpleNamespace(build_index=index,owners=(None,),member_paths=(1,2,3,4),components=(
            (0,0x02fffffe,4),(0,0x02fffff6,28),(0,0x02fffff6,28)))
        generate=render_private_title_sprite_catalog if index else render_private_boot_sprite_catalog
        fixture=r"""
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
static _Alignas(8) unsigned char arena[8192];
static CupTitleSpriteBindings state;
static CupBoundSpriteLinks links[2];
static unsigned char *asset[4];
static int ready;
static const unsigned char *resolve(void *ctx,uint32_t type,CupRenderObjectKey key)
{
    if (ctx!=&ready || !state.busy) return 0;
    if (type==CUP_U_SPRITE_ASSET && key.file==2u && key.path_lo==42u) return asset[0];
    if (type==CUP_U_MATERIAL_ASSET && key.file==2u && key.path_lo==43u) return asset[1];
    if (type==CUP_U_MATERIAL_ASSET && key.file==1u && key.path_lo==44u) return asset[2];
    if (type==CUP_U_MATERIAL_ASSET && key.file==2u && key.path_lo==55u && ready) return asset[3];
    return 0;
}
static const CupPrefabOwnerSpec owners[]={{.payload_bytes=4u,.parent_owner_index=UINT32_MAX}};
static const CupPrefabComponentSpec specs[]={
        {0,CUP_NATIVE_TRANSFORM,4},{0,CUP_NATIVE_SPRITE_RENDERER,28},{0,CUP_NATIVE_SPRITE_RENDERER,28}};
const CupSceneForestContract cup_title_scene_forest_contract={1,1,1,3,owners,specs};

int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    const uint32_t g=cup_rt_generation();
    unsigned char *og=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4u);
    unsigned char *tr=cup_rt_new(CUP_NATIVE_TRANSFORM,4u);
    unsigned char *a=cup_rt_new(CUP_NATIVE_SPRITE_RENDERER,28u),*b=cup_rt_new(CUP_NATIVE_SPRITE_RENDERER,28u);
    if (!og || !tr || !a || !b || !cup_u_register(og,og) || !cup_u_register(tr,og) ||
        !cup_u_register(a,og) || !cup_u_register(b,og)) return 2;
    asset[0]=cup_u_new_render_asset_identity(CUP_U_SPRITE_ASSET,(CupRenderObjectKey){2,42,0});
    asset[1]=cup_u_new_render_asset_identity(CUP_U_MATERIAL_ASSET,(CupRenderObjectKey){2,43,0});
    asset[2]=cup_u_new_render_asset_identity(CUP_U_MATERIAL_ASSET,(CupRenderObjectKey){1,44,0});
    asset[3]=cup_u_new_render_asset_identity(CUP_U_MATERIAL_ASSET,(CupRenderObjectKey){2,55,0});
    if (!asset[0] || !asset[1] || !asset[2] || !asset[3]) return 3;
    unsigned char *os[]={og},*cs[]={tr,a,b};
    const CupVerifiedSceneForestInstance scene={g,12,1,3,os,cs,0,0,0,0,0};
    CupSpriteRendererAppearance old;
    if (cup_original_title_bind_sprites(&state,&scene,links,2,resolve,&ready) ||
        links[0].generation || links[1].generation ||
        cup_u_read_sprite_renderer_appearance(a,&old) || cup_u_read_sprite_renderer_appearance(b,&old)) return 4;
    ready=1;
    if (!cup_original_title_bind_sprites(&state,&scene,links,2,resolve,&ready) ||
        cup_original_title_bind_sprites(&state,&scene,links,2,resolve,&ready) ||
        cup_title_sprites_read(&state,13,b) || cup_title_sprites_read(&state,12,a)!=&links[0] ||
        cup_title_sprites_read(&state,12,b)!=&links[1] ||
        !cup_u_read_sprite_renderer_appearance(b,&old) || old.rgba[0]!=0x80000000u ||
        old.sorting_order_bits!=0xfffffffeu) return 5;
    const unsigned char *material=0;
    if (!cup_u_read_material_link(&links[1],b,0,&material) || material!=asset[3] ||
        !cup_rt_bind_arena(arena,sizeof arena) || cup_title_sprites_read(&state,12,b)) return 6;
    return 0;
}
"""
        if not index:
            fixture=(fixture.replace("cup_original_title_bind_sprites","cup_original_boot_bind_sprites")
                     .replace("{g,12,1,3,os,cs", "{g,0,1,3,os,cs")
                     .replace("cup_title_sprites_read(&state,12,", "cup_boot_sprites_read(&state,")
                     .replace("cup_title_scene_forest_contract={1,", "cup_boot_scene_forest_contract={0,"))
        code=generate(forest,(one,two)).decode("ascii")+fixture
        run_private_arm11(code,os.environ["ARM11_CC"],extra_sources=("cuphead_title_sprite_bindings.c",
                          "cuphead_unity_sprite_links.c","cuphead_unity_sprite_state.c"))

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_source_data_flows_into_exact_native_state_and_order(self):
        row,=self.rows()
        forest=SimpleNamespace(build_index=12,owners=(None,),member_paths=(1,2,3),components=(
            (0,0x02fffffe,4),(0,0x02fffff6,28)))
        bound,assets=bind_stage_renderer_indices(forest,(row,))
        [(owner_index,component_index,(renderer,sprite,materials),appearance)]=bound
        self.assertEqual((owner_index,component_index),(0,1))
        forest.member_paths=(1,3,2)
        with self.assertRaisesRegex(SpriteLinkError,"forest_slot_unverified"):
            bind_stage_renderer_indices(forest,(row,))
        def c(x):
            if isinstance(x,tuple):
                return "{"+",".join(map(c,x))+"}"
            return str(x)+"u"
        asset_rows=tuple((0x02fffff4 if k=="Sprite" else 0x02fffff3,v,0) for k,v in assets)
        code=r"""
#include "cuphead_stage_sprite_renderer.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_create.h"
static _Alignas(8) unsigned char arena[4096];
static struct {uint32_t type; CupRenderObjectKey key; unsigned char *handle;} assets[] = @assets@;
static const CupRenderObjectKey mats[] = @mats@;
static const CupSpriteAuthoredLinks link = {@renderer@,@sprite@,mats,4};
static const CupSpriteRendererAppearance want = @appearance@;
static CupBoundSpriteLinks state;
static unsigned char *owner,*renderer;
static unsigned calls;
static const unsigned char *resolve(void *ctx,uint32_t t,CupRenderObjectKey k) {
    CupSpriteRendererAppearance before;
    if (cup_u_read_sprite_renderer_appearance(renderer,&before) ||
        cup_u_stage_publish_renderer(cup_rt_generation(),owner,renderer,link.renderer,&link,&want,resolve,ctx,&state))
        return 0;
    ++calls;
    for (unsigned i=0;i<sizeof assets/sizeof assets[0];++i)
        if (assets[i].type==t && assets[i].key.file==k.file &&
            assets[i].key.path_lo==k.path_lo && assets[i].key.path_hi==k.path_hi)
            return assets[i].handle;
    return 0;
}
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    const uint32_t g=cup_rt_generation();
    owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    renderer=cup_rt_new(CUP_NATIVE_SPRITE_RENDERER,cup_u_sprite_renderer_payload_bytes());
    if (!cup_u_register(owner,owner) || !cup_u_register(renderer,owner)) return 2;
    for (unsigned i=0;i<sizeof assets/sizeof assets[0];++i) {
        assets[i].handle=cup_u_new_render_asset_identity(assets[i].type,assets[i].key);
        if (!assets[i].handle) return 3;
    }
    CupSpriteRendererAppearance got;
    if (cup_u_stage_publish_renderer(g,renderer,renderer,link.renderer,&link,&want,resolve,0,&state) ||
        cup_u_stage_publish_renderer(g,owner,renderer,link.renderer,&link,&want,0,0,&state) ||
        state.generation || cup_u_read_sprite_renderer_appearance(renderer,&got) ||
        !cup_u_stage_publish_renderer(g,owner,renderer,link.renderer,&link,&want,resolve,0,&state) ||
        calls!=4 || !cup_u_read_sprite_renderer_appearance(renderer,&got) ||
        got.enabled!=1 || got.flip_x!=1 || got.flip_y || got.draw_mode ||
        got.sorting_layer_id!=0xffffffdeu || got.sorting_order_bits!=0xfffffffeu ||
        got.rgba[0]!=0x80000000u || got.rgba[1]!=0x3f000000u ||
        got.rgba[2]!=0x3f800000u || got.rgba[3]!=0x3e800000u)
        return 4;
    const unsigned char *p=0;
    uint32_t n=0;
    if (!cup_u_read_sprite_link(&state,renderer,&p,&n) || p!=assets[0].handle || n!=4)
        return 5;
    const unsigned char *expect[]={assets[1].handle,0,assets[2].handle,assets[1].handle};
    for (unsigned i=0;i<n;++i)
        if (!cup_u_read_material_link(&state,renderer,i,&p) || p!=expect[i])
            return 6;
    if (cup_u_stage_publish_renderer(g,owner,renderer,link.renderer,&link,&want,resolve,0,&state) ||
        calls!=4)
        return 7;
    return 0;
}
"""
        for key,value in {"assets":asset_rows,"mats":materials,"renderer":renderer,
                          "sprite":sprite,"appearance":appearance}.items():
            code=code.replace("@"+key+"@",c(value))
        run_private_arm11(code,os.environ["ARM11_CC"],extra_sources=(
            "cuphead_stage_sprite_renderer.c","cuphead_unity_sprite_links.c","cuphead_unity_sprite_state.c"))
