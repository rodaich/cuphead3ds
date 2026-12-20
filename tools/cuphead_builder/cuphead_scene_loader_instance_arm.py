"""Compile the original lazy SceneLoader instance lookup from private resources."""
from hashlib import sha256

from .cuphead_collision_layout import blob, rows, table_name, type_name
from .cuphead_dialoguer_resource import Resources
from .cuphead_level_scene_lookup_arm import GAME_SHA
from .cuphead_original_scene_handoff import GAME, body, checked_method, row, token
from .cuphead_player_template_native import run_private_arm11
from .cuphead_stage_index import data_directory
from .cuphead_startup_prefab_source import graph, lookup_boot_resource

ENTRY=0x0600441a
OWNER=0x02000afc
FIELD=0x040049d1


def need(ok):
    if not ok:
        raise ValueError("original_scene_loader_instance_unverified")


def prove(md,audit,sha):
    need(sha==GAME_SHA)
    pe=md.game
    t=pe.net.mdtables
    cls=row(t,"TypeDef",OWNER)
    method=checked_method(t,OWNER,ENTRY,"SceneLoader","get_instance","000012abf0",True)
    code=body(pe,audit[ENTRY],method,GAME,"get_instance","000012abf0")
    need(sha256(b"".join(i.get_bytes() for i in code)).hexdigest()==
         "8ed84a4416605999ce57f6bbfb89288981db337c9b910261dd93adf7030cd1ae")
    need(tuple(token(code[i]) for i in (0,2,5,6,7,8,9,10))==
         (FIELD,0x0a000003,0x0a000612,0x0a000613,0x01000012,0x2b0002ca,FIELD,FIELD))
    field=row(t,"Field",FIELD)
    need(any(e.row is field for e in cls.FieldList) and field.Flags.fdStatic and field.Flags.fdPrivate
         and not (field.Flags.fdLiteral or field.Flags.fdHasFieldRVA or field.Flags.fdInitOnly)
         and str(field.Name)=="_instance" and blob(field.Signature).hex()=="0612abf0"
         and not any(d.Extends and d.Extends.row is cls for d in rows(t,"TypeDef")))
    spec=row(t,"MethodSpec",0x2b0002ca)
    need(table_name(spec.Method)=="MemberRef" and blob(spec.Instantiation).hex()=="0a0112abf0")
    gameobject=row(t,"TypeRef",0x01000012)
    _,linked_go,scope=md.resolve_ref(t,gameobject)
    need(scope=="UnityEngine.CoreModule" and type_name(linked_go)=="UnityEngine.GameObject")
    for ref,typ,name,sig,core_sig,rid,static in (
        (row(t,"MemberRef",3),"UnityEngine.Object","op_Equality","000202128205128205","00020212830c12830c",0xfb0,True),
        (row(t,"MemberRef",1554),"UnityEngine.Resources","Load","00011282050e","000112830c0e",0xc6f,True),
        (row(t,"MemberRef",1555),"UnityEngine.Object","Instantiate","0001128205128205","000112830c12830c",0xfa4,True),
        (spec.Method.row,"UnityEngine.GameObject","GetComponent","3001001e00","3001001e00",0x46a,False),
    ):
        need(table_name(ref.Class)=="TypeRef" and type_name(ref.Class.row)==typ
             and str(ref.Name)==name and blob(ref.Signature).hex()==sig)
        core,owner,module=md.resolve_ref(t,ref.Class.row)
        exact=row(core,"MethodDef",0x06000000|rid)
        need(module=="UnityEngine.CoreModule" and any(e.row is exact for e in owner.MethodList)
             and str(exact.Name)==name and blob(exact.Signature).hex()==core_sig
             and exact.Flags.mdStatic==static and (name!="GetComponent" or owner is linked_go))

    handle=token(code[4])
    need(code[4].opcode.name=="ldstr" and handle>>24==0x70)
    key=pe.net.user_strings.get(handle&0xffffff).value
    need(type(key) is str and 0<len(key)<=240 and key.isascii() and all(32<=ord(c)<127 for c in key))
    return key


def prove_prefab(installation,key):
    import UnityPy
    resources=Resources(data_directory(installation),UnityPy.load)
    source,pointer=lookup_boot_resource(resources.manager_trees(),key)
    # The original overload is nongeneric and follows a GameObject cast after
    # Instantiate. Never coerce a serialized component into its parent owner.
    root=resources.follow(source,pointer,"GameObject")
    owners=graph(resources,root,root_script="SceneLoader")
    return len(owners),sum(len(o["components"]) for o in owners)


def emit(key):
    need(key and key.isascii() and len(key)<=240)
    return r"""
#include "cuphead_object_arena.h"
#include "cuphead_managed_string.h"
#include "cuphead_unity_objects.h"
extern int cup_scene_loader_ensure_initialized(void);
extern unsigned char *cup_scene_loader_resource_load(unsigned char *);
extern unsigned char *cup_scene_loader_resource_instantiate(unsigned char *);
static unsigned char *scene_loader_instance;
static uint32_t scene_loader_generation;
static const uint16_t loader_resource_key[]={@key@};

static uint32_t refresh_scene_loader_instance(void) {
    if (!cup_scene_loader_ensure_initialized()) __builtin_trap();
    const uint32_t generation=cup_rt_generation();
    if (!generation) __builtin_trap();
    if (scene_loader_generation!=generation) {
        scene_loader_generation=generation;
        scene_loader_instance=0;
    }
    return generation;
}

/* Shared by the verified original Awake stsfld and lazy instance lookup. */
void cup_scene_loader_store_awake_instance(unsigned char *receiver) {
    refresh_scene_loader_instance();
    if (!cup_u_is_registered_component(receiver,UINT32_C(0x02000afc))) __builtin_trap();
    scene_loader_instance=receiver;
}

unsigned char *cup_aot_0600441a(void) {
    const uint32_t generation=refresh_scene_loader_instance();
    if (!cup_u_equal(scene_loader_instance,0)) return scene_loader_instance;
    unsigned char *key=cup_rt_intern_string(loader_resource_key,sizeof loader_resource_key/sizeof loader_resource_key[0]);
    if (!key) __builtin_trap();
    unsigned char *source=cup_scene_loader_resource_load(key);
    if (!source || cup_rt_typeof(source)!=UINT32_C(0x02ffffff) || cup_rt_generation()!=generation)
        __builtin_trap();
    unsigned char *clone=cup_scene_loader_resource_instantiate(source);
    if (!clone || clone==source || cup_rt_generation()!=generation
        || !cup_u_is_registered_gameobject(clone,UINT32_C(0x02ffffff))) __builtin_trap();
    scene_loader_instance=cup_u_get_unique_exact_component(clone,UINT32_C(0x02000afc));
    return scene_loader_instance;
}
""".replace("@key@",",".join(str(ord(c)) for c in key))


def verify_arm11(source,compiler):
    run_private_arm11(source+r"""
static _Alignas(8) unsigned char instance_arena[2048];
static unsigned char *source_obj,*last_component;
static unsigned loads,clones,error;
int cup_scene_loader_ensure_initialized(void) { return cup_rt_generation()!=0; }

unsigned char *cup_scene_loader_resource_load(unsigned char *key) {
    if (key!=cup_rt_intern_string(loader_resource_key,sizeof loader_resource_key/sizeof loader_resource_key[0]))
        error=1;
    ++loads;
    return source_obj;
}
unsigned char *cup_scene_loader_resource_instantiate(unsigned char *prefab) {
    if (prefab!=source_obj) error=1;
    ++clones;
    unsigned char *go=cup_rt_new(UINT32_C(0x02ffffff),4);
    last_component=cup_rt_new(UINT32_C(0x02000afc),4);
    if (!go || !last_component || !cup_u_register(go,go) || !cup_u_register(last_component,go)) return 0;
    return go;
}
int main(void) {
    if (!cup_rt_bind_arena(instance_arena,sizeof instance_arena)) return 1;
    source_obj=cup_rt_new(UINT32_C(0x02ffffff),4);
    unsigned char *first=cup_aot_0600441a();
    if (!first || first!=last_component || first!=cup_aot_0600441a()
        || loads!=1 || clones!=1 || error) return 2;
    if (!cup_u_finalize_destroy(first)) return 3;
    unsigned char *other=cup_aot_0600441a();
    if (!other || other==first || loads!=2 || clones!=2 || error) return 4;
    if (!cup_rt_bind_arena(instance_arena,sizeof instance_arena)) return 5;
    source_obj=cup_rt_new(UINT32_C(0x02ffffff),4);
    if (!cup_aot_0600441a() || loads!=3 || clones!=3 || error) return 6;
    return 0;
}
""",compiler,extra_sources=("cuphead_managed_string.c",))
