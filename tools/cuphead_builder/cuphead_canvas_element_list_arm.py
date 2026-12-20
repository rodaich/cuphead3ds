"""Bind the authentic closed Mono List<ICanvasElement> for the Canvas Image path."""
from . import cuphead_canvas_registry_arm as registry
from . import cuphead_scene_loader_alpha_arm as alpha
from .cuphead_collision_layout import blob, CilMethodBody, _DnfileMethodBodyReader, rows
from .cuphead_original_scene_handoff import checked_method, row, token
from .cuphead_original_boot_scene import file_sha
from .cuphead_player_death_factory_proof import signed_clr
from .cuphead_stage_managed_storage import RawStorage

CLR="mscorlib.dll"
CLR_SHA="d7d365d8f36c3f43f74fa7cf9ee96f029c79f250643736f8aa4d3eccd57957d8"
LIST=0x0200010e
LIST_NAME="System.Collections.Generic.List`1"


def prove(md,audit,sha):
    image_tag,size,busy=registry.prove(md,audit,sha)
    ui=RawStorage(md,sha).linked_ui().tables
    path=md.directory/CLR
    alpha.need(path.is_file() and not path.is_symlink() and file_sha(path)==CLR_SHA)
    mono=md.load(path)
    t=signed_clr(md,row(ui,"TypeRef",0x01000001),LIST_NAME)
    alpha.need(t is mono.net.mdtables and image_tag==0x02a0004e)
    lst=row(t,"TypeDef",LIST)
    alpha.need([g.Number for g in rows(t,"GenericParam") if g.Owner.row is lst]==[0] and
               not lst.Flags.tdExplicitLayout and
               tuple((str(f.row.Name),blob(f.row.Signature).hex(),f.row.Flags.fdStatic) for f in lst.FieldList)==
               (("DefaultCapacity","0608",True),("_items","061d1300",False),("_size","0608",False),
                ("_version","0608",False),("EmptyArray","061d1300",True)))
    alpha.need(blob(row(t,"TypeSpec",0x1b00008e).Signature).hex()=="1300")
    for rid,owner,ty,n,sig,static,fp,edges in (
        (0xd09,LIST,LIST_NAME,".ctor","200001",False,
         "e021e473825a901429ee6b168e2d37a910402d9f6954076e00431951f6196db7",
         {1:0x06000001,3:0x0a0000f1,4:0x0a0000f2}),
        (0xd0d,LIST,LIST_NAME,".cctor","000001",True,
         "c91944d4998fd0dd0b46ebdf4d2c352664430a42eedf4d5e5b05ec4775b89364",{1:0x1b00008e,2:0x0a0000ed}),
        (0xd1d,LIST,LIST_NAME,"Add","2001011300",False,
         "1fc19384d6c1aefee3238759996eeac1be2aac7d1cdad2571c3a5fb2cbf34282",
         {9:0x0a000102,22:0x1b00008e,28:0x0a000103}),
        (0xd1e,LIST,LIST_NAME,"GrowIfNeeded","20010108",False,
         "924b2cc98b314747e6cf8509c7c1c524c073a531fb890eae7a882dfaa78196b6",{20:0x0a000105}),
        (0xd59,LIST,LIST_NAME,"get_Capacity","200008",False,
         "ad4f5f7c44be4ae4c4adee08dcd72e25f74f05cead729c72a4736e7acad56a5c",{1:0x0a0000f2}),
        (0xd5a,LIST,LIST_NAME,"set_Capacity","20010108",False,
         "c8599bdfe8dede542b93b1c04587b5bc3d22bd27bd0771c5bc092a35c7642cce",{9:0x2b000030}),
        (0xd5b,LIST,LIST_NAME,"get_Count","200008",False,
         "01edac52d607e14406d43df64032466b3752af648afb88ea54ef117c444c7165",{1:0x0a0000f7}),
        (0x468,0x02000029,"System.Array","Resize","10010201101d1e0008",True,
         "da0ff9beda1a553a3d36af14ace8815116922d70e0c2f718e250d19a3d0e31d4",{11:0x2b000018}),
        (0x469,0x02000029,"System.Array","Resize","10010301101d1e000808",True,
         "ff68fc7197f36a238871a65a8b37b9c7e421d42ec77c618a7f87e4526220b067",{29:0x06000435}),
        (0x435,0x02000029,"System.Array","Copy","0003011280a41280a408",True,
         "0f40a65d937b63f13711dce48010a37441e46212b14ebc6bc53a6c58b24700cc",{}),
        (0x3f0f,0x02000682,"System.Math","Max","0002080808",True,
         "2fb52dfcd6a3b9f9c4716eedff6fe17a2ac478aaf27717085ac4343a09cde1a5",{}),
        (0x3f1a,0x02000682,"System.Math","Min","0002080808",True,
         "5ee8126ed0e3b10f2bc2da404fe49286a00a15d2b754c179e64f2e6a6fd0503e",{}),
    ):
        m=checked_method(t,owner,0x06000000|rid,ty,n,sig,static)
        b=CilMethodBody(_DnfileMethodBodyReader(mono,m))
        alpha.need(not b.exception_handlers and alpha.digest(b.instructions)==fp
                   and all(token(b.instructions[j])==v for j,v in edges.items()))
    return image_tag,size,busy


def emit(proof):
    image_tag,size,_=proof
    alpha.need(image_tag==0x02a0004e and type(size) is int and 0<size<=65532 and size%4==0)
    return r'''
#include "cuphead_object_arena.h"
#include "cuphead_progress_ref_list.h"
#define CANVAS_LIST_IMAGE_BYTES @size@u
_Static_assert(CUP_UI_CANVAS_IMAGE_TAG==0x02a0004eu,"wrong linked UI type scope");

unsigned char *cup_ui_canvas_element_list_new(void) {
    unsigned char *list=cup_progress_ref_list_create(CUP_UI_CANVAS_ELEMENT_LIST);
    if (!list) __builtin_trap();
    return list;
}
void cup_ui_canvas_element_list_add(unsigned char *list,unsigned char *element) {
    if (element && !cup_rt_matches_payload(element,CUP_UI_CANVAS_IMAGE_TAG,CANVAS_LIST_IMAGE_BYTES))
        __builtin_trap();
    if (!cup_progress_ref_list_add(CUP_UI_CANVAS_ELEMENT_LIST,list,element)) __builtin_trap();
}
uint32_t cup_ui_canvas_element_list_count(unsigned char *list) {
    CupProgressRefListState state;
    if (!cup_progress_ref_list_state(CUP_UI_CANVAS_ELEMENT_LIST,list,&state)) __builtin_trap();
    return state.size;
}
'''.replace("@size@",str(size))


def verify_arm11(source,compiler):
    from .cuphead_player_template_native import run_private_arm11
    run_private_arm11(source+r"""
static _Alignas(8) unsigned char arena[16384];
static unsigned char *items[9];
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *layout=cup_ui_canvas_element_list_new();
    unsigned char *graphics=cup_ui_canvas_element_list_new();
    CupProgressRefListState a,b;
    if (layout==graphics || !cup_progress_ref_list_state(CUP_UI_CANVAS_ELEMENT_LIST,layout,&a) ||
        !cup_progress_ref_list_state(CUP_UI_CANVAS_ELEMENT_LIST,graphics,&b) || a.items!=b.items ||
        a.size || a.version || a.capacity) return 2;
    for (unsigned i=0;i<9;++i) {
        items[i]=i==4 ? 0 : cup_rt_new(CUP_UI_CANVAS_IMAGE_TAG,CANVAS_LIST_IMAGE_BYTES);
        if (i!=4 && !items[i]) return 3;
        cup_ui_canvas_element_list_add(graphics,items[i]);
        if (cup_ui_canvas_element_list_count(graphics)!=i+1 ||
            !cup_progress_ref_list_state(CUP_UI_CANVAS_ELEMENT_LIST,graphics,&b) ||
            b.version!=i+1 || b.capacity!=(i<4 ? 4u : i<8 ? 8u : 16u)) return 4;
    }
    for (unsigned i=0;i<9;++i) {
        unsigned char *actual=layout;
        if (!cup_progress_ref_list_get(CUP_UI_CANVAS_ELEMENT_LIST,graphics,i,&actual) || actual!=items[i]) return 5;
    }
    if (cup_ui_canvas_element_list_count(layout)!=0 ||
        cup_progress_ref_list_add(CUP_UI_CANVAS_ELEMENT_LIST,graphics,layout)) return 6;
    if (!cup_rt_bind_arena(arena,sizeof arena) ||
        cup_progress_ref_list_state(CUP_UI_CANVAS_ELEMENT_LIST,graphics,&b) ||
        cup_ui_canvas_element_list_count(cup_ui_canvas_element_list_new())) return 7;
    return 0;
}
""",compiler,extra_sources=("cuphead_progress_ref_list.c",))
