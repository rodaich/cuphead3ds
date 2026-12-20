"""Lower the verified SceneLoader alpha path for the original linked UI Image."""
from hashlib import sha256

from .cuphead_boot_prefab_abi import UI_NATIVE_BASE
from .cuphead_collision_layout import blob, CilMethodBody, _DnfileMethodBodyReader, rows, type_name
from .cuphead_level_scene_lookup_arm import GAME_SHA
from .cuphead_original_scene_handoff import body, checked_method, row, token
from .cuphead_playerinput_layout import coded_index, playerinput_layout_from_metadata
from .cuphead_scene_loader_instance_arm import GAME, OWNER
from .cuphead_stage_managed_storage import RawStorage

ICON, ALPHA, ICON_FIELD = 0x06004441, 0x06004443, 0x040049e0
UI, GRAPHIC, IMAGE, MASKABLE, UTILITY = "UnityEngine.UI", 0x02000049, 0x0200004e, 0x02000062, 0x02000075
COLOR_FIELD = 0x04000110


def need(ok):
    if not ok:
        raise ValueError("original_scene_loader_alpha_unverified")


def digest(code):
    return sha256(b"".join(i.get_bytes() for i in code)).hexdigest()


def prove(md,audit,sha):
    need(sha==GAME_SHA)
    pe=md.game
    t=pe.net.mdtables
    for tok,name,sig,locals_,hash_,edges in (
        (ICON,"SetIconAlpha","2001010c","","a0741594d8bb67d6dc1699d94817fe3405171b5c420c942b0e6685694dd359ec",
         {2:ICON_FIELD,4:ALPHA}),
        (ALPHA,"SetImageAlpha","20020112550c","07011165","15c4fe815152fc61138b5f8e3a7d185fb263daf017bf6d0ec03202206f80f33a",
         {1:0x0a000389,5:0x0a000278,8:0x0a00038a}),
    ):
        m=checked_method(t,OWNER,tok,"SceneLoader",name,sig,False)
        code=body(pe,audit[tok],m,GAME,name,sig,locals_)
        need(not m.Flags.mdVirtual and digest(code)==hash_
             and all(token(code[i])==edge for i,edge in edges.items()))

    icon=row(t,"Field",ICON_FIELD)
    need(any(x.row is icon for x in row(t,"TypeDef",OWNER).FieldList) and str(icon.Name)=="icon"
         and blob(icon.Signature).hex()=="061255" and not icon.Flags.fdStatic and not icon.Flags.fdNotSerialized)
    ui,image,scope=md.resolve_ref(t,row(t,"TypeRef",0x01000015))
    need(scope==UI and image is row(ui,"TypeDef",IMAGE) and type_name(image)=="UnityEngine.UI.Image")
    image_pe=md.load(md.directory/(UI+".dll"))
    need(image_pe.net.mdtables is ui)
    maskable,graphic=row(ui,"TypeDef",MASKABLE),row(ui,"TypeDef",GRAPHIC)
    need(image.Extends.row is maskable and maskable.Extends.row is graphic
         and type_name(maskable)=="UnityEngine.UI.MaskableGraphic" and type_name(graphic)=="UnityEngine.UI.Graphic")
    names={"get_color","set_color","SetVerticesDirty"}
    for derived in (image,maskable):
        need(not any(str(m.row.Name) in names for m in derived.MethodList)
             and not any(x.Class.row is derived and str(x.MethodDeclaration.row.Name) in names
                         for x in rows(ui,"MethodImpl")))

    for i,n,sig in ((0x389,"get_color","20001165"),(0x38a,"set_color","2001011165")):
        ref=row(t,"MemberRef",0x0a000000|i)
        tables,decl,scope=md.resolve_ref(t,ref.Class.row)
        need((str(ref.Name),blob(ref.Signature).hex())==(n,sig)
             and tables is ui and decl is graphic and scope==UI)

    raw=RawStorage(md,sha)

    def resolve_color(ref):
        return raw.scoped(ref,"UnityEngine.CoreModule","UnityEngine.Color")

    def color_link(tables,sig,index):
        coded,end=coded_index(bytes.fromhex(sig),index)
        need(end*2==len(sig) and coded&3==1)
        return resolve_color(row(tables,"TypeRef",0x01000000|(coded>>2)))

    core,color=color_link(t,"20001165",3)
    ui_core,ui_color=color_link(ui,"061131",2)
    need(core is ui_core and color is ui_color
         and type_name(color)=="UnityEngine.Color")
    need(md.value_layout(core,color)==(16,4,(),((0,4),(4,4),(8,4),(12,4))))
    color_fields=[f.row for f in color.FieldList if not f.row.Flags.fdStatic]
    need([(str(f.Name),blob(f.Signature).hex()) for f in color_fields]==[(c,"060c") for c in "rgba"])
    for tables,tok,name in [(t,0x0a000278,"a"),*((ui,0x0a0000ca+i,ch) for i,ch in enumerate("rgba"))]:
        ref=row(tables,"MemberRef",tok)
        tables_,decl=resolve_color(ref.Class.row)
        need(tables_ is core and decl is color and str(ref.Name)==name
             and blob(ref.Signature).hex()=="060c")

    field=row(ui,"Field",COLOR_FIELD)
    need(any(f.row is field for f in graphic.FieldList) and str(field.Name)=="m_Color"
         and blob(field.Signature).hex()=="061131" and not field.Flags.fdStatic)
    for tok,owner,ty,n,sig,static,hash_,edges in (
        (0x0600022b,GRAPHIC,"Graphic","get_color","20001131",False,
         "c5b86395721632cd762615dbb22f62b8c18497852bca44b2d0568c13e7f4b5ac",{2:COLOR_FIELD}),
        (0x0600022c,GRAPHIC,"Graphic","set_color","2001011131",False,
         "172cec07ea14b492aeb99b88b782e90af24865a4184b5011bf7d9921ba1d71f6",
         {2:COLOR_FIELD,4:0x0600045c,7:0x06000233}),
        (0x0600045c,UTILITY,"SetPropertyUtility","SetColor","0002021011311131",True,
         "e817fa90afbc91f4976dcf10c4259dd98083fc9885df9562408c6d632047a7b8",
         {j+delta:0x0a0000ca+i for i,j in enumerate((2,7,12,17)) for delta in (0,2)}),
        (0x06000233,GRAPHIC,"Graphic","SetVerticesDirty","200001",False,
         "9e73d1bb4f5515083f6519047b87fc825165475996fbc94056603ccf4116651d",
         {9:0x0600019a}),
    ):
        m=checked_method(ui,owner,tok,UI+"."+ty,n,sig,static)
        b=CilMethodBody(_DnfileMethodBodyReader(image_pe,m))
        need(not b.exception_handlers and m.Flags.mdVirtual!=static and digest(b.instructions)==hash_
             and all(token(b.instructions[j])==e for j,e in edges.items()))

    canonical=(playerinput_layout_from_metadata(md,sha),)
    loader=raw.build((GAME,"","SceneLoader"),canonical)
    storage=raw.linked_ui().build((UI+".dll",UI,"Image"),canonical)
    size=loader["authoritative_component"]["instance_payload_bytes"]
    image_size=storage["authoritative_component"]["instance_payload_bytes"]
    need(storage["authoritative_component"]["typedef_token"]==IMAGE
         and f"0x{COLOR_FIELD:08x}" in storage["verified_rgba_fields"])
    return (size,loader["fields"][f"0x{ICON_FIELD:08x}"]["offset"],UI_NATIVE_BASE|(IMAGE&0xfffff),
            image_size,storage["fields"][f"0x{COLOR_FIELD:08x}"]["offset"])


def emit(proof):
    size,icon,tag,image_size,color=proof
    need(all(type(x) is int and x%4==0 and 0<=x<=65532 for x in (size,icon,image_size,color))
         and icon<=size-4 and color<=image_size-16 and UI_NATIVE_BASE<tag<UI_NATIVE_BASE+0x100000)
    return r'''
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
#define ALPHA_LOADER_SIZE @loader_size@u
#define ALPHA_ICON_OFFSET @icon_offset@u
#define ALPHA_IMAGE_TAG UINT32_C(@image_tag@)
#define ALPHA_IMAGE_SIZE @image_size@u
#define ALPHA_COLOR_OFFSET @color_offset@u
/* Exact linked UnityEngine.UI.Graphic.SetVerticesDirty, not a no-op. */
extern void cup_ui_graphic_set_vertices_dirty(unsigned char *image);

static uint32_t alpha_read_word(const unsigned char *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1]<<8) | ((uint32_t)p[2]<<16) | ((uint32_t)p[3]<<24);
}
static void alpha_write_word(unsigned char *p,uint32_t bits) {
    for (unsigned i=0;i<4;++i) p[i]=(unsigned char)(bits>>(8u*i));
}
static int alpha_binary32_equal(uint32_t a,uint32_t b) {
    uint32_t ma=a & UINT32_C(0x7fffffff), mb=b & UINT32_C(0x7fffffff);
    /* SetColor uses bne.un, not Color.Equals or approximate Vector4 equality. */
    return ma<=UINT32_C(0x7f800000) && mb<=UINT32_C(0x7f800000) && (a==b || !(ma|mb));
}
void cup_aot_06004443(unsigned char *self,unsigned char *image,float alpha) {
    union {float f;uint32_t bits;} incoming={.f=alpha};
    (void)self; /* The original does not read its receiver. */
    if (!cup_rt_matches_payload(image,ALPHA_IMAGE_TAG,ALPHA_IMAGE_SIZE) ||
        !cup_u_is_registered_component(image,ALPHA_IMAGE_TAG)) __builtin_trap();
    unsigned char *color=image+ALPHA_COLOR_OFFSET;
    uint32_t r=alpha_read_word(color),g=alpha_read_word(color+4),b=alpha_read_word(color+8);
    if (alpha_binary32_equal(r,r) && alpha_binary32_equal(g,g) && alpha_binary32_equal(b,b) &&
        alpha_binary32_equal(alpha_read_word(color+12),incoming.bits)) return;
    /* Original stobj publishes the whole Color before invoking the dirty handler. */
    alpha_write_word(color,r); alpha_write_word(color+4,g); alpha_write_word(color+8,b);
    alpha_write_word(color+12,incoming.bits);
    cup_ui_graphic_set_vertices_dirty(image);
}
void cup_aot_06004441(unsigned char *self,float alpha) {
    if (!cup_rt_matches_payload(self,UINT32_C(0x02000afc),ALPHA_LOADER_SIZE) ||
        !cup_u_is_registered_component(self,UINT32_C(0x02000afc))) __builtin_trap();
    unsigned char *image=(unsigned char *)(uintptr_t)alpha_read_word(self+ALPHA_ICON_OFFSET);
    cup_aot_06004443(self,image,alpha);
}
'''.replace("@loader_size@",str(size)).replace("@icon_offset@",str(icon)).replace(
        "@image_tag@",hex(tag)).replace("@image_size@",str(image_size)).replace("@color_offset@",str(color))


def verify_words(source,compiler):
    from .cuphead_player_template_native import run_private_arm11
    run_private_arm11(source+r"""
static _Alignas(8) unsigned char arena[4096];
static unsigned char *icon;
static unsigned dirty;
static uint32_t expected;
void cup_ui_graphic_set_vertices_dirty(unsigned char *obj) {
    if (obj!=icon || alpha_read_word(icon+ALPHA_COLOR_OFFSET+12)!=expected) __builtin_trap();
    ++dirty;
}
static void set_alpha(unsigned char *loader,uint32_t bits) {
    union {uint32_t bits;float f;} value={.bits=bits};
    expected=bits;
    cup_aot_06004441(loader,value.f);
}
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *go=cup_rt_new(UINT32_C(0x02ffffff),4);
    unsigned char *loader=cup_rt_new(UINT32_C(0x02000afc),ALPHA_LOADER_SIZE);
    icon=cup_rt_new(ALPHA_IMAGE_TAG,ALPHA_IMAGE_SIZE);
    if (!go || !loader || !icon || !cup_u_register(go,go) || !cup_u_register(loader,go) ||
        !cup_u_register(icon,go) || !cup_rt_store_ref(loader+ALPHA_ICON_OFFSET,icon,ALPHA_IMAGE_TAG)) return 2;
    unsigned char *color=icon+ALPHA_COLOR_OFFSET;
    alpha_write_word(color,UINT32_C(0x00000001));
    alpha_write_word(color+4,UINT32_C(0x80000000));
    alpha_write_word(color+8,UINT32_C(0x3f800000));
    alpha_write_word(color+12,UINT32_C(0x80000000));
    set_alpha(loader,0u);
    if (dirty || alpha_read_word(color+12)!=UINT32_C(0x80000000)) return 3;
    set_alpha(loader,UINT32_C(0x00000001));
    set_alpha(loader,UINT32_C(0x00000001));
    if (dirty!=1) return 4;
    set_alpha(loader,UINT32_C(0x7fc00123));
    set_alpha(loader,UINT32_C(0x7fc00123));
    if (dirty!=3 || alpha_read_word(color)!=1u ||
        alpha_read_word(color+4)!=UINT32_C(0x80000000) ||
        alpha_read_word(color+8)!=UINT32_C(0x3f800000)) return 5;
    set_alpha(loader,UINT32_C(0x3f000000));
    alpha_write_word(color,UINT32_C(0x7fc01234));
    set_alpha(loader,UINT32_C(0x3f000000));
    if (dirty!=5 || alpha_read_word(color)!=UINT32_C(0x7fc01234)) return 6;
    return 0;
}
""",compiler)
