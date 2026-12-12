"""Lower the original AudioManager's closed GCFreePredicateList<string>."""
from hashlib import sha256
from .cuphead_collision_layout import blob,table_name,type_name
from .cuphead_startup_prefab_source import need
from .cuphead_transform_list_proof import at,exact_body
from .cuphead_playerdata_list_proof import check_member

CLOSED="1512ac9c010e"
METHODS=(
    (0x3b7,0xc18,".cctor","000001","6214f0cfbcd915c80921924d02e34a9b59d57606c8363fc237866e7411e1bac0"),
    (0xb27,0x4530,".ctor","2002010802","9ecf725a99bc491b740fde81a4b96a2ca500aa2da347695e431686cfe00b0332"),
    (0xb27,0x4533,"Add","20010115128131011300","28bc297085fbd80d3fe884f6af19ea46c8de552000259578e0f263c56663d18b"),
)


def verify_archive(game):
    for owner,rid,name,sig,digest in METHODS:
        d=game[0x06000000|rid]
        need(d["name"]==name and d["signature_hex"]==sig and
             d["declaring_type_token"]==f"0x{0x02000000|owner:08x}" and not d["exception_handlers"] and
             sha256(bytes.fromhex("".join(i["bytes"] for i in d["instructions"]))).hexdigest()==digest,
             "boot_audio_predicate_list_archive_unverified")


def prove(md,game):
    verify_archive(game)
    tables=md.game.net.mdtables
    label="boot_audio_predicate_list_metadata_unverified"
    owner=at(tables,"TypeDef",0x3b7)
    storage=at(tables,"TypeDef",0xb27)
    field=at(tables,"Field",0x1574)
    need(type_name(owner)=="AudioManager" and type_name(storage)=="GCFreeUtils.GCFreePredicateList`1" and
         str(field.Name)=="OnCheckEvent" and field.Flags.fdStatic and
         any(r.row is field for r in owner.FieldList) and blob(field.Signature).hex()=="06"+CLOSED,label)
    actual=tuple((str(x.row.Name),blob(x.row.Signature).hex()) for x in storage.FieldList if not x.row.Flags.fdStatic)
    need(actual==(("<Count>k__BackingField","0608"),("actionList","061d15128131011300"),
                  ("autoResizeable","0602")),label)
    for owner,rid,name,sig,digest in METHODS:
        raw,_=exact_body(md.game,game,owner,rid,name,sig)
        if rid==0xc18:
            need(raw[0].operand==10 and raw[1].opcode.name=="ldc.i4.1" and
                 getattr(raw[2].operand,"value",None)==0x0a0005e2 and
                 getattr(raw[3].operand,"value",None)==0x04001574,label)
    check_member(tables,0x5e2,".ctor","2002010802",CLOSED)
    check_member(tables,0x5ec,"Add","20010115128131011300",CLOSED)
    check_member(tables,0x5eb,".ctor","2002011c18","15128131010e")
    target=at(tables,"TypeRef",0x4c)
    need(type_name(target)=="System.Predicate`1" and table_name(target.ResolutionScope)=="AssemblyRef",label)


TEST=r"""
#include "cuphead_boot_audio_predicate_list.h"
#include "cuphead_object_arena.h"
static _Alignas(8) unsigned char arena[65536];
int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    uint32_t g=cup_rt_generation(),count=99,capacity=99;
    unsigned char *list=cup_boot_audio_predicate_new(g),*p[11],*item=0;
    if (!list || !cup_boot_audio_predicate_state(g,list,&count,&capacity) || count || capacity!=10) return 2;
    for (unsigned i=0;i<11;++i) {
        p[i]=cup_rt_new(CUP_BOOT_AUDIO_PREDICATE_TAG,8);
        if (!p[i] || !cup_boot_audio_predicate_add(g,list,p[i])) return 3;
    }
    if (!cup_boot_audio_predicate_state(g,list,&count,&capacity) || count!=11 || capacity!=20) return 4;
    for (unsigned i=0;i<11;++i)
        if (!cup_boot_audio_predicate_get(g,list,i,&item) || item!=p[i]) return 5;
    unsigned char *bad=cup_rt_new(0x02000001u,8);
    if (!bad || cup_boot_audio_predicate_add(g,list,bad) ||
        cup_boot_audio_predicate_get(g,list,11,&item) || item!=p[10]) return 6;
    if (!cup_boot_audio_predicate_add(g,list,0) || !cup_boot_audio_predicate_get(g,list,11,&item) || item) return 7;
    if (!cup_rt_bind_arena(arena,sizeof arena) || cup_boot_audio_predicate_state(g,list,&count,&capacity))
        return 8;
    return 0;
}
"""


def verify_native(compiler=None):
    import sys
    from .cuphead_player_template_native import run_private_arm11
    run_private_arm11(TEST,compiler or (sys.executable,"-m","ziglang","cc","-target","arm-freestanding-eabihf"),
                      architecture="-march=armv6k" if compiler else "-mcpu=mpcore",
                      extra_sources=("cuphead_boot_audio_predicate_list.c",))
