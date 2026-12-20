"""Lower the real linked UI registry and closed ICanvasElement IndexedSet append."""
from . import cuphead_scene_loader_alpha_arm as alpha
from .cuphead_collision_layout import blob, CilMethodBody, _DnfileMethodBodyReader, rows, table_name, type_name
from .cuphead_original_scene_handoff import checked_method, row, token
from .cuphead_player_death_factory_proof import signed_clr
from .cuphead_stage_managed_storage import RawStorage

UI=alpha.UI
REG, ELEMENT, SET=0x0200003e,0x0200003d,0x020000a0
REG_TAG=alpha.UI_NATIVE_BASE|(REG&0xfffff)
SET_TAG=alpha.UI_NATIVE_BASE|(SET&0xfffff)
LIST_SIG, DICT_SIG, SET_SIG="151205011300","15121d02130008","15128280011300"
CLOSED_SET="15128280011280f4"


def prove(md,audit,sha):
    _,_,image_tag,image_size,_=alpha.prove(md,audit,sha)
    raw=RawStorage(md,sha)
    ui=raw.linked_ui().tables
    pe=md.load(md.directory/(UI+".dll"))
    reg=row(ui,"TypeDef",REG)
    element=row(ui,"TypeDef",ELEMENT)
    set_=row(ui,"TypeDef",SET)
    graphic=row(ui,"TypeDef",alpha.GRAPHIC)
    alpha.need(pe.net.mdtables is ui and type_name(element)==UI+".ICanvasElement" and
               element.Flags.tdInterface and any(x.Class.row is graphic and x.Interface.row is element
                                               for x in rows(ui,"InterfaceImpl")))
    for owner,expected in (
        (reg,((0xcc,"s_Instance","061280f8",True),(0xcd,"m_PerformingLayoutUpdate","0602",False),
              (0xce,"m_PerformingGraphicUpdate","0602",False),(0xcf,"m_LayoutRebuildQueue","06"+CLOSED_SET,False),
              (0xd0,"m_GraphicRebuildQueue","06"+CLOSED_SET,False),
              (0xd1,"s_SortLayoutFunction","0615120d011280f4",True),
              (0xd2,"<>f__mg$cache0","0615120d011280f4",True))),
        (set_,((0x2c8,"m_List","06"+LIST_SIG,False),(0x2c9,"m_Dictionary","06"+DICT_SIG,False))),
    ):
        alpha.need(tuple((x.row_index,str(x.row.Name),blob(x.row.Signature).hex(),x.row.Flags.fdStatic)
                         for x in owner.FieldList)==expected and not owner.Flags.tdExplicitLayout
                   and table_name(owner.Extends)=="TypeRef")
        signed_clr(md,owner.Extends.row,"System.Object")
    for rid,typename in ((1,"System.Collections.Generic.List`1"),(7,"System.Collections.Generic.Dictionary`2"),
                         (3,"System.Comparison`1")):
        signed_clr(md,row(ui,"TypeRef",0x01000000|rid),typename)
    for rid,name,sig,parentsig in (
        (0xed,".ctor","200001",CLOSED_SET),(0xf9,"AddUnique","2001021300",CLOSED_SET),
        (0xfc,".ctor","2002011c18","15120d011280f4"),
        (0x31d,"m_List","06"+LIST_SIG,SET_SIG),(0x31e,"Add","2001011300",LIST_SIG),
        (0x31f,"m_Dictionary","06"+DICT_SIG,SET_SIG),(0x320,"get_Count","200008",LIST_SIG),
        (0x321,"Add","20020113001301",DICT_SIG),(0x322,"ContainsKey","2001021300",DICT_SIG),
        (0x334,".ctor","200001",LIST_SIG),(0x335,"m_List","06"+LIST_SIG,SET_SIG),
        (0x336,".ctor","200001",DICT_SIG),(0x337,"m_Dictionary","06"+DICT_SIG,SET_SIG),
    ):
        r=row(ui,"MemberRef",0x0a000000|rid)
        alpha.need(str(r.Name)==name and blob(r.Signature).hex()==sig and table_name(r.Class)=="TypeSpec"
                   and blob(r.Class.row.Signature).hex()==parentsig)
    for rid,name,sig,typename,scope in (
        (0x29,".ctor","200001","System.Object","mscorlib"),
        (0xfa,"Format","00020e0e1c","System.String","mscorlib"),
        (0x13,"LogError","0001011c","UnityEngine.Debug","UnityEngine.CoreModule"),
        (0xef,"add_willRenderCanvases","0001011281a1","UnityEngine.Canvas","UnityEngine.UIModule"),
    ):
        r=row(ui,"MemberRef",0x0a000000|rid)
        alpha.need(str(r.Name)==name and blob(r.Signature).hex()==sig and type_name(r.Class.row)==typename)
        if scope=="mscorlib":
            signed_clr(md,r.Class.row,typename)
        else:
            _,owner=raw.scoped(r.Class.row,scope,typename)
            candidates=[x.row for x in owner.MethodList if str(x.row.Name)==name and
                        blob(x.row.Signature).hex()==("0001011214" if rid==0xef else sig)]
            alpha.need(len(candidates)==1 and candidates[0].Flags.mdStatic)
    busy=None
    for rid,owner,typename,name,sig,static,digest,edges in (
        (0x190,REG,UI+".CanvasUpdateRegistry",".ctor","200001",False,
         "09c4ad3963208506a3edfce14e5e556bb821cc3f2439c14eee0fccf6d711594d",
         {1:0x0a0000ed,2:0x040000cf,4:0x0a0000ed,5:0x040000d0,7:0x0a000029,
          10:0x06000194,11:0x0a0000ee,12:0x0a0000ef}),
        (0x191,REG,UI+".CanvasUpdateRegistry","get_instance","00001280f8",True,
         "5bf79f06b8f998c291f5a352f635c0849ad4bc1fdd57db37bc0dec59a719a91f",
         {1:0x040000cc,3:0x06000190,4:0x040000cc,5:0x040000cc}),
        (0x19a,REG,UI+".CanvasUpdateRegistry","RegisterCanvasElementForGraphicRebuild","0001011280f4",True,
         "29b3816c631e1666514b6534c06801df59df91e9a577877b7dd7702eb9073330",
         {1:0x06000191,3:0x0600019c}),
        (0x19c,REG,UI+".CanvasUpdateRegistry","InternalRegisterCanvasElementForGraphicRebuild","2001021280f4",False,
         "5fd1125b35e6af6185131c741a32e1d123a7f0e1859f509224fe1f0331bb9e66",
         {2:0x040000ce,7:0x0a0000fa,8:0x0a000013,13:0x040000d0,15:0x0a0000f9}),
        (0x1a2,REG,UI+".CanvasUpdateRegistry",".cctor","000001",True,
         "ae9885a9c5430d8abbc99bad55a44535b92baea885a12b1765f922f81ba7edeb",
         {0:0x040000d2,3:0x06000196,4:0x0a0000fc,5:0x040000d2,6:0x040000d2,7:0x040000d1}),
        (0x5d9,SET,UI+".Collections.IndexedSet`1",".ctor","200001",False,
         "3cfe36a2947e5be9492d32bfb94625a549734e88775cdf6c700fff73604fa6e1",
         {1:0x0a000334,2:0x0a000335,4:0x0a000336,5:0x0a000337,7:0x0a000029}),
        (0x5db,SET,UI+".Collections.IndexedSet`1","AddUnique","2001021300",False,
         "39894eca44cb33715643df0230c96cc712ff7f71a2172bdccd9fb97be95bd8b9",
         {2:0x0a00031f,4:0x0a000322,10:0x0a00031d,12:0x0a00031e,14:0x0a00031f,
          17:0x0a00031d,18:0x0a000320,21:0x0a000321}),
    ):
        m=checked_method(ui,owner,0x06000000|rid,typename,name,sig,static)
        il=CilMethodBody(_DnfileMethodBodyReader(pe,m))
        code=il.instructions
        alpha.need(not il.exception_handlers and alpha.digest(code)==digest and all(token(code[i])==e for i,e in edges.items()))
        if rid==0x19c:
            literal=token(code[5])
            alpha.need(literal>>24==0x70)
            busy=pe.net.user_strings.get(literal&0xffffff).value
    alpha.need(type(busy) is str and 0<len(busy)<=256 and busy.isascii() and "{0}" in busy)
    return image_tag,image_size,busy


def emit(proof):
    image_tag,image_size,busy=proof
    alpha.need(alpha.UI_NATIVE_BASE<image_tag<alpha.UI_NATIVE_BASE+0x100000 and
               type(image_size) is int and 0<image_size<=65532 and image_size%4==0 and
               isinstance(busy,str) and 0<len(busy)<=256 and busy.isascii())
    return r'''
#include "cuphead_object_arena.h"
#include "cuphead_managed_string.h"
#include "cuphead_unity_objects.h"
#define REG_TAG UINT32_C(@reg@)
#define SET_TAG UINT32_C(@set@)
#define REG_IMAGE_TAG UINT32_C(@image@)
#define REG_IMAGE_SIZE @size@u

/* Resolved closed CLR collections and delegates. The engine provider must
 * supply these production functions; fixture implementations are not emitted. */
extern unsigned char *cup_ui_canvas_element_list_new(void);
extern unsigned char *cup_ui_canvas_element_dictionary_new(void);
extern void cup_ui_canvas_element_list_add(unsigned char *,unsigned char *);
extern uint32_t cup_ui_canvas_element_list_count(unsigned char *);
extern int cup_ui_canvas_element_dictionary_contains(unsigned char *,unsigned char *);
extern void cup_ui_canvas_element_dictionary_add(unsigned char *,unsigned char *,uint32_t);
extern unsigned char *cup_ui_make_sort_layout_comparison(void);
extern void cup_ui_subscribe_canvas_registry_perform_update(unsigned char *);
extern void cup_ui_canvas_registry_log_busy(unsigned char *format,unsigned char *element);

static unsigned char *registry_instance,*comparison_cache,*sort_function;
static uint32_t registry_generation,creating;
static const uint16_t registry_busy_message[]={@busy@};

static unsigned char *registry_ref(const unsigned char *p) {
    uint32_t v=(uint32_t)p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24);
    return (unsigned char *)(uintptr_t)v;
}
static void registry_store(unsigned char *p,unsigned char *obj,uint32_t g) {
    uint32_t tag=cup_rt_typeof(obj);
    if (g!=cup_rt_generation() || !tag || !cup_rt_store_ref(p,obj,tag)) __builtin_trap();
}
static unsigned char *registry_make_set(uint32_t g) {
    unsigned char *set=cup_rt_new(SET_TAG,8);
    if (!set) __builtin_trap();
    unsigned char *list=cup_ui_canvas_element_list_new();
    registry_store(set,list,g);
    unsigned char *dict=cup_ui_canvas_element_dictionary_new();
    registry_store(set+4,dict,g);
    return set;
}
unsigned char *cup_ui_get_canvas_update_registry(void) {
    uint32_t g=cup_rt_generation();
    if (!g) __builtin_trap();
    if (registry_generation!=g) {
        registry_generation=g;
        registry_instance=0; comparison_cache=0; sort_function=0; creating=0;
    }
    if (registry_instance) return registry_instance;
    if (creating) __builtin_trap();
    creating=1;
    if (!comparison_cache) {
        unsigned char *comparison=cup_ui_make_sort_layout_comparison();
        if (g!=cup_rt_generation() || !cup_rt_typeof(comparison)) __builtin_trap();
        comparison_cache=comparison;
    }
    sort_function=comparison_cache;
    unsigned char *reg=cup_rt_new(REG_TAG,12);
    if (!reg) __builtin_trap();
    unsigned char *layout=registry_make_set(g);
    registry_store(reg+4,layout,g);
    unsigned char *graphics=registry_make_set(g);
    registry_store(reg+8,graphics,g);
    cup_ui_subscribe_canvas_registry_perform_update(reg);
    if (g!=cup_rt_generation()) __builtin_trap();
    registry_instance=reg;
    creating=0;
    return reg;
}
unsigned char *cup_ui_canvas_layout_sort_comparison(void) {
    if (registry_generation!=cup_rt_generation() || !sort_function) __builtin_trap();
    return sort_function;
}

static int registry_indexed_set_add_unique(unsigned char *set,unsigned char *element,uint32_t g) {
    if (!cup_rt_matches_payload(set,SET_TAG,8)) __builtin_trap();
    unsigned char *list=registry_ref(set);
    unsigned char *dict=registry_ref(set+4);
    if (!cup_rt_typeof(list) || !cup_rt_typeof(dict)) __builtin_trap();
    int exists=cup_ui_canvas_element_dictionary_contains(dict,element);
    if (g!=cup_rt_generation() || (exists!=0 && exists!=1)) __builtin_trap();
    if (exists) return 0;
    cup_ui_canvas_element_list_add(list,element);
    if (g!=cup_rt_generation()) __builtin_trap();
    uint32_t count=cup_ui_canvas_element_list_count(list);
    if (g!=cup_rt_generation() || !count || count>INT32_MAX) __builtin_trap();
    cup_ui_canvas_element_dictionary_add(dict,element,count-1u);
    if (g!=cup_rt_generation()) __builtin_trap();
    return 1;
}
void cup_ui_register_graphic_rebuild(unsigned char *element) {
    unsigned char *reg=cup_ui_get_canvas_update_registry();
    uint32_t g=cup_rt_generation();
    if (!cup_rt_matches_payload(element,REG_IMAGE_TAG,REG_IMAGE_SIZE) ||
        !cup_u_is_registered_component(element,REG_IMAGE_TAG)) __builtin_trap();
    if (reg[1]) {
        unsigned char *format=cup_rt_intern_string(registry_busy_message,
                         sizeof registry_busy_message/sizeof registry_busy_message[0]);
        if (!format) __builtin_trap();
        cup_ui_canvas_registry_log_busy(format,element);
        return;
    }
    (void)registry_indexed_set_add_unique(registry_ref(reg+8),element,g);
}
'''.replace("@reg@",hex(REG_TAG)).replace("@set@",hex(SET_TAG)).replace(
        "@image@",hex(image_tag)).replace("@size@",str(image_size)).replace("@busy@",",".join(map(str,map(ord,busy))))


def verify_arm11(source,compiler,*,list_source=None):
    from .cuphead_player_template_native import run_private_arm11
    extra=("#define CANVAS_REAL_LIST 1\n"+list_source) if list_source is not None else ""
    run_private_arm11(source+extra+r"""
static _Alignas(8) unsigned char arena[16384];
static unsigned char *list_obj[2],*dictionary[2],*items[2],*seen[2],*comp,*subscribed;
static unsigned lists,dicts,count,lookups,adds,busy_calls,subscriptions;
#ifndef CANVAS_REAL_LIST
unsigned char *cup_ui_canvas_element_list_new(void) {
    if (lists>=2) __builtin_trap();
    return list_obj[lists++]=cup_rt_new(0x02b00001u,4);
}
#endif
unsigned char *cup_ui_canvas_element_dictionary_new(void) {
    if (dicts>=2) __builtin_trap();
    return dictionary[dicts++]=cup_rt_new(0x02b00002u,4);
}
#ifndef CANVAS_REAL_LIST
void cup_ui_canvas_element_list_add(unsigned char *list,unsigned char *item) {
    if (list!=list_obj[1] || count!=adds || count>=2) __builtin_trap();
    items[count++]=item;
}
uint32_t cup_ui_canvas_element_list_count(unsigned char *list) {
    if (list!=list_obj[1]) __builtin_trap();
    return count;
}
#endif
int cup_ui_canvas_element_dictionary_contains(unsigned char *dict,unsigned char *item) {
    if (dict!=dictionary[1]) __builtin_trap();
    ++lookups;
    for (unsigned i=0;i<adds;++i) if (seen[i]==item) return 1;
    return 0;
}
void cup_ui_canvas_element_dictionary_add(unsigned char *dict,unsigned char *item,uint32_t index) {
#ifdef CANVAS_REAL_LIST
    if (index>=2 || !cup_progress_ref_list_get(CUP_UI_CANVAS_ELEMENT_LIST,list_obj[1],index,&items[index]))
        __builtin_trap();
    count=cup_ui_canvas_element_list_count(list_obj[1]);
#endif
    if (dict!=dictionary[1] || adds>=2 || index!=adds || count!=index+1 || items[index]!=item)
        __builtin_trap();
    seen[adds++]=item;
}
unsigned char *cup_ui_make_sort_layout_comparison(void) {
    if (comp || lists || dicts) __builtin_trap();
    return comp=cup_rt_new(0x02b00003u,4);
}
void cup_ui_subscribe_canvas_registry_perform_update(unsigned char *reg) {
    if (dicts!=2 || !comp || subscribed || !cup_rt_matches_payload(reg,REG_TAG,12))
        __builtin_trap();
    unsigned char *a=registry_ref(reg+4),*b=registry_ref(reg+8);
    if (a==b || !cup_rt_matches_payload(a,SET_TAG,8) || !cup_rt_matches_payload(b,SET_TAG,8)) __builtin_trap();
#ifdef CANVAS_REAL_LIST
    list_obj[0]=registry_ref(a); list_obj[1]=registry_ref(b);
    CupProgressRefListState x,y;
    if (list_obj[0]==list_obj[1] || cup_ui_canvas_element_list_count(list_obj[0]) ||
        cup_ui_canvas_element_list_count(list_obj[1]) ||
        !cup_progress_ref_list_state(CUP_UI_CANVAS_ELEMENT_LIST,list_obj[0],&x) ||
        !cup_progress_ref_list_state(CUP_UI_CANVAS_ELEMENT_LIST,list_obj[1],&y) || x.items!=y.items)
        __builtin_trap();
#else
    if (lists!=2) __builtin_trap();
#endif
    if (registry_ref(a)!=list_obj[0] || registry_ref(a+4)!=dictionary[0] ||
        registry_ref(b)!=list_obj[1] || registry_ref(b+4)!=dictionary[1] ||
        registry_instance) __builtin_trap();
    subscribed=reg; ++subscriptions;
}
void cup_ui_canvas_registry_log_busy(unsigned char *format,unsigned char *element) {
    if (format!=cup_rt_intern_string(registry_busy_message,sizeof registry_busy_message/sizeof registry_busy_message[0])
         || element!=items[0]) __builtin_trap();
    ++busy_calls;
}
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *go=cup_rt_new(0x02ffffffu,4);
    unsigned char *a=cup_rt_new(REG_IMAGE_TAG,REG_IMAGE_SIZE);
    unsigned char *b=cup_rt_new(REG_IMAGE_TAG,REG_IMAGE_SIZE);
    if (!go || !a || !b || !cup_u_register(go,go) || !cup_u_register(a,go) || !cup_u_register(b,go)) return 2;
    cup_ui_register_graphic_rebuild(a);
    cup_ui_register_graphic_rebuild(a);
    cup_ui_register_graphic_rebuild(b);
    if (count!=2 || adds!=2 || items[0]!=a || items[1]!=b || lookups!=3 || subscriptions!=1 ||
        cup_ui_get_canvas_update_registry()!=subscribed || cup_ui_canvas_layout_sort_comparison()!=comp) return 3;
    subscribed[1]=1;
    cup_ui_register_graphic_rebuild(a);
    if (count!=2 || adds!=2 || lookups!=3 || busy_calls!=1) return 4;
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 5;
    lists=dicts=0; subscribed=comp=0;
    unsigned char *current=cup_ui_get_canvas_update_registry();
    if (!current || current!=subscribed || subscriptions!=2 || current[1]!=0) return 6;
    return 0;
}
""",compiler,extra_sources=("cuphead_managed_string.c",) +
        (("cuphead_progress_ref_list.c",) if list_source is not None else ()))
