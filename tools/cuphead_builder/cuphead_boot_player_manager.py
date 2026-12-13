"""Lower original PlayerManager.Awake, with real Rewired service callbacks."""
from hashlib import sha256

from .cuphead_boot_manager_instances import need
from .cuphead_collision_layout import blob, rows, table_name, type_name
from .cuphead_player_manager_store_proof import prove_player_manager_store
from .cuphead_stage_managed_storage import ASSET_LOADER_GAME_SHA, RawStorage
from .cuphead_transform_list_proof import GAME, at, exact_body

METHOD=0x06004255
DIGEST="7bbd10abe53cec77f8d882d293b77b9f8d8115b92284be0053970fbdf810a88c"
INPUT_TYPE="15122502081280e1"
EDGES={
    1:0x040048c2,2:0x0a000b18,3:0x040048cd,4:0x040048cd,7:0x0a000b19,
    8:0x040048cd,11:0x0a000b19,12:0x0a000b1a,13:0x040048cc,14:0x040048cc,
    16:0x0a000782,18:0x0a000783,19:0x0a000b1b,20:0x040048cc,22:0x0a000782,
    24:0x0a000783,25:0x0a000b1b,
}


def verify_archive(game):
    row=game[METHOD]
    need(tuple(row.get(k) for k in ("assembly","type","declaring_type_token","name","signature_hex","is_static",
                                   "exception_handlers"))==(GAME,"PlayerManager","0x02000acb","Awake","000001",True,[]))
    code=row["instructions"]
    need(sha256(bytes.fromhex("".join(x["bytes"] for x in code))).hexdigest()==DIGEST)
    for i,edge in EDGES.items():
        need(int.from_bytes(bytes.fromhex(code[i]["bytes"])[-4:],"little")==edge)


def prove(md,game,mono,digest):
    verify_archive(game)
    need(digest==ASSET_LOADER_GAME_SHA and sha256(bytes(md.game.__data__)).hexdigest()==digest)
    prove_player_manager_store(md,game,mono)
    exact_body(md.game,game,0xacb,METHOD&0xffffff,"Awake","000001",edges=EDGES)
    raw=RawStorage(md,digest)
    t=md.game.net.mdtables
    cls=at(t,"TypeDef",0xacb)
    for rid,name,sig in ((0x48c2,"Multiplayer","0602"),(0x48cc,"playerInputs","06"+INPUT_TYPE)):
        f=at(t,"Field",rid)
        need(any(it.row is f for it in cls.FieldList) and str(f.Name)==name and f.Flags.fdStatic and
             not f.Flags.fdInitOnly and not f.Flags.fdHasFieldRVA and blob(f.Signature).hex()==sig)
    for rid,name,sig in ((0xb1a,".ctor","200001"),(0xb1b,"Add","20020113001301")):
        m=at(t,"MemberRef",rid)
        need(str(m.Name)==name and blob(m.Signature).hex()==sig and table_name(m.Class)=="TypeSpec" and
             blob(m.Class.row.Signature).hex()==INPUT_TYPE)
    get_players,get_player=(at(t,"MemberRef",k) for k in (0x782,0x783))
    need(str(get_players.Name)=="get_players" and blob(get_players.Signature).hex()=="00001283fd" and
         str(get_player.Name)=="GetPlayer" and blob(get_player.Signature).hex()=="20011280e108" and
         table_name(get_players.Class)==table_name(get_player.Class)=="TypeRef")
    rewired,root=raw.scoped(get_players.Class.row,"Rewired_Core","Rewired.ReInput")
    helper_ref=get_player.Class.row
    need(str(helper_ref.TypeName)=="PlayerHelper" and not str(helper_ref.TypeNamespace or "") and
         table_name(helper_ref.ResolutionScope)=="TypeRef" and helper_ref.ResolutionScope.row is get_players.Class.row)
    helper,=tuple(n.NestedClass.row for n in rows(rewired,"NestedClass")
                  if n.EnclosingClass.row is root and str(n.NestedClass.row.TypeName)=="PlayerHelper")
    player_ref=at(t,"TypeRef",0x38)
    _,player=raw.scoped(player_ref,"Rewired_Core","Rewired.Player")
    # Resolve exact local TypeDef-coded CLR signatures in the linked assembly.
    from .cuphead_arm11_aot import compressed_uint
    local=list(rows(rewired,"TypeDef"))
    for owner,name,prefix,suffix,target,static in (
        (root,"get_players",b"\x00\x00\x12",b"",helper,True),
        (helper,"GetPlayer",b"\x20\x01\x12",b"\x08",player,False),
    ):
        matching=[]
        for item in owner.MethodList:
            m=item.row
            sig=blob(m.Signature)
            if str(m.Name)!=name or not sig.startswith(prefix) or bool(m.Flags.mdStatic)!=static:
                continue
            token,end=compressed_uint(sig,len(prefix))
            if token&3==0 and 0<token>>2<=len(local) and local[(token>>2)-1] is target and sig[end:]==suffix:
                matching.append(m)
        need(len(matching)==1)
    return True


def emit(game):
    verify_archive(game)
    return r"""
#include "cuphead_boot_player_manager.h"
#include "cuphead_object_arena.h"
#include "cuphead_player_manager_players.h"
#include "cuphead_rewired_buttons.h"

static uint32_t awake_generation, awake_active, awake_ready;
static unsigned char *input_map;
static uint32_t multiplayer;

static uint32_t input_word(const unsigned char *p)
{
    return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}

int cup_aot_player_manager_awake(void *opaque)
{
    const CupPlayerManagerAwake *services=opaque;
    uint32_t generation=cup_rt_generation();
    if (!services || !services->players || !services->get_player || !services->helper_tag || !generation ||
        (awake_active && awake_generation==generation)) return 0;
    const int fresh=awake_generation!=generation;
    awake_generation=generation;
    awake_active=1;
    awake_ready=0;
    if (fresh) input_map=0;
    /* This slice publishes the authentic Multiplayer=false write. Other
     * original writers are not wired into this startup-only provider. */
    multiplayer=0;
    unsigned char *actors=cup_u_new_player_manager_players();
    int ok=actors && cup_u_publish_player_manager_players(actors) &&
        cup_u_player_manager_players_add(actors,0,0) && cup_u_player_manager_players_add(actors,1,0);
    if (ok) {
        unsigned char *inputs=cup_rt_new(CUP_PLAYER_MANAGER_INPUT_MAP_TAG,12u);
        if (!inputs) ok=0;
        else {
            input_map=inputs; /* original stsfld before calling ReInput */
            for (uint32_t id=0; id<2u; ++id) {
                unsigned char *helper=0,*player=0;
                if (services->players(services->context,&helper)!=1 || cup_rt_generation()!=generation ||
                    cup_rt_typeof(helper)!=services->helper_tag ||
                    services->get_player(services->context,helper,id,&player)!=1 || cup_rt_generation()!=generation ||
                    !cup_rt_store_ref(inputs+4u+4u*id,player,CUP_REWIRED_PLAYER_TAG)) {
                    ok=0;
                    break;
                }
                inputs[0]|=(unsigned char)(1u<<id); /* distinguishes a present CLR null */
            }
        }
    }
    if (awake_generation==generation) {
        awake_active=0;
        awake_ready=ok && cup_rt_generation()==generation;
    }
    return ok && cup_rt_generation()==generation;
}

int cup_aot_player_manager_awake_input(uint32_t id,unsigned char **out)
{
    if (!out || id>1u || awake_generation!=cup_rt_generation() ||
        !cup_rt_matches_payload(input_map,CUP_PLAYER_MANAGER_INPUT_MAP_TAG,12u) ||
        !(input_word(input_map)&(1u<<id))) return 0;
    unsigned char *p=(unsigned char *)(uintptr_t)input_word(input_map+4u+4u*id);
    if (p && cup_rt_typeof(p)!=CUP_REWIRED_PLAYER_TAG) return 0;
    *out=p;
    return 1;
}

int cup_aot_player_manager_awake_multiplayer(uint32_t *value)
{
    if (!value || !awake_generation || awake_generation!=cup_rt_generation()) return 0;
    *value=multiplayer;
    return 1;
}

int cup_aot_player_manager_awake_committed(uint32_t generation)
{
    return generation && awake_ready && generation==awake_generation && generation==cup_rt_generation();
}
"""
