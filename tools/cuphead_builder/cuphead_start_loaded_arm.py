"""Lower original startup readiness, the full-init call and frame waits."""
from hashlib import sha256

from .cuphead_collision_layout import blob,rows,table_name,type_name
from .cuphead_first_start_proof import MOVE,prove_iterator_storage,verify_archive as verify_entry
from .cuphead_stage_managed_storage import RawStorage
from .cuphead_transform_list_proof import (
    GAME,CilMethodBody,_DnfileMethodBodyReader,at,exact_body,exact_method,same_assembly,
)

BODIES={
    0x06000b6b:(0x3a1,"get_loadCounter","000008","15cd66ec9f32ff899f1e171c0d8e0dee0ad37728f874bef29dcf557075f38681"),
    0x06000b84:(0x3a4,"get_persistentAssetsLoaded","000002","56b3efaa8ad647402d9762bdf92a26397eea7284bb91ef40cb735f4da30c3e4c"),
    0x06000d92:(0x3ed,"Init","00010102","6cee413cd4047fd443967f23b436b8990638cd20fa63b4a370472b56bfbc38cb"),
    0x06003a4a:(0x9b6,"RefreshDLC","000001","1cfb960fd8b0ada0ba3d08bff8bfda0df221d5395aac28bda31c54f7bf47a2e7"),
}
TYPES=(0x3af,0x3b2,0x3b3)
EDGES={169:0x06000b6b,172:0x0a000661,174:0x0a000662,176:0x0a000663,
       189:0x06000d92,192:0x0a0001ed,201:0x06003a4a}
BRS={171:159,173:159,175:159,177:159,164:168,183:187,196:200,207:211,217:221}


def need(ok):
    if not ok:
        raise ValueError("start_loaded_original_unverified")


def verify_archive(game):
    verify_entry(game)
    for token,(owner,name,sig,digest) in BODIES.items():
        row=game[token]
        need(tuple(row.get(k) for k in ("assembly","declaring_type_token","name","signature_hex","is_static",
                                       "exception_handlers"))==
             (GAME,f"0x{0x02000000|owner:08x}",name,sig,True,[]) and
             sha256(bytes.fromhex("".join(i["bytes"] for i in row["instructions"]))).hexdigest()==digest)
    code=game[MOVE]["instructions"]
    need(code[188]["bytes"]=="16" and code[191]["bytes"]=="22cdcccc3d")
    for i,v in EDGES.items():
        need(code[i]["operand"]["rid"]==v&0xffffff and int.from_bytes(bytes.fromhex(code[i]["bytes"])[-4:],"little")==v)
    for i,j in BRS.items():
        need(code[i]["operand"]==code[j]["offset"])


def prove(md,game,digest):
    verify_archive(game)
    t=md.game.net.mdtables
    exact_body(md.game,game,0xe8e,MOVE&0xffffff,"MoveNext","200002",edges=EDGES,branches=BRS)
    for token,(owner,name,sig,_) in BODIES.items():
        exact_body(md.game,game,owner,token&0xffffff,name,sig)
    fields,sizes=prove_iterator_storage(md,digest,move_fields=True)
    for token,offset,sig in (("0x04006058",80,"061c"),("0x04006059",84,"0602"),("0x0400605a",88,"0608")):
        f=fields[token]
        need(f["offset"]==offset and f["signature_hex"]==sig and f["object_size"]==92)
    need(sizes["0x02000e8e"]==92)
    loader=RawStorage(md,digest)
    leaves={}
    for rid in TYPES:
        leaf=at(t,"TypeDef",rid)
        need(table_name(leaf.Extends)=="TypeSpec")
        loader.asset_loader_prefix(leaf)
        key=blob(leaf.Extends.row.Signature)
        need(key not in leaves)
        leaves[key]=rid
    scanned=[]
    for rid in (0x661,0x662,0x663):
        member=at(t,"MemberRef",rid)
        need(table_name(member.Class)=="TypeSpec" and str(member.Name)=="get_persistentAssetsLoaded" and
             blob(member.Signature).hex()=="000002")
        scanned.append(leaves[blob(member.Class.row.Signature)])
    need(tuple(sorted(scanned))==TYPES)

    member=at(t,"MemberRef",0x1ed)
    need(table_name(member.Class)=="TypeRef" and type_name(member.Class.row)=="UnityEngine.WaitForSeconds" and
         str(member.Name)==".ctor" and blob(member.Signature).hex()=="2001010c")
    core,target,module=md.resolve_ref(t,member.Class.row)
    base=at(core,"TypeDef",0xc8)
    need(module=="UnityEngine.CoreModule" and target is at(core,"TypeDef",0x15) and
         type_name(base)=="UnityEngine.YieldInstruction" and
         table_name(target.Extends)=="TypeDef" and target.Extends.row is base and not base.FieldList)
    f=at(core,"Field",41)
    need(len(target.FieldList)==1 and target.FieldList[0].row is f and
         str(f.Name)=="m_Seconds" and blob(f.Signature).hex()=="060c" and not f.Flags.fdStatic)
    pe=md.files[md.directory/(module+".dll")]
    for owner,m,sig,sha in (
        (0xc8,0xfc7,"200001","cc435e2f0d8c7be02e60d12f56641558614b96eeb93aa819cacedfdccaf09e8f"),
        (0x15,0x1fe,"2001010c","4704b1d8523d8e375be11135479042ee9720665c34f9b03e9cbd7a2d5169fa7c"),
    ):
        body=CilMethodBody(_DnfileMethodBodyReader(pe,exact_method(core,owner,m,".ctor",sig)))
        need(not body.exception_handlers and sha256(b"".join(i.get_bytes() for i in body.instructions)).hexdigest()==sha)
    clr=md.load(md.directory/"mscorlib.dll")
    clrt=clr.net.mdtables
    root_ctor=at(core,"MemberRef",5)
    need(table_name(root_ctor.Class)=="TypeRef" and type_name(root_ctor.Class.row)=="System.Object" and
         same_assembly(root_ctor.Class.row.ResolutionScope,at(clrt,"Assembly",1),"mscorlib") and
         str(root_ctor.Name)==".ctor" and blob(root_ctor.Signature).hex()=="200001")
    root,=(r for r in rows(clrt,"TypeDef") if type_name(r)=="System.Object")
    ctor,=(r.row for r in root.MethodList if str(r.row.Name)==".ctor" and blob(r.row.Signature).hex()=="200001")
    body=CilMethodBody(_DnfileMethodBodyReader(clr,ctor))
    need(not root.FieldList and not body.exception_handlers and b"".join(i.get_bytes() for i in body.instructions)==b"\x2a")
    return tuple(scanned)


def emit(game,closed_owners):
    verify_archive(game)
    need(tuple(sorted(closed_owners))==TYPES)
    return r"""
#include "cuphead_start_loaded.h"
#include "cuphead_object_arena.h"

static uint32_t loaded_word(const unsigned char *p)
{
    return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}
static void loaded_put(unsigned char *p,uint32_t w)
{
    for (unsigned i=0;i<4u;++i) p[i]=(unsigned char)(w>>(8u*i));
}

int cup_start_wait_for_seconds_bits(const unsigned char *wait,uint32_t *out)
{
    if (!out || !cup_rt_matches_payload(wait,CUP_START_WAIT_FOR_SECONDS,4u) ||
        loaded_word(wait)!=0x3dcccccdu) return 0;
    *out=loaded_word(wait);
    return 1;
}

int cup_start_loaded_move_parent(void *opaque,unsigned char *it,uint32_t *more,unsigned char **current)
{
    const CupStartLoaded *s=opaque;
    if (!s || !s->later.move || !more || !current ||
        !cup_rt_matches_payload(it,CUP_FIRST_START_ITERATOR,92u)) return 0;
    const uint32_t pc=loaded_word(it+88u);
    if (pc>=12u && pc<20u) return s->later.move(s->later.context,it,more,current);
    if (pc<8u || pc>11u) return 0;
    const uint32_t g=cup_rt_generation();
    unsigned char *value=0;
    uint32_t next=pc+1u;
    loaded_put(it+88u,UINT32_MAX);
    if (pc==8u) {
        uint32_t n=0;
        if (!s->load_counter || !s->load_counter(s->context,&n) || g!=cup_rt_generation()) return 0;
        if (n && !(n&0x80000000u)) next=8u; /* signed bgt */
        else {
            static const uint32_t loaders[]={@LOADERS@};
            if (!s->persistent_loaded) return 0;
            for (unsigned i=0;i<3u;++i) {
                uint32_t ready=2u;
                if (!s->persistent_loaded(s->context,loaders[i],&ready) ||
                    g!=cup_rt_generation() || ready>1u) return 0;
                if (!ready) { next=8u; break; }
            }
        }
    } else if (pc==9u) {
        if (!s->init_full || !s->init_full(s->context) || g!=cup_rt_generation()) return 0;
        value=cup_rt_new(CUP_START_WAIT_FOR_SECONDS,4u);
        if (!value) return 0;
        loaded_put(value,0x3dcccccdu);
    } else if (pc==10u) {
        if (!s->refresh_dlc || !s->refresh_dlc(s->context) || g!=cup_rt_generation()) return 0;
    }
    if (!cup_rt_store_ref(it+80u,value,CUP_START_WAIT_FOR_SECONDS)) return 0;
    if (!it[84u]) loaded_put(it+88u,next);
    *more=1u;
    *current=value;
    return 1;
}
""".replace("@LOADERS@",",".join(f"0x{0x02000000|n:08x}u" for n in closed_owners))


def verify_arm11(source,types,compiler):
    from .cuphead_player_template_native import run_private_arm11
    run_private_arm11(source+r"""
static _Alignas(8) unsigned char arena[16384];
static unsigned mode,flags,counts,inits,refreshes,bridge;
static const uint32_t types[]={@TYPES@};
static int load(void *ctx,uint32_t *value)
{
    if (ctx!=&mode) return 0;
    ++counts;
    *value=mode==0u?1u:(mode==2u?UINT32_MAX:0u);
    return 1;
}
static int persistent(void *ctx,uint32_t type,uint32_t *ready)
{
    if (ctx!=&mode || !mode || flags>=3u || type!=types[flags]) return 0;
    ++flags;
    *ready=(mode==1u && flags==2u)?0u:1u;
    return 1;
}
static int init(void *ctx)
{
    return ctx==&mode && mode==2u && flags==3u && ++inits==1u;
}
static int refresh(void *ctx)
{
    return ctx==&mode && inits==1u && ++refreshes==1u;
}
static int later(void *ctx,unsigned char *it,uint32_t *more,unsigned char **current)
{
    (void)current;
    if (ctx!=&mode || loaded_word(it+88u)!=12u || refreshes!=1u || ++bridge!=1u) return 0;
    *more=0;
    return 1;
}
int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *it=cup_rt_new(CUP_FIRST_START_ITERATOR,92u),*current=0;
    if (!it) return 2;
    const CupStartLoaded s={&mode,load,persistent,init,refresh,{later,&mode}};
    uint32_t more=2u,word=0;
    loaded_put(it+88u,8u);
    if (!cup_start_loaded_move_parent((void *)&s,it,&more,&current) ||
        more!=1u || current || counts!=1u || flags || loaded_word(it+88u)!=8u) return 3;
    mode=1u;
    if (!cup_start_loaded_move_parent((void *)&s,it,&more,&current) ||
        more!=1u || current || counts!=2u || flags!=2u || loaded_word(it+88u)!=8u) return 4;
    flags=0;mode=2u;
    if (!cup_start_loaded_move_parent((void *)&s,it,&more,&current) ||
        more!=1u || current || counts!=3u || flags!=3u || loaded_word(it+88u)!=9u || inits) return 5;
    if (!cup_start_loaded_move_parent((void *)&s,it,&more,&current) ||
        more!=1u || inits!=1u || loaded_word(it+88u)!=10u ||
        !cup_start_wait_for_seconds_bits(current,&word) || word!=0x3dcccccdu ||
        loaded_word(it+80u)!=(uint32_t)(uintptr_t)current || refreshes) return 6;
    if (!cup_start_loaded_move_parent((void *)&s,it,&more,&current) ||
        more!=1u || current || refreshes!=1u || loaded_word(it+88u)!=11u) return 7;
    if (!cup_start_loaded_move_parent((void *)&s,it,&more,&current) ||
        more!=1u || current || loaded_word(it+88u)!=12u || bridge) return 8;
    if (!cup_start_loaded_move_parent((void *)&s,it,&more,&current) || more || bridge!=1u) return 9;
    return 0;
}
""".replace("@TYPES@",",".join(f"0x{0x02000000|n:08x}u" for n in types)),compiler)
