"""Lower startup's original title-data handoff and ordered font waits."""
from hashlib import sha256

from .cuphead_collision_layout import blob,rows,table_name,type_name
from .cuphead_first_start_proof import MOVE,prove_iterator_storage,verify_archive as verify_start
from .cuphead_transform_list_proof import GAME,at,exact_body,same_assembly

FONT=0x06000b96
TITLE_DATA=0x0400426c
FONT_BODY="b615c312b0143ee30829eb3072bb9e725cdf135538ce8e51cc68147e1e2e3d48"
FIELDS={
    "0x04006044":(0,"0612a6cc"),"0x04006045":(4,"0612a738"),
    "0x04006046":(8,"061d1245"),"0x04006047":(12,"061d1245"),
    "0x04006048":(16,"0608"),"0x04006049":(20,"061245"),
    "0x04006058":(80,"061c"),"0x04006059":(84,"0602"),"0x0400605a":(88,"0608"),
}
EDGES={111:0x04006044,112:TITLE_DATA,115:0x04006045,117:FONT,
       118:0x04006046,121:0x04006046,122:0x04006047,125:0x04006048,
       129:0x04006047,131:0x04006048,133:0x04006049,136:0x04006049,
       137:0x04006058,139:0x04006059,143:0x0400605a,147:0x04006048,
       150:0x04006048,152:0x04006048,154:0x04006047}
BRANCHES={126:151,140:144,144:410,157:127,158:169}


def need(ok,label="start_fonts_original_unverified"):
    if not ok:
        raise ValueError(label)


def verify_archive(game):
    verify_start(game)
    row=game[FONT]
    need(tuple(row.get(k) for k in ("assembly","declaring_type_token","name","signature_hex",
                                   "is_static","exception_handlers"))==
         (GAME,"0x020003ac","Initialize","00001d1245",True,[]) and
         sha256(bytes.fromhex("".join(i["bytes"] for i in row["instructions"]))).hexdigest()==FONT_BODY)
    code=game[MOVE]["instructions"]
    need(all(code[i]["operand"]==code[j]["offset"] for i,j in BRANCHES.items()))
    for i,value in EDGES.items():
        need(int.from_bytes(bytes.fromhex(code[i]["bytes"])[-4:],"little")==value and
             code[i]["operand"]["rid"]==value&0xffffff)


def enum_values(t,clr_asm,rid,name,sig):
    enum=at(t,"TypeDef",rid)
    need(type_name(enum)==name and table_name(enum.Extends)=="TypeRef" and
         type_name(enum.Extends.row)=="System.Enum" and
         same_assembly(enum.Extends.row.ResolutionScope,clr_asm,"mscorlib"))
    instance=[m.row for m in enum.FieldList if not m.row.Flags.fdStatic]
    need(len(instance)==1 and str(instance[0].Name)=="value__" and blob(instance[0].Signature).hex()=="0608")
    values={}
    for m in enum.FieldList:
        field=m.row
        if not field.Flags.fdStatic:
            continue
        constants=[c for c in rows(t,"Constant") if table_name(c.Parent)=="Field" and c.Parent.row is field]
        need(field.Flags.fdLiteral and field.Flags.fdHasDefault and blob(field.Signature).hex()==sig and
             len(constants)==1 and constants[0].Type==8 and len(blob(constants[0].Value))==4)
        v=int.from_bytes(blob(constants[0].Value),"little")
        need(v not in values)
        values[v]=str(field.Name)
    need(values.get(0)=="None" and set(values)==set(range(len(values))))
    return tuple(values[i] for i in range(len(values)))


def prove(md,game,digest):
    verify_archive(game)
    t=md.game.net.mdtables
    exact_body(md.game,game,0xe8e,MOVE&0xffffff,"MoveNext","200002",edges=EDGES,branches=BRANCHES)
    exact_body(md.game,game,0x3ac,FONT&0xffffff,"Initialize","00001d1245")
    parent,sizes=prove_iterator_storage(md,digest,move_fields=True)
    for tok,(off,sig) in FIELDS.items():
        f=parent[tok]
        need((f["offset"],f["signature_hex"],f["object_size"])==(off,sig,92))
    need(sizes["0x02000e8e"]==92)
    screen,field=at(t,"TypeDef",0x9b2),at(t,"Field",TITLE_DATA&0xffffff)
    need(type_name(screen)=="StartScreen" and field.Flags.fdStatic and not field.Flags.fdLiteral and
         not field.Flags.fdHasFieldRVA and not field.Flags.fdHasDefault and
         str(field.Name)=="initialLoadData" and blob(field.Signature).hex()=="0612a6cc" and
         any(row.row is field for row in screen.FieldList) and
         not any(str(row.row.Name)==".cctor" for row in screen.MethodList))
    reference=at(t,"TypeRef",0x11)
    core,handle,module=md.resolve_ref(t,reference)
    need(module=="UnityEngine.CoreModule" and handle is at(core,"TypeDef",0x1b) and
         type_name(handle)=="UnityEngine.Coroutine")
    clr=md.load(md.directory/"mscorlib.dll").net.mdtables
    asm=at(clr,"Assembly",1)
    count=(len(enum_values(t,asm,0x3ad,"FontType","06118eb4"))+
           len(enum_values(t,asm,0x3ae,"TMPFontType","06118eb8"))-2)
    need(count==50)
    return count


def emit(game,count):
    verify_archive(game)
    need(count==50)
    return r"""
#include "cuphead_start_fonts.h"
#include "cuphead_object_arena.h"

static uint32_t font_data_generation;
static unsigned char *font_title_data;

int cup_start_title_initial_data(unsigned char **out)
{
    if (!out || !cup_rt_generation()) return 0;
    if (cup_rt_generation()!=font_data_generation) {
        *out=0;
        return 1;
    }
    if (!cup_rt_matches_payload(font_title_data,CUP_START_TITLE_DATA,1u)) return 0;
    *out=font_title_data;
    return 1;
}

static uint32_t font_word(const unsigned char *p)
{
    return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}
static void font_put(unsigned char *p,uint32_t w)
{
    for (unsigned i=0;i<4;++i) p[i]=(unsigned char)(w>>(8u*i));
}

int cup_start_fonts_move_parent(void *opaque,unsigned char *it,uint32_t *more,unsigned char **current)
{
    const CupStartFonts *s=opaque;
    if (!s || !s->later.move || !more || !current ||
        !cup_rt_matches_payload(it,CUP_FIRST_START_ITERATOR,92u)) return 0;
    const uint32_t pc=font_word(it+88u);
    if (pc>=8u && pc<20u) return s->later.move(s->later.context,it,more,current);
    if (pc!=6u && pc!=7u) return 0;
    const uint32_t g=cup_rt_generation();
    unsigned char *array=0;
    uint32_t index=0,length=0;
    font_put(it+88u,UINT32_MAX);
    if (pc==6u) {
        unsigned char *load=(unsigned char *)(uintptr_t)font_word(it);
        if (!s->initialize || !cup_rt_matches_payload(load,CUP_START_TITLE_DATA,1u))
            return 0;
        font_title_data=load; /* genuine StartScreen.initialLoadData write before FontLoader */
        font_data_generation=g;
        font_put(it+4u,0u);
        if (!s->initialize(s->context,&array) || g!=cup_rt_generation() ||
            !cup_rt_read_mapped_array_count(array,CUP_START_FONT_HANDLES,4u,0u,&length) ||
            length!=@COUNT@u ||
            !cup_rt_store_ref(it+8u,array,CUP_START_FONT_HANDLES) ||
            !cup_rt_store_ref(it+12u,array,CUP_START_FONT_HANDLES)) return 0;
        font_put(it+16u,0u);
    } else {
        array=(unsigned char *)(uintptr_t)font_word(it+12u);
        if (!cup_rt_read_mapped_array_count(array,CUP_START_FONT_HANDLES,4u,0u,&length) ||
            length!=@COUNT@u || font_word(it+8u)!=font_word(it+12u) ||
            font_word(it+16u)>=length) return 0;
        index=font_word(it+16u)+1u;
        font_put(it+16u,index);
    }

    if (index==length) {
        /* Original branch reaches the load/readiness loop in this same tick. */
        font_put(it+88u,8u);
        return s->later.move(s->later.context,it,more,current);
    }
    const unsigned char *slot=cup_rt_array_reference_slot(array,CUP_START_FONT_HANDLES,index);
    if (!slot) return 0;
    unsigned char *handle=(unsigned char *)(uintptr_t)font_word(slot);
    if ((handle && cup_rt_typeof(handle)!=CUP_START_TITLE_HANDLE) ||
        !cup_rt_store_ref(it+20u,handle,CUP_START_TITLE_HANDLE) ||
        !cup_rt_store_ref(it+80u,handle,CUP_START_TITLE_HANDLE)) return 0;
    if (!it[84u]) font_put(it+88u,7u);
    *current=handle;
    *more=1u;
    return 1;
}
""".replace("@COUNT@",str(count))


def verify_arm11(source,compiler):
    from .cuphead_player_template_native import run_private_arm11
    run_private_arm11(source+r"""
static _Alignas(8) unsigned char arena[16384];
static unsigned char *it,*data,*font_handles,*handles[50];
static unsigned calls,readiness;
static int initialize(void *ctx,unsigned char **out)
{
    unsigned char *title=0;
    if (ctx!=&calls || ++calls!=1u || !cup_start_title_initial_data(&title) ||
        title!=data || data[0]!=1u || font_word(it+4u) || font_word(it+88u)!=UINT32_MAX) return 0;
    *out=font_handles;
    return 1;
}
static int later(void *ctx,unsigned char *iterator,uint32_t *more,unsigned char **current)
{
    (void)current;
    if (ctx!=&readiness || iterator!=it || font_word(it+88u)!=8u || font_word(it+16u)!=50u) return 0;
    ++readiness;
    *more=0;
    return 1;
}
int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *value=arena;
    if (!cup_start_title_initial_data(&value) || value) return 2;
    data=cup_rt_new(CUP_START_TITLE_DATA,1u);
    it=cup_rt_new(CUP_FIRST_START_ITERATOR,92u);
    unsigned char *override=cup_rt_new(CUP_START_TITLE_OVERRIDE,4u),*current=0;
    font_handles=cup_rt_new_mapped_array(CUP_START_FONT_HANDLES,50u,4u,0u);
    if (!data || !it || !override || !font_handles ||
        !cup_rt_store_ref(it,data,CUP_START_TITLE_DATA) ||
        !cup_rt_store_ref(it+4u,override,CUP_START_TITLE_OVERRIDE)) return 3;
    data[0]=1u;
    uint32_t next_gap=1u;
    for (unsigned i=0;i<50u;++i) {
        if (i==next_gap) { next_gap+=3u; continue; }
        handles[i]=cup_rt_new(CUP_START_TITLE_HANDLE,4u);
        unsigned char *slot=cup_rt_array_reference_slot(font_handles,CUP_START_FONT_HANDLES,i);
        if (!handles[i] || !slot || !cup_rt_store_ref(slot,handles[i],CUP_START_TITLE_HANDLE)) return 4;
    }
    CupStartFonts s={&calls,initialize,{later,&readiness}};
    uint32_t more=3;
    font_put(it+88u,6u);
    for (unsigned i=0;i<50u;++i) {
        current=it;
        if (!cup_start_fonts_move_parent(&s,it,&more,&current) ||
            current!=handles[i] || more!=1u || calls!=1u || readiness ||
            font_word(it+16u)!=i || font_word(it+88u)!=7u ||
            font_word(it+20u)!=(uint32_t)(uintptr_t)handles[i]) return 5;
    }
    if (!cup_start_fonts_move_parent(&s,it,&more,&current) || calls!=1u || readiness!=1u || more)
        return 6;
    if (!cup_rt_bind_arena(arena,sizeof arena) || !cup_start_title_initial_data(&value) || value)
        return 7;
    return 0;
}
""",compiler)
