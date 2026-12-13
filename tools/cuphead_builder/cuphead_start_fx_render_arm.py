"""Lower the original screen-effect render callback, not its GPU shader."""
from hashlib import sha256

from .cuphead_boot_settings_source import layout,raw_layout
from .cuphead_collision_layout import blob,table_name,type_name
from .cuphead_start_fx_initialize_arm import prove as prove_init,verify_archive as verify_init
from .cuphead_transform_list_proof import GAME,CilMethodBody,_DnfileMethodBodyReader,at,exact_body,exact_method

RENDER=0x06000d57
SITES=(9,15,39,114,126,132,138)
BODIES={
    RENDER:(0x3e2,"OnRenderImage","2002011280c11280c1","f2b4433f0604911f54ef14272fe15b60c904a693e8dd28404c9c69369ba99a60"),
    0x06000d56:(0x3e2,"CheckResources","200002","0148b4c74dc95f3157cc176d9c4e44b8bf0214aece0e3fe587ee8768ff66d477"),
    0x06000f26:(0x41d,"get_filter","2000118f80","2f50a5c7dbb2df55b30efe67c3d2c6ae7e57f1a1fed67974e34ee48dfc4d753e"),
}
MATH=(
    (0x237,"UnityEngine.Vector2","op_Multiply","0002112d112d0c",0x200,0x16ed,
     "00021188001188000c","78008ebbcf7ebce263d62bedfe8c43071ee12ff13bc9fea536b2bbf2d988fec0"),
    (0x484,"UnityEngine.Vector2","op_Addition","0002112d112d112d",0x200,0x16ea,
     "0002118800118800118800","a445960a904f80583cdf6d6a1cbbe58297b32e864dada472f9873568460b16bc"),
    (0x30f,"UnityEngine.Vector2",".ctor","2002010c0c",0x200,0x16ce,
     "2002010c0c","ffa0f3d7ae8ed08c33211cc80c553d72b3caa30aba063187dfa39b1033d5a3e7"),
    (0x641,"UnityEngine.Vector4","op_Implicit","00011180a1112d",0x203,0x176f,
     "000111880011880c","4a7800008c61ed2de25520a76b7af7400447bbda01288e70313d467b3c6bb349"),
)


def need(ok):
    if not ok:
        raise ValueError("start_fx_render_original_unverified")


def properties(game,lookup):
    verify_init(game)
    for token,(owner,name,sig,digest) in BODIES.items():
        r=game[token]
        need(tuple(r.get(k) for k in ("assembly","declaring_type_token","name","signature_hex",
                                     "is_static","exception_handlers"))==
             (GAME,f"0x{0x02000000|owner:08x}",name,sig,False,[]) and
             sha256(bytes.fromhex("".join(i["bytes"] for i in r["instructions"]))).hexdigest()==digest)
    keys=[]
    for i in SITES:
        row=game[RENDER]["instructions"][i]
        code=bytes.fromhex(row["bytes"])
        need(row["opcode"]=="ldstr" and len(code)==5 and code[0]==0x72 and code[4]==0x70)
        key=lookup(int.from_bytes(code[1:4],"little"))
        need(type(key) is str and key==row["operand"]["value"] and 0<len(key)<=64 and
             key.isascii() and key.isidentifier())
        keys.append(key)
    need(len(set(keys))==7)
    return tuple(keys)


def prove(md,game,digest,*,initializer_verified=False):
    if not initializer_verified:
        prove_init(md,game,digest)
    t=md.game.net.mdtables
    keys=properties(game,lambda rid:getattr(md.game.net.user_strings.get(rid),"value",None))
    for token,(owner,name,sig,_) in BODIES.items():
        exact_body(md.game,game,owner,token&0xffffff,name,sig)
    for rid,cls,name,sig,owner,native,nsig,raw_digest in MATH:
        member=at(t,"MemberRef",rid)
        need(table_name(member.Class)=="TypeRef" and type_name(member.Class.row)==cls and
             str(member.Name)==name and blob(member.Signature).hex()==sig)
        core,definition,module=md.resolve_ref(t,member.Class.row)
        need(module=="UnityEngine.CoreModule" and definition is at(core,"TypeDef",owner))
        pe=md.files[md.directory/(module+".dll")]
        method=exact_method(core,owner,native,name,nsig)
        body=CilMethodBody(_DnfileMethodBodyReader(pe,method))
        need(not body.exception_handlers and
             sha256(b"".join(i.get_bytes() for i in body.instructions)).hexdigest()==raw_digest)
    for rid,cls,name,sig in (
        (0x635,"UnityEngine.Graphics","Blit","00020112813d1280c1"),
        (0x63c,"UnityEngine.Graphics","Blit","00040112813d1280c1124d08"),
        (0x636,"UnityEngine.Texture","get_width","200008"),
        (0x637,"UnityEngine.Texture","get_height","200008"),
        (0x639,"UnityEngine.Material","SetVector","2002010e1180a1"),
        (0x644,"UnityEngine.Material","SetFloat","2002010e0c"),
        (0x645,"UnityEngine.Material","SetTexture","2002010e12813d"),
        (0x167,"UnityEngine.Object","op_Inequality","000202128205128205"),
    ):
        member=at(t,"MemberRef",rid)
        need(table_name(member.Class)=="TypeRef" and type_name(member.Class.row)==cls and
             str(member.Name)==name and blob(member.Signature).hex()==sig and
             md.resolve_ref(t,member.Class.row)[2]=="UnityEngine.CoreModule")
    slots=layout(raw_layout(md,game,digest))
    need(slots["overscan"][1]==4 and slots["chromaticAberration"][1]==4)
    return keys,slots["overscan"][0],slots["chromaticAberration"][0]


def emit(keys,overscan,chroma):
    need(len(keys)==7 and len(set(keys))==7 and all(isinstance(k,str) and k.isascii() and k.isidentifier()
                                                     and len(k)<=64 for k in keys))
    need(type(overscan) is int and type(chroma) is int and 0<=overscan<=52 and 0<=chroma<=52)
    defs="\n".join(f"static const uint16_t fx_render_key_{i}[]={{"+
                   ",".join(str(ord(c))+"u" for c in x)+"};" for i,x in enumerate(keys))
    return r"""
#include <float.h>
#include "cuphead_start_fx_render.h"
#include "cuphead_start_fx_cache.h"
#include "cuphead_boot_settings.h"
#include "cuphead_object_arena.h"
#include "cuphead_managed_string.h"

_Static_assert(FLT_RADIX==2 && FLT_MANT_DIG==24 && sizeof(float)==4,"exact Unity float storage required");
typedef union { float f; uint32_t u; } CupFxRenderFloat;
"""+defs+r"""

#define FX_PROP(i) cup_rt_intern_string(fx_render_key_##i, (uint32_t)(sizeof fx_render_key_##i/sizeof(uint16_t)))
static uint32_t fx_render_word(const unsigned char *p)
{
    return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}
static unsigned char *fx_render_ref(const unsigned char *p)
{
    return (unsigned char *)(uintptr_t)fx_render_word(p);
}
static uint32_t fx_render_bits(float f) { const CupFxRenderFloat v={.f=f}; return v.u; }
static float fx_render_float(const unsigned char *p) { const CupFxRenderFloat v={.u=fx_render_word(p)}; return v.f; }

int cup_start_fx_render_original(const CupStartFxRender *s,unsigned char *effect,
                                unsigned char *src,unsigned char *dst)
{
    const uint32_t g=cup_rt_generation();
    uint32_t ready=2u;
    if (!s || !s->check_resources || !cup_rt_matches_payload(effect,CUP_START_FX_COMPONENT,96u) ||
        !s->check_resources(s->context,effect,&ready) || g!=cup_rt_generation() || ready>1u) return 0;
    if (!ready) return s->blit_plain && s->blit_plain(s->context,src,dst)==1 && g==cup_rt_generation();
    if (!src || !s->texture_live || !s->texture_width || !s->texture_height || !s->material_vector ||
        !s->material_float || !s->material_texture || !s->settings ||
        !s->settings_filter || !s->blit_material) return 0;
#define FX_CALL(f,...) (s->f(s->context,__VA_ARGS__)==1 && g==cup_rt_generation())
    unsigned char *material=fx_render_ref(effect+8u),*key=FX_PROP(0);
    uint32_t words[4];
    for (unsigned i=0;i<4u;++i) words[i]=fx_render_word(effect+12u+4u*i);
    if (!material || !key || !FX_CALL(material_vector,material,key,words)) return 0;
    key=FX_PROP(1);
    if (!key || !FX_CALL(material_float,material,key,fx_render_word(effect+28u))) return 0;
    unsigned char *array=fx_render_ref(effect+68u);
    if (array) {
        uint32_t n=0,index=fx_render_word(effect+40u);
        if (!cup_rt_read_mapped_array_count(array,CUP_START_FX_TEXTURES,4u,0u,&n) ||
            n>0x7fffffffu || index>0x7fffffffu) return 0;
        if (index<n) {
            const unsigned char *slot=cup_rt_array_reference_slot(array,CUP_START_FX_TEXTURES,index);
            if (!slot) return 0;
            unsigned char *tex=fx_render_ref(slot);
            uint32_t is_live=0u;
            if (tex && (cup_rt_typeof(tex)!=CUP_START_FX_TEXTURE ||
                        !FX_CALL(texture_live,tex,&is_live) || is_live>1u)) return 0;
            if (is_live) {
                key=FX_PROP(2);
                if (!key || !FX_CALL(material_texture,material,key,tex)) return 0;
            }
        }
    }

    uint32_t width=0,height=0,filter=0;
    unsigned char *data=0;
    if (!FX_CALL(texture_width,src,&width) || !FX_CALL(texture_height,src,&height) ||
        !width || !height || width>0x7fffffffu || height>0x7fffffffu ||
        !FX_CALL(settings,&data) || !cup_rt_matches_payload(data,CUP_BOOT_SETTINGS_TYPE,56u)) return 0;
    const CupFxRenderFloat ratio={.u=0x3fe38e39u}, tenth={.u=0x3dcccccdu};
    float aspect=(float)width/(float)height;
    float zoom=aspect<ratio.f?aspect/ratio.f:1.0f;
    zoom=zoom*(1.0f-tenth.f*fx_render_float(data+@OVERSCAN@u));
    if (!FX_CALL(settings,&data) || !cup_rt_matches_payload(data,CUP_BOOT_SETTINGS_TYPE,56u)) return 0;
    float scale=fx_render_float(data+@CHROMA@u)*zoom;
    if (!FX_CALL(texture_height,src,&height) || !height || height>0x7fffffffu) return 0;
    scale=(scale*(float)height)/1080.0f;
    float rgb[6];
    for (unsigned i=0;i<6u;++i) rgb[i]=fx_render_float(effect+44u+4u*i)*scale;
    if (!FX_CALL(settings,&data) || !cup_rt_matches_payload(data,CUP_BOOT_SETTINGS_TYPE,56u) ||
        !FX_CALL(settings_filter,data,&filter)) return 0;
    if (filter==1u) {
        const CupFxRenderFloat blue={.u=0x3ecccccdu},green={.u=0x3f19999au};
        rgb[2]=rgb[4]*blue.f+rgb[2]*green.f;
        rgb[3]=rgb[5]*blue.f+rgb[3]*green.f;
    }
    key=FX_PROP(3);
    if (!key || !FX_CALL(texture_width,src,&width) || !FX_CALL(texture_height,src,&height) ||
        !width || !height || width>0x7fffffffu || height>0x7fffffffu) return 0;
    words[0]=fx_render_bits((float)width);
    words[1]=fx_render_bits((float)height);
    words[2]=words[3]=0u;
    if (!FX_CALL(material_vector,material,key,words)) return 0;
    const uint16_t *rgb_keys[]={fx_render_key_4,fx_render_key_5,fx_render_key_6};
    const uint32_t rgb_lengths[]={
        sizeof fx_render_key_4/sizeof(uint16_t),sizeof fx_render_key_5/sizeof(uint16_t),
        sizeof fx_render_key_6/sizeof(uint16_t)
    };
    for (unsigned i=0;i<3u;++i) {
        key=cup_rt_intern_string(rgb_keys[i],rgb_lengths[i]);
        words[0]=fx_render_bits(rgb[2u*i]);
        words[1]=fx_render_bits(rgb[2u*i+1u]);
        if (!key || !FX_CALL(material_vector,material,key,words)) return 0;
    }
    if (!FX_CALL(settings,&data) || !cup_rt_matches_payload(data,CUP_BOOT_SETTINGS_TYPE,56u) ||
        !FX_CALL(settings_filter,data,&filter)) return 0;
    return FX_CALL(blit_material,src,dst,material,(filter==1u || filter==2u)?filter:0u);
#undef FX_CALL
}
""".replace("@OVERSCAN@",str(overscan)).replace("@CHROMA@",str(chroma))


def verify_arm11(source,overscan,chroma,compiler):
    from .cuphead_player_template_native import run_private_arm11
    run_private_arm11(source+r"""
static _Alignas(8) unsigned char arena[20480];
static unsigned char *fx,*mat,*src,*dst,*grain,*cfg;
static uint32_t action,ready_mode,deny_texture;
static void check_put(unsigned char *p,uint32_t x)
{
    for (unsigned i=0;i<4u;++i) p[i]=(unsigned char)(x>>(8u*i));
}
static int prop(const unsigned char *value,const uint16_t *key,uint32_t k)
{
    uint32_t n=0;
    if (!cup_rt_string_length(value,&n) || n!=k) return 0;
    for (unsigned i=0;i<n;++i) {
        uint16_t c=0;
        if (!cup_rt_string_char_at(value,i,&c) || c!=key[i]) return 0;
    }
    return 1;
}
#define CHECK_PROP(i) prop(key,fx_render_key_##i,sizeof fx_render_key_##i/sizeof(uint16_t))
static int check(void *ctx,unsigned char *effect,uint32_t *ready)
{
    if (ctx!=&action || effect!=fx || action++!=0u) return 0;
    *ready=ready_mode;
    return 1;
}
static int plain(void *ctx,unsigned char *a,unsigned char *b)
{
    return ctx==&action && action++==1u && a==src && b==dst;
}
static int live_texture(void *ctx,const unsigned char *a,uint32_t *live)
{
    if (ctx!=&action || action++!=3u || a!=grain) return 0;
    *live=!deny_texture;
    return 1;
}
static int w(void *ctx,const unsigned char *a,uint32_t *value)
{
    uint32_t step=action++;
    if (ctx!=&action || a!=src || (step!=5u && step!=12u)) return 0;
    *value=1920u;
    return 1;
}
static int h(void *ctx,const unsigned char *a,uint32_t *value)
{
    uint32_t step=action++;
    if (ctx!=&action || a!=src || (step!=6u && step!=9u && step!=13u)) return 0;
    *value=1080u;
    return 1;
}
static int vec(void *ctx,unsigned char *material,const unsigned char *key,const uint32_t v[4])
{
    uint32_t step=action++;
    if (ctx!=&action || material!=mat) return 0;
    if (step==1u)
        return CHECK_PROP(0) && v[0]==0xbf800000u && !v[1] && !v[2] && v[3]==0x3f800000u;
    if (v[2] || v[3]) return 0;
    if (step==14u) return CHECK_PROP(3) && v[0]==0x44f00000u && v[1]==0x44870000u;
    if (step==15u) return CHECK_PROP(4) && v[0]==0x40000000u && v[1]==0xc0000000u;
    if (step==16u) return CHECK_PROP(5) && v[0]==0x40800000u && v[1]==0x40800000u;
    if (step==17u) return CHECK_PROP(6) && v[0]==0x40800000u && v[1]==0x40800000u;
    return 0;
}
static int scalar(void *ctx,unsigned char *material,const unsigned char *key,uint32_t word)
{
    return ctx==&action && action++==2u && material==mat && CHECK_PROP(1) && word==0x3f000000u;
}
static int tex(void *ctx,unsigned char *material,const unsigned char *key,unsigned char *texture)
{
    return ctx==&action && action++==4u && material==mat && CHECK_PROP(2) && texture==grain;
}
static int settings(void *ctx,unsigned char **out)
{
    const uint32_t step=action++;
    if (ctx!=&action || (step!=7u && step!=8u && step!=10u && step!=18u)) return 0;
    *out=cfg;
    return 1;
}
static int filter(void *ctx,const unsigned char *data,uint32_t *mode)
{
    const uint32_t step=action++;
    if (ctx!=&action || data!=cfg || (step!=11u && step!=19u)) return 0;
    *mode=step==11u?1u:2u;
    return 1;
}
static int blit(void *ctx,unsigned char *a,unsigned char *b,unsigned char *material,uint32_t pass)
{
    return ctx==&action && action++==20u && a==src && b==dst && material==mat && pass==2u;
}
int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    fx=cup_rt_new(CUP_START_FX_COMPONENT,96u);
    mat=cup_rt_new(0x02f00017u,4u);
    src=cup_rt_new(0x02f00031u,4u);
    dst=cup_rt_new(0x02f00031u,4u);
    grain=cup_rt_new(CUP_START_FX_TEXTURE,4u);
    cfg=cup_rt_new(CUP_BOOT_SETTINGS_TYPE,56u);
    unsigned char *arr=cup_rt_new_mapped_array(CUP_START_FX_TEXTURES,1u,4u,0u);
    unsigned char *slot=cup_rt_array_reference_slot(arr,CUP_START_FX_TEXTURES,0u);
    if (!fx || !mat || !src || !dst || !grain || !cfg || !arr || !slot ||
        !cup_rt_store_ref(slot,grain,CUP_START_FX_TEXTURE) ||
        !cup_rt_store_ref(fx+68u,arr,CUP_START_FX_TEXTURES)) return 2;
    check_put(fx+8u,(uint32_t)(uintptr_t)mat);
    check_put(fx+12u,0xbf800000u);
    check_put(fx+24u,0x3f800000u);
    check_put(fx+28u,0x3f000000u);
    check_put(fx+44u,0x3f800000u);
    check_put(fx+48u,0xbf800000u);
    for (unsigned i=0;i<4u;++i) check_put(fx+52u+i*4u,0x40000000u);
    check_put(cfg+@OVERSCAN@u,0u);
    check_put(cfg+@CHROMA@u,0x40000000u);
    const CupStartFxRender service={&action,check,plain,live_texture,w,h,vec,scalar,tex,settings,filter,blit};
    if (!cup_start_fx_render_original(&service,fx,src,dst) || action!=2u) return 3;
    ready_mode=1u;
    action=0;
    if (!cup_start_fx_render_original(&service,fx,src,dst) || action!=21u) return 4;
    action=0;
    check_put(fx+40u,UINT32_MAX);
    if (cup_start_fx_render_original(&service,fx,src,dst) || action!=3u) return 5;
    return 0;
}
""".replace("@OVERSCAN@",str(overscan)).replace("@CHROMA@",str(chroma)),compiler,
        extra_sources=("cuphead_managed_string.c",))
