"""Lower original title preloads and the exact integer SceneManager handoff."""
from enum import Enum
from hashlib import sha256
from pathlib import PurePosixPath

from .cuphead_collision_layout import blob,rows,table_name,type_name
from .cuphead_first_start_proof import MOVE,prove_iterator_storage,verify_archive as verify_entry
from .cuphead_stage_index import create_index,select_scene
from .cuphead_stage_managed_storage import RawStorage
from .cuphead_transform_list_proof import GAME,CilMethodBody,_DnfileMethodBodyReader,at,exact_body,exact_method,same_assembly

BODIES={
    0x06003a53:(0x9b6,"LoadPersistentAssets","00001d1245","5c9eb148e71bd4fd126c85403c953a9641b45126b906a5ccd5b7f73d3b6027ba"),
    0x06000b73:(0x3a4,"GetPreloadAssetNames","00011d0e0e","c011cd0bf5b52d89fa981b4cb747fed458fb1941f5488f58c9ff55eded9c9180"),
    0x06000b74:(0x3a4,"LoadAsset","000212450e128e9c","9b9472f122bb93f47474c5efdcdee5c76d82ff5461456a5604aa1dcd1c9425da"),
    0x06000b8d:(0x3a7,"None","0000128e9c","4dbcfc4b76b892df39b4ab74b6c399fbd896f9989d15f49db3603f37925ec965"),
    0x06000b88:(0x3a7,".ctor","200201118ea01c","62f94f314400e7571eee4fc5708acad2d84d4fed1ecd0005ef16688e4d092369"),
    0x06000b8a:(0x3a7,"set_type","200101118ea0","e39a06263bf6d1de25165f5e795191b97d7a67ce189841fc7fa39f52cc23eda1"),
    0x06000b8c:(0x3a7,"set_context","2001011c","85ebba6fa48aa28013763995b949125ec35f43eb6825f2c396f9cb6f0e7c2fcd"),
}
EDGES={223:0x06003a53,293:0x0a000664,313:0x06000b8d,314:0x0a000665,
       339:0x0a000666,359:0x06000b8d,360:0x0a000667,403:0x0a000668}
BRANCHES={227:287,235:260,249:253,266:236,272:276,282:286,302:329,
          318:322,335:303,348:375,364:368,381:349,387:391,397:401}
SLOTS={
    0x604a:(24,"061d1245"),0x604b:(28,"061d1245"),0x604c:(32,"0608"),0x604d:(36,"061245"),
    0x604e:(40,"060e"),0x604f:(44,"061d0e"),0x6050:(48,"061d0e"),0x6051:(52,"0608"),0x6052:(56,"060e"),
    0x6053:(60,"061d0e"),0x6054:(64,"061d0e"),0x6055:(68,"0608"),0x6056:(72,"060e"),
    0x6058:(80,"061c"),0x6059:(84,"0602"),0x605a:(88,"0608"),
}


def need(ok):
    if not ok:
        raise ValueError("start_preload_original_unverified")


def verify_archive(game,string_at):
    verify_entry(game)
    for token,(owner,name,sig,digest) in BODIES.items():
        row=game[token]
        need(tuple(row.get(k) for k in ("assembly","declaring_type_token","name","signature_hex","is_static",
                                     "exception_handlers"))==
             (GAME,f"0x{0x02000000|owner:08x}",name,sig,token not in (0x06000b88,0x06000b8a,0x06000b8c),[]) and
             sha256(bytes.fromhex("".join(i["bytes"] for i in row["instructions"]))).hexdigest()==digest)
    code=game[MOVE]["instructions"]
    need(code[402]["bytes"]=="17" and code[404]["opcode"]=="pop")
    for site,tok in EDGES.items():
        need(int.from_bytes(bytes.fromhex(code[site]["bytes"])[-4:],"little")==tok and
             code[site]["operand"]["rid"]==tok&0xffffff)
    for i,j in BRANCHES.items():
        need(code[i]["operand"]==code[j]["offset"])
    s=code[288]
    raw=bytes.fromhex(s["bytes"])
    need(s["opcode"]=="ldstr" and len(raw)==5 and raw[4]==0x70)
    title=string_at(int.from_bytes(raw[1:4],"little"))
    need(type(title) is str and title.isascii() and title.isidentifier() and 0<len(title)<=80 and
         title==s["operand"]["value"])
    return title


class PreloadPhase(str,Enum):
    ARCHIVE="archive"
    CALLEE_BODIES="callee_bodies"
    ITERATOR_BODY="iterator_body"
    ITERATOR_STORAGE="iterator_storage"
    CLOSED_LOADERS="closed_loaders"
    LOADER_MEMBERS="loader_members"
    OPTIONS_LAYOUT="options_layout"
    OPTIONS_NONE="options_none"
    SCENE_MEMBER="scene_member"
    CORE_ASSEMBLY="core_assembly"
    UNITY_WRAPPERS="unity_wrappers"
    NATIVE_IMPORT="native_import"
    BUILD_SETTINGS="build_settings"


class PreloadProofError(ValueError):
    def __init__(self,phase: PreloadPhase):
        # This is the only proof state appropriate for a public CI log.
        self.phase=phase
        super().__init__("start_preload_original_unverified")


def prove(md,game,digest):
    phase=PreloadPhase.ARCHIVE
    def set_phase(value):
        nonlocal phase
        phase=value
    try:
        return _prove(md,game,digest,set_phase)
    except (ValueError,KeyError,IndexError,TypeError,AttributeError,OSError):
        raise PreloadProofError(phase) from None


def _prove(md,game,digest,set_phase):
    set_phase(PreloadPhase.ARCHIVE)
    title=verify_archive(game,lambda rid:getattr(md.game.net.user_strings.get(rid),"value",None))
    t=md.game.net.mdtables
    set_phase(PreloadPhase.CALLEE_BODIES)
    for token,(owner,name,sig,_) in BODIES.items():
        exact_body(md.game,game,owner,token&0xffffff,name,sig)
    set_phase(PreloadPhase.ITERATOR_BODY)
    exact_body(md.game,game,0xe8e,MOVE&0xffffff,"MoveNext","200002",edges=EDGES,branches=BRANCHES)
    set_phase(PreloadPhase.ITERATOR_STORAGE)
    layout,sizes=prove_iterator_storage(md,digest,move_fields=True,preload_fields=True)
    for field_rid,(off,sig) in SLOTS.items():
        slot=layout[f"0x{0x04000000|field_rid:08x}"]
        need((slot["offset"],slot["signature_hex"],slot["object_size"])==(off,sig,92))
    need(sizes["0x02000e8e"]==92)
    set_phase(PreloadPhase.CLOSED_LOADERS)
    raw=RawStorage(md,digest)
    for leaf,read,load in ((0x3b2,0x664,0x665),(0x3af,0x666,0x667)):
        set_phase(PreloadPhase.CLOSED_LOADERS)
        cls=at(t,"TypeDef",leaf)
        need(table_name(cls.Extends)=="TypeSpec")
        raw.asset_loader_prefix(cls)
        set_phase(PreloadPhase.LOADER_MEMBERS)
        for rid,name,sig in ((read,"GetPreloadAssetNames","00011d0e0e"),(load,"LoadAsset","000212450e128e9c")):
            m=at(t,"MemberRef",rid)
            need(str(m.Name)==name and blob(m.Signature).hex()==sig and table_name(m.Class)=="TypeSpec" and
                 blob(m.Class.row.Signature)==blob(cls.Extends.row.Signature))
    set_phase(PreloadPhase.OPTIONS_LAYOUT)
    cls,en=at(t,"TypeDef",0x3a7),at(t,"TypeDef",0x3a8)
    need(type_name(cls)=="AssetLoaderOption" and cls.Flags.tdAutoLayout and id(cls) not in raw.generic and
         id(cls) not in raw.explicit and tuple(raw.row_fields(cls))==(
             ("0x04001519","<type>k__BackingField",b"\x06\x11\x8e\xa0"),
             ("0x0400151a","<context>k__BackingField",b"\x06\x1c")))
    clr=md.load(md.directory/"mscorlib.dll").net.mdtables
    asm=at(clr,"Assembly",1)
    need(table_name(cls.Extends)=="TypeRef" and type_name(cls.Extends.row)=="System.Object" and
         same_assembly(cls.Extends.row.ResolutionScope,asm,"mscorlib") and
         table_name(en.Extends)=="TypeRef" and type_name(en.Extends.row)=="System.Enum" and
         same_assembly(en.Extends.row.ResolutionScope,asm,"mscorlib") and
         tuple(raw.row_fields(en))==(("0x0400151b","value__",b"\x06\x08"),))
    set_phase(PreloadPhase.OPTIONS_NONE)
    none=at(t,"Field",0x151c)
    const=[x for x in rows(t,"Constant") if table_name(x.Parent)=="Field" and x.Parent.row is none]
    need(str(none.Name)=="None" and any(r.row is none for r in en.FieldList) and
         len(const)==1 and const[0].Type==8 and blob(const[0].Value)==b"\x00"*4)

    set_phase(PreloadPhase.SCENE_MEMBER)
    call=at(t,"MemberRef",0x668)
    need(table_name(call.Class)=="TypeRef" and type_name(call.Class.row)=="UnityEngine.SceneManagement.SceneManager" and
         str(call.Name)=="LoadSceneAsync" and blob(call.Signature).hex()=="00011283c508")
    set_phase(PreloadPhase.CORE_ASSEMBLY)
    core,manager,module=md.resolve_ref(t,call.Class.row)
    need(module=="UnityEngine.CoreModule" and manager is at(core,"TypeDef",0xd0))
    pe=md.files[md.directory/(module+".dll")]
    set_phase(PreloadPhase.UNITY_WRAPPERS)
    for rid,sig,fingerprint in (
        (0x1035,"0001124c08","3fdafd9f10999e50704e1fcbae472b3ebe212ab9f9785dabc9788586b3027583"),
        (0x1036,"0002124c0811833c","beb9c37b56f5982d6ad337d2253d2c99bd7343e2b46b39acc0b3906c4e072410"),
    ):
        raw_method=exact_method(core,0xd0,rid,"LoadSceneAsync",sig)
        body=CilMethodBody(_DnfileMethodBodyReader(pe,raw_method))
        need(raw_method.Flags.mdStatic and not body.exception_handlers and
             sha256(b"".join(i.get_bytes() for i in body.instructions)).hexdigest()==fingerprint)
    set_phase(PreloadPhase.NATIVE_IMPORT)
    native=exact_method(core,0xd0,0x1037,"LoadSceneAsyncNameIndexInternal","0004124c0e080202")
    need(native.Flags.mdStatic and native.ImplFlags.miInternalCall and not native.Rva and
         type_name(at(core,"TypeDef",0x13))=="UnityEngine.AsyncOperation")
    set_phase(PreloadPhase.BUILD_SETTINGS)
    scene=select_scene(create_index(md.directory.parent),"1",require_level=True)
    need(scene["build_index"]==1 and PurePosixPath(scene["scene_path"]).stem==title)
    return title


def emit(title):
    need(type(title) is str and title.isascii() and title.isidentifier() and 0<len(title)<=80)
    title_units=",".join(f"{ord(c)}u" for c in title)
    return r"""
#include "cuphead_start_preload.h"
#include "cuphead_object_arena.h"
#include "cuphead_managed_string.h"

static uint32_t preload_word(const unsigned char *p)
{
    return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}
static void preload_put(unsigned char *p,uint32_t value)
{
    for (unsigned i=0;i<4u;++i) p[i]=(unsigned char)(value>>(8u*i));
}
static unsigned char *preload_ref(const unsigned char *p)
{
    return p?(unsigned char *)(uintptr_t)preload_word(p):0;
}
static int preload_yield(unsigned char *it,unsigned char *v,uint32_t n,uint32_t *more,unsigned char **current)
{
    if (!cup_rt_store_ref(it+80u,v,CUP_START_TITLE_HANDLE)) return 0;
    if (!it[84u]) preload_put(it+88u,n);
    *current=v;
    *more=1u;
    return 1;
}
static int preload_list(const CupStartPreload *s,unsigned char *it,unsigned music)
{
    const uint32_t g=cup_rt_generation();
    unsigned char *name=preload_ref(it+40u),*array=0;
    const uint32_t type=music?0x020003afu:0x020003b2u;
    const unsigned at=music?60u:44u;
    uint32_t n=0;
    if (!name || !s->preload_names || !s->preload_names(s->context,type,name,&array) ||
        g!=cup_rt_generation() ||
        !cup_rt_read_mapped_array_count(array,CUP_START_PRELOAD_NAMES,4u,0u,&n) || n>0x7fffffffu ||
        !cup_rt_store_ref(it+at,array,CUP_START_PRELOAD_NAMES) ||
        !cup_rt_store_ref(it+at+4u,array,CUP_START_PRELOAD_NAMES)) return 0;
    preload_put(it+at+8u,0u);
    return 1;
}
static int preload_next(const CupStartPreload *s,unsigned char *it,unsigned music,
                        uint32_t *more,unsigned char **current)
{
    const unsigned at=music?60u:44u;
    unsigned char *array=preload_ref(it+at+4u);
    uint32_t index=preload_word(it+at+8u),n=0;
    if (preload_ref(it+at)!=array || !cup_rt_read_mapped_array_count(array,CUP_START_PRELOAD_NAMES,4u,0u,&n) ||
        n>0x7fffffffu || index>n) return -1;
    if (index==n) return 0;
    const unsigned char *slot=cup_rt_array_reference_slot(array,CUP_START_PRELOAD_NAMES,index);
    unsigned char *key=preload_ref(slot),*out=0;
    const uint32_t g=cup_rt_generation();
    if (!slot || !cup_rt_store_ref(it+at+12u,key,CUP_MANAGED_STRING_TAG) || !s->load_asset) return -1;
    /* Original None() returns a fresh original option with enum 0 / null context. */
    unsigned char *option=cup_rt_new(CUP_START_ASSET_OPTION,8u);
    const uint32_t type=music?0x020003afu:0x020003b2u;
    if (!option || !s->load_asset(s->context,type,key,option,&out) || g!=cup_rt_generation() ||
        !preload_yield(it,out,music?17u:16u,more,current)) return -1;
    return 1;
}
int cup_start_preload_move_parent(void *opaque,unsigned char *it,uint32_t *more,unsigned char **current)
{
    const CupStartPreload *s=opaque;
    if (!s || !more || !current || !cup_rt_matches_payload(it,CUP_FIRST_START_ITERATOR,92u)) return 0;
    const uint32_t pc=preload_word(it+88u),g=cup_rt_generation();
    if (pc<12u || pc>19u) return 0;
    preload_put(it+88u,UINT32_MAX);
    if (pc==19u) {
        unsigned char *op=0;
        if (!s->load_scene_async || !s->load_scene_async(s->context,1u,0u,&op) || g!=cup_rt_generation() ||
            cup_rt_typeof(op)!=CUP_START_ASYNC_OPERATION) return 0;
        *more=0u; /* Original pop with no extra frame after scene request. */
        return 1;
    }
    if (pc==18u || pc==14u)
        return preload_yield(it,0,pc+1u,more,current);
    if (pc==12u || pc==13u) {
        unsigned char *array=0;
        uint32_t idx=0,n=0;
        if (pc==12u) {
            if (!s->dlc_load || !s->dlc_load(s->context,&array) || g!=cup_rt_generation() ||
                !cup_rt_store_ref(it+24u,array,CUP_START_FONT_HANDLES)) return 0;
            if (array && !cup_rt_store_ref(it+28u,array,CUP_START_FONT_HANDLES)) return 0;
            if (array) preload_put(it+32u,0u);
        } else {
            array=preload_ref(it+28u);
            idx=preload_word(it+32u);
            if (!array || array!=preload_ref(it+24u) || idx>=0x7fffffffu) return 0;
            preload_put(it+32u,++idx);
        }
        if (array) {
            if (!cup_rt_read_mapped_array_count(array,CUP_START_FONT_HANDLES,4u,0u,&n) ||
                n>0x7fffffffu || idx>n) return 0;
            if (idx==n) return preload_yield(it,0,14u,more,current);
            const unsigned char *slot=cup_rt_array_reference_slot(array,CUP_START_FONT_HANDLES,idx);
            unsigned char *handle=preload_ref(slot);
            return slot && cup_rt_store_ref(it+36u,handle,CUP_START_TITLE_HANDLE) &&
                preload_yield(it,handle,13u,more,current);
        }
    }
    if (pc==12u || pc==15u) {
        static const uint16_t title[]={@TITLE@};
        unsigned char *name=cup_rt_intern_string(title,(uint32_t)(sizeof title/sizeof *title));
        if (!name || !cup_rt_store_ref(it+40u,name,CUP_MANAGED_STRING_TAG) || !preload_list(s,it,0u))
            return 0;
    }
    if (pc==16u || pc==17u) {
        unsigned at=pc==16u?52u:68u;
        uint32_t prev=preload_word(it+at);
        if (prev>=0x7fffffffu) return 0;
        preload_put(it+at,prev+1u);
    }
    if (pc!=17u) {
        int step=preload_next(s,it,0u,more,current);
        if (step) return step==1;
        if (!preload_list(s,it,1u)) return 0;
    }
    int step=preload_next(s,it,1u,more,current);
    return step?step==1:preload_yield(it,0,18u,more,current);
}
""".replace("@TITLE@",title_units)


def verify_arm11(source,compiler):
    from .cuphead_player_template_native import run_private_arm11
    run_private_arm11(source+r"""
static _Alignas(8) unsigned char arena[16384];
static unsigned char *dlc,*atlas,*music,*names_a[2],*name_m,*handles[4],*options[3];
static uint32_t loads,names,starts,scenes,no_dlc;

static int dlc_assets(void *ctx,unsigned char **out)
{
    if (ctx!=&loads || ++loads>2u) return 0;
    *out=no_dlc?0:dlc;
    return 1;
}
static int list(void *ctx,uint32_t kind,const unsigned char *title,unsigned char **out)
{
    uint32_t n=0;
    if (ctx!=&loads || !cup_rt_string_length(title,&n) || !n || names>1u ||
        kind!=(names?0x020003afu:0x020003b2u)) return 0;
    *out=names++?music:atlas;
    return 1;
}
static int start(void *ctx,uint32_t kind,const unsigned char *key,unsigned char *option,unsigned char **out)
{
    if (ctx!=&loads || starts>=3u || !cup_rt_matches_payload(option,CUP_START_ASSET_OPTION,8u) ||
        preload_word(option) || preload_word(option+4u) ||
        kind!=(starts<2u?0x020003b2u:0x020003afu) ||
        key!=(starts<2u?names_a[starts]:name_m) || option==options[0] || option==options[1]) return 0;
    options[starts]=option;
    *out=handles[1u+starts++];
    return 1;
}
static int scene(void *ctx,uint32_t index,uint32_t mode,unsigned char **out)
{
    if (ctx!=&loads || index!=1u || mode || starts!=3u || ++scenes!=1u) return 0;
    *out=cup_rt_new(CUP_START_ASYNC_OPERATION,4u);
    return !!*out;
}
static int ref_slot(unsigned char *a,uint32_t tag,uint32_t i,unsigned char *value,uint32_t type)
{
    unsigned char *slot=cup_rt_array_reference_slot(a,tag,i);
    return slot && cup_rt_store_ref(slot,value,type);
}

int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    static const uint16_t a[]={'a'}, b[]={'b'}, m[]={'m'};
    names_a[0]=cup_rt_intern_string(a,1u);
    names_a[1]=cup_rt_intern_string(b,1u);
    name_m=cup_rt_intern_string(m,1u);
    dlc=cup_rt_new_mapped_array(CUP_START_FONT_HANDLES,2u,4u,0u);
    atlas=cup_rt_new_mapped_array(CUP_START_PRELOAD_NAMES,2u,4u,0u);
    music=cup_rt_new_mapped_array(CUP_START_PRELOAD_NAMES,1u,4u,0u);
    handles[0]=cup_rt_new(CUP_START_TITLE_HANDLE,4u);
    handles[1]=cup_rt_new(CUP_START_TITLE_HANDLE,4u);
    handles[3]=cup_rt_new(CUP_START_TITLE_HANDLE,4u);
    unsigned char *it=cup_rt_new(CUP_FIRST_START_ITERATOR,92u);
    if (!it || !dlc || !atlas || !music || !name_m || !names_a[0] || !names_a[1] ||
        !handles[0] || !handles[1] || !handles[3] ||
        !ref_slot(dlc,CUP_START_FONT_HANDLES,0u,handles[0],CUP_START_TITLE_HANDLE) ||
        !ref_slot(atlas,CUP_START_PRELOAD_NAMES,0u,names_a[0],CUP_MANAGED_STRING_TAG) ||
        !ref_slot(atlas,CUP_START_PRELOAD_NAMES,1u,names_a[1],CUP_MANAGED_STRING_TAG) ||
        !ref_slot(music,CUP_START_PRELOAD_NAMES,0u,name_m,CUP_MANAGED_STRING_TAG)) return 2;

    CupStartPreload service={&loads,dlc_assets,list,start,scene};
    uint32_t more=2u;
    unsigned char *current=0;
    const uint32_t pc[]={13u,13u,14u,15u,16u,16u,17u,18u,19u};
    preload_put(it+88u,12u);
    for (unsigned step=0;step<9u;++step) {
        const unsigned char *want=step==0u?handles[0]:step==4u?handles[1]:step==6u?handles[3]:0;
        if (!cup_start_preload_move_parent(&service,it,&more,&current) ||
            more!=1u || current!=want || preload_word(it+88u)!=pc[step] || scenes) return 3;
    }
    if (!cup_start_preload_move_parent(&service,it,&more,&current) ||
        more || scenes!=1u || preload_word(it+88u)!=UINT32_MAX) return 4;

    starts=names=0;
    options[0]=options[1]=options[2]=0;
    no_dlc=1u;
    it=cup_rt_new(CUP_FIRST_START_ITERATOR,92u);
    if (!it) return 5;
    preload_put(it+88u,12u);
    if (!cup_start_preload_move_parent(&service,it,&more,&current) || more!=1u ||
        current!=handles[1] || preload_word(it+88u)!=16u || loads!=2u || names!=1u || starts!=1u)
        return 6;
    return 0;
}
""",compiler,extra_sources=("cuphead_managed_string.c",))


def main(argv=None):
    """CI entry: report only phase and outcome, never source or game metadata."""
    import argparse
    from pathlib import Path

    from .cuphead_arm11_aot import read_methods
    from .cuphead_collision_layout import Metadata
    from .cuphead_original_boot_scene import file_sha

    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("assembly",type=Path)
    parser.add_argument("methods",type=Path)
    parser.add_argument("--arm11-cc",required=True)
    args=parser.parse_args(argv)
    md=None
    try:
        game=read_methods(args.methods,GAME)
        md=Metadata(args.assembly)
        source=emit(prove(md,game,file_sha(args.assembly)))
    except PreloadProofError as exc:
        print(f"Original title preload proof: phase={exc.phase.value} scene=false")
        return 1
    except (ValueError,KeyError,IndexError,TypeError,AttributeError,ImportError,OSError):
        print("Original title preload proof: phase=input_or_emission scene=false")
        return 1
    finally:
        if md is not None:
            md.close()
    try:
        verify_arm11(source,args.arm11_cc)
    except (ValueError,KeyError,IndexError,TypeError,AttributeError,ImportError,OSError):
        print("Original title preload proof: arm11=false scene=false")
        return 1
    print("Original title preload proof: arm11=true build_index=1 services=fixture scene=false")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
