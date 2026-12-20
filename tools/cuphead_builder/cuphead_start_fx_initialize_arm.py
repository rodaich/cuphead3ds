"""Lower the authenticated opening image-effect initialization and lifecycle."""
from hashlib import sha256

from .cuphead_collision_layout import blob,rows,table_name,type_name
from .cuphead_playerinput_layout import playerinput_layout_from_metadata
from .cuphead_stage_managed_storage import RawStorage
from .cuphead_transform_list_proof import (
    GAME,CilMethodBody,_DnfileMethodBodyReader,at,exact_body,exact_method,same_assembly,
)

LABEL="start_fx_initializer_original_unverified"
FX="ChromaticAberrationFilmGrain"
BASE="UnityStandardAssets.ImageEffects.PostEffectsBase"
BODIES={
    0x06000d54:(0x3e2,"Initialize","2001011d1280a5","b6334b5f0a95d35e3db8254059e72575f15afdbde79a9db8393492e7a849e2c3"),
    0x06000d55:(0x3e2,"animate_cr","20001251","4fdc4bc64173c50a31fd0743584b2eb3c61fb91fa703fedc397f275a960959d0"),
    0x06000d4c:(0x3df,"OnDisable","200001","caf4e5f0041ee9506e49d7da75923de1b813253f4dedeb3182a8d8dcbb00f386"),
    0x06000d58:(0x3e2,"OnDisable","200001","1901f8e19487f60e705fd310ed9cb3f621332f4de81735285a92a4130c2c1469"),
    0x0600523a:(0xce1,"OnEnable","200001","76f23945f430b1354edca34f03112b59883e1db31b4f62280484bdf925b5c8b4"),
    0x06005b41:(0xe8a,".ctor","200001","35063fe8f70a26e6e6e5b76c461da04bb3d8e0c1d6196a646fdc62780e7259dd"),
}
FIELDS={
    "0x040056af":(2,"0602","0x02000ce1"),
    "0x040016cd":(8,"06124d","0x020003e2"),
    "0x040016cf":(12,"061180a1","0x020003e2"),
    "0x040016d1":(32,"0602","0x020003e2"),
    "0x040016d2":(36,"0608","0x020003e2"),
    "0x040016d3":(40,"0608","0x020003e2"),
    "0x040016d4":(44,"06112d","0x020003e2"),
    "0x040016d5":(52,"06112d","0x020003e2"),
    "0x040016d6":(60,"06112d","0x020003e2"),
    "0x040016d7":(68,"061d1280a5","0x020003e2"),
    "0x040016d8":(72,"06112d","0x020003e2"),
    "0x040016d9":(80,"06112d","0x020003e2"),
    "0x040016da":(88,"06112d","0x020003e2"),
}


def need(ok):
    if not ok:
        raise ValueError(LABEL)


def verify_archive(game):
    for token,(owner,name,sig,digest) in BODIES.items():
        row=game[token]
        need(tuple(row.get(k) for k in ("assembly","declaring_type_token","name","signature_hex",
                                       "is_static","exception_handlers"))==
             (GAME,f"0x{0x02000000|owner:08x}",name,sig,False,[]) and
             sha256(bytes.fromhex("".join(i["bytes"] for i in row["instructions"]))).hexdigest()==digest)


def prove(md,game,digest):
    verify_archive(game)
    t=md.game.net.mdtables
    for token,(owner,name,sig,_) in BODIES.items():
        exact_body(md.game,game,owner,token&0xffffff,name,sig)
    raw=RawStorage(md,digest)
    fx,base,anim=(at(t,"TypeDef",i) for i in (0x3e2,0xce1,0xe8a))
    need(type_name(fx)==FX and type_name(base)==BASE and table_name(fx.Extends)=="TypeDef" and
         fx.Extends.row is base and
         not any(str(m.row.Name)=="OnEnable" for m in fx.MethodList) and
         sum(n.NestedClass.row is anim and n.EnclosingClass.row is fx for n in rows(t,"NestedClass"))==1)
    canon=(playerinput_layout_from_metadata(md,digest),)
    blur=at(t,"TypeDef",0x3df)
    blur_abi=raw.build((GAME,"","BlurGamma"),canon)
    blur_flag=blur_abi["fields"]["0x040056af"]
    need(type_name(blur)=="BlurGamma" and table_name(blur.Extends)=="TypeDef" and blur.Extends.row is base and
         not any(str(m.row.Name)=="OnEnable" for m in blur.MethodList) and
         blur_abi["object_sizes"]["0x020003df"]==20 and
         (blur_flag["offset"],blur_flag["signature_hex"])==(2,"0602"))
    blur_material=blur_abi["fields"]["0x040016c1"]
    need((blur_material["offset"],blur_material["signature_hex"])==(16,"06124d"))
    exact_body(md.game,game,0x3df,0xd4c,"OnDisable","200001",
               edges={1:0x040016c1,2:0x0a000163,5:0x040016c1,6:0x0a000634})
    storage=raw.build((GAME,"",FX),canon)
    need(storage["object_sizes"]["0x020003e2"]==96 and storage["object_sizes"]["0x02000ce1"]==4)
    for token,(off,sig,owner) in FIELDS.items():
        field=storage["fields"][token]
        need((field["offset"],field["signature_hex"],field["owner_token"])==(off,sig,owner))
    vector=at(t,"TypeRef",0xb)
    need(type_name(vector)=="UnityEngine.Vector2" and raw.value_shape(0x2d)==(8,4))
    need(tuple(raw.row_fields(anim))==(
        ("0x0400602b","<t>__0",b"\x06\x0c"),("0x0400602c","<loopsUntilFullLoop>__0",b"\x06\x08"),
        ("0x0400602d","$this",b"\x06\x12\x8f\x88"),("0x0400602e","$current",b"\x06\x1c"),
        ("0x0400602f","$disposing",b"\x06\x02"),("0x04006030","$PC",b"\x06\x08")))
    clr=md.load(md.directory/"mscorlib.dll")
    ct=clr.net.mdtables
    assembly=at(ct,"Assembly",1)
    need(anim.Flags.tdAutoLayout and not anim.Flags.tdInterface and not anim.Flags.tdAbstract and
         id(anim) not in raw.explicit and id(anim) not in raw.generic and table_name(anim.Extends)=="TypeRef" and
         type_name(anim.Extends.row)=="System.Object" and
         same_assembly(anim.Extends.row.ResolutionScope,assembly,"mscorlib"))
    ctor=at(t,"MemberRef",0x18c)
    need(table_name(ctor.Class)=="TypeRef" and ctor.Class.row is anim.Extends.row and
         str(ctor.Name)==".ctor" and blob(ctor.Signature).hex()=="200001")
    root,=(r for r in rows(ct,"TypeDef") if type_name(r)=="System.Object")
    constructor,=(m.row for m in root.MethodList if str(m.row.Name)==".ctor" and blob(m.row.Signature).hex()=="200001")
    body=CilMethodBody(_DnfileMethodBodyReader(clr,constructor))
    need(not root.FieldList and not body.exception_handlers and
         b"".join(i.get_bytes() for i in body.instructions)==b"\x2a")
    for rid,cls,name,sig,owner,native,static in (
        (0x22b,"UnityEngine.Behaviour","set_enabled","20010102",0x1e,0x218,False),
        (0x640,"UnityEngine.SystemInfo","get_supportsImageEffects","000002",0x14,0x1de,True),
    ):
        member=at(t,"MemberRef",rid)
        need(table_name(member.Class)=="TypeRef" and type_name(member.Class.row)==cls and
             str(member.Name)==name and blob(member.Signature).hex()==sig)
        core,engine,module=md.resolve_ref(t,member.Class.row)
        method=exact_method(core,owner,native,name,sig)
        need(module=="UnityEngine.CoreModule" and engine is at(core,"TypeDef",owner) and
             method.Flags.mdStatic==static and not method.Rva and method.ImplFlags.miInternalCall)
    # Resolve identity of original Unity Object truth/destruction member refs.
    for rid,name,sig in ((0x163,"op_Implicit","000102128205"),
                         (0x634,"DestroyImmediate","000101128205")):
        member=at(t,"MemberRef",rid)
        need(table_name(member.Class)=="TypeRef" and type_name(member.Class.row)=="UnityEngine.Object" and
             str(member.Name)==name and blob(member.Signature).hex()==sig and
             md.resolve_ref(t,member.Class.row)[2]=="UnityEngine.CoreModule")
    return True


def emit(game):
    verify_archive(game)
    return _source()


def _source():
    return r"""
#include "cuphead_start_fx_initialize.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_create.h"

static uint32_t fx_init_word(const unsigned char *p)
{
    return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}

static void fx_original_on_enable_body(unsigned char *effect)
{
    effect[2]=1u; /* inherited PostEffectsBase.OnEnable */
}

static int fx_on_enable_registered(unsigned char *effect,uint32_t tag,uint32_t size)
{
    uint32_t enabled=0,active=0;
    if (!cup_rt_matches_payload(effect,tag,size) ||
        !cup_u_is_registered_component(effect,tag) ||
        !cup_u_read_current_behaviour_enabled(effect,&enabled) || !enabled)
        return 0;
    unsigned char *transform=cup_u_get_unique_exact_component(effect,CUP_NATIVE_TRANSFORM);
    if (!cup_u_read_transform_owner_active_in_hierarchy(transform,CUP_NATIVE_TRANSFORM,&active) ||
        !active) return 0;
    fx_original_on_enable_body(effect);
    return 1;
}

int cup_start_fx_on_enable_original(unsigned char *effect)
{ return fx_on_enable_registered(effect,CUP_START_FX_COMPONENT,96u); }

int cup_opening_blur_on_enable_original(unsigned char *blur)
{ return fx_on_enable_registered(blur,CUP_OPENING_BLUR_GAMMA,20u); }

static int fx_original_lifecycle_field(void *opaque,unsigned char *effect,uint32_t enabled,uint32_t offset)
{
    const CupStartFxInitialize *s=opaque;
    if (enabled) {
        fx_original_on_enable_body(effect);
        return 1;
    }
    unsigned char *material=(unsigned char *)(uintptr_t)fx_init_word(effect+offset);
    if (!material) return 1;
    uint32_t live=2u;
    const uint32_t g=cup_rt_generation();
    if (!s->material_truth || !s->material_truth(s->context,material,&live) ||
        g!=cup_rt_generation() || live>1u) return 0;
    /* DestroyImmediate does not clear the managed Material field. */
    return !live || (s->destroy_material_immediately &&
                     s->destroy_material_immediately(s->context,material)==1 &&
                     g==cup_rt_generation());
}

static int fx_original_lifecycle(void *opaque,unsigned char *effect,uint32_t enabled)
{ return fx_original_lifecycle_field(opaque,effect,enabled,8u); }
static int blur_original_lifecycle(void *opaque,unsigned char *blur,uint32_t enabled)
{ return fx_original_lifecycle_field(opaque,blur,enabled,16u); }

int cup_opening_blur_set_enabled_original(const CupStartFxInitialize *s,unsigned char *blur,uint32_t enabled)
{
    return s && cup_rt_matches_payload(blur,CUP_OPENING_BLUR_GAMMA,20u) &&
        cup_u_set_behaviour_enabled_scoped(blur,CUP_OPENING_BLUR_GAMMA,enabled,blur_original_lifecycle,(void *)s);
}

int cup_start_fx_set_enabled_original(const CupStartFxInitialize *s,unsigned char *effect,uint32_t enabled)
{
    return s && cup_rt_matches_payload(effect,CUP_START_FX_COMPONENT,96u) &&
        cup_u_set_behaviour_enabled_scoped(effect,CUP_START_FX_COMPONENT,enabled,fx_original_lifecycle,(void *)s);
}

int cup_start_fx_initialize_original(void *opaque,unsigned char *effect,unsigned char *textures)
{
    CupStartFxInitialize *s=opaque;
    const uint32_t g=cup_rt_generation();
    uint32_t n=0,support=2u;
    if (!s || !s->supports_image_effects ||
        !cup_rt_matches_payload(effect,CUP_START_FX_COMPONENT,96u) ||
        !cup_rt_read_mapped_array_count(textures,CUP_START_FX_TEXTURES,4,0,&n) || !n ||
        !cup_start_fx_set_enabled_original(s,effect,1u) ||
        g!=cup_rt_generation()) return 0;
    for (uint32_t i=0;i<24u;++i) effect[72u+i]=effect[44u+i];
    if (!s->supports_image_effects(s->context,&support) || g!=cup_rt_generation() || support>1u)
        return 0;
    if (!support)
        return cup_start_fx_set_enabled_original(s,effect,0u);
    if (!s->start_animation || !cup_rt_store_ref(effect+68u,textures,CUP_START_FX_TEXTURES)) return 0;
    unsigned char *it=cup_rt_new(CUP_START_FX_ANIMATION_ITERATOR,24u);
    return it && cup_rt_store_ref(it+8u,effect,CUP_START_FX_COMPONENT) &&
        s->start_animation(s->context,effect,it)==1 && g==cup_rt_generation();
}
"""


def verify_arm11(source,compiler):
    from .cuphead_player_template_native import run_private_arm11
    run_private_arm11(source+r"""
#include "cuphead_unity_create.h"

static _Alignas(8) unsigned char arena[12288];
static unsigned char *fx,*material,*textures;
static uint32_t supported,traces,starts;
static void put(unsigned char *p,uint32_t value)
{
    for (unsigned i=0;i<4;++i) p[i]=(unsigned char)(value>>(8u*i));
}
static int supports(void *ctx,uint32_t *out)
{
    uint32_t enabled=2;
    if (ctx!=&supported || !cup_u_read_current_behaviour_enabled(fx,&enabled) || enabled!=1u) return 0;
    for (unsigned i=0;i<24u;++i)
        if (fx[72u+i]!=(unsigned char)(0xffu-i)) return 0;
    *out=supported;
    return 1;
}
static int truth(void *ctx,const unsigned char *obj,uint32_t *out)
{
    uint32_t enabled=2;
    if (ctx!=&supported || obj!=material || !cup_u_read_current_behaviour_enabled(fx,&enabled) ||
        enabled!=0u || ++traces!=1u || fx[2]!=1u) return 0;
    *out=1u;
    return 1;
}
static int destroy(void *ctx,unsigned char *obj)
{
    return ctx==&supported && obj==material && ++traces==2u;
}
static int animate(void *ctx,unsigned char *effect,unsigned char *iter)
{
    return ctx==&supported && effect==fx && ++starts &&
        cup_rt_matches_payload(iter,CUP_START_FX_ANIMATION_ITERATOR,24u) &&
        fx_init_word(iter+8u)==(uint32_t)(uintptr_t)fx &&
        fx_init_word(iter+20u)==0u &&
        fx_init_word(fx+68u)==(uint32_t)(uintptr_t)textures;
}

int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4u),*tr=cup_rt_new(CUP_NATIVE_TRANSFORM,4u);
    fx=cup_rt_new(CUP_START_FX_COMPONENT,96u);
    material=cup_rt_new(0x02f00017,4u);
    textures=cup_rt_new_mapped_array(CUP_START_FX_TEXTURES,1u,4u,0u);
    if (!owner || !tr || !fx || !material || !textures ||
        !cup_u_register(owner,owner) || !cup_u_register(tr,owner) || !cup_u_register(fx,owner) ||
        !cup_u_publish_transform_parent(tr,0,CUP_NATIVE_TRANSFORM) ||
        !cup_u_publish_gameobject_active_self(owner,1u)) return 2;
    const CupAuthoredBehaviour authored={fx,CUP_START_FX_COMPONENT,0u};
    CupStartFxInitialize svc={&supported,supports,truth,destroy,animate};
    if (!cup_u_restore_authored_behaviour_batch(cup_rt_generation(),&authored,1u)) return 3;
    for (unsigned i=0;i<24u;++i) fx[44u+i]=(unsigned char)(0xffu-i);
    put(fx+8u,(uint32_t)(uintptr_t)material);
    uint32_t value=2u;
    if (!cup_start_fx_initialize_original(&svc,fx,textures) || traces!=2u || starts ||
        fx[2]!=1u || fx_init_word(fx+68u) || fx_init_word(fx+8u)!=(uint32_t)(uintptr_t)material ||
        !cup_u_read_current_behaviour_enabled(fx,&value) || value) return 4;
    supported=1u;
    fx[2]=0;
    if (!cup_start_fx_initialize_original(&svc,fx,textures) || traces!=2u || starts!=1u ||
        fx[2]!=1u || !cup_u_read_current_behaviour_enabled(fx,&value) || value!=1u ||
        !cup_u_read_authored_behaviour_enabled(fx,&value) || value) return 5;
    fx[2]=0;
    if (!cup_start_fx_initialize_original(&svc,fx,textures) || traces!=2u || starts!=2u || fx[2]) return 6;
    if (cup_start_fx_initialize_original(&svc,fx,material) || starts!=2u) return 7;
    if (!cup_u_publish_gameobject_active_self(owner,0u) ||
        cup_start_fx_on_enable_original(fx) || fx[2] ||
        !cup_u_publish_gameobject_active_self(owner,1u) ||
        cup_start_fx_on_enable_original(owner) ||
        !cup_start_fx_on_enable_original(fx) || !fx[2] || starts!=2u || traces!=2u ||
        !cup_u_read_authored_behaviour_enabled(fx,&value) || value) return 8;
    return 0;
}
""",compiler)
