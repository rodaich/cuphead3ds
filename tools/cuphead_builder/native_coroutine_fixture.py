"""Generic null-yield coroutine scheduler and native CIL interface proof."""
import cuphead_arm11_aot as aot
from native_unity_api_fixture import member

STATE_TYPE="0x02000002"
STATE_NAME="Generic.Iterator"
OWNER="0x02000001"
ITER="0x01000001"
CORO="0x01000002"
DISP="0x01000003"
def field(rid,name):
    return {"kind":"metadata_token","table":"Field","rid":rid,
            "symbol":STATE_NAME+"::"+name,"declaring_type_token":STATE_TYPE}
STATE=field(1,"state")
DISPOSED=field(2,"disposed")
def binding(name,offset):
    return {"owner":STATE_NAME,"owner_token":STATE_TYPE,"symbol":STATE_NAME+"::"+name,
            "signature_hex":"0609","offset":offset,"object_size":8}

def coroutine_source():
    start=member("UnityEngine.MonoBehaviour::StartCoroutine","200112091205")
    methods={}
    move={**member("System.Collections.IEnumerator::MoveNext","200002"),"scope_assembly":"mscorlib","scope_public_key_token":"b77a5c561934e089"}
    dispose={**member("System.IDisposable::Dispose","200001"),"scope_assembly":"mscorlib","scope_public_key_token":"b77a5c561934e089"}
    for token,owner,name,sig,ops in [
        (0x06000301,OWNER,"Start","200112091205",[("ldarg.0",None),("ldarg.1",None),("callvirt",start),("ret",None)]),
        (0x06000302,STATE_TYPE,"MoveNext","200002",
         [("ldarg.0",None),("ldarg.0",None),("ldfld",STATE),("ldc.i4.1",None),("add",None),("stfld",STATE),
          ("ldarg.0",None),("ldfld",STATE),("ldc.i4.3",None),("clt",None),("ret",None)]),
        (0x06000303,STATE_TYPE,"Dispose","200001",
         [("ldarg.0",None),("ldarg.0",None),("ldfld",DISPOSED),("ldc.i4.1",None),("add",None),("stfld",DISPOSED),("ret",None)]),
        (0x06000304,OWNER,"CallMoveNext","0001021205",[("ldarg.0",None),("callvirt",move),("ret",None)]),
        (0x06000305,OWNER,"CallDispose","000101120d",[("ldarg.0",None),("callvirt",dispose),("ret",None)]),
    ]:
        methods[token]={"type":"Generic.Component" if owner==OWNER else STATE_NAME,
                        "name":name,"declaring_type_token":owner,"signature_hex":sig,
                        "body_status":"decoded","exception_handlers":[],
                        "instructions":[{"offset":i,"opcode":op,"operand":arg} for i,(op,arg) in enumerate(ops)]}
    external={ITER:"System.Collections.IEnumerator",CORO:"UnityEngine.Coroutine",DISP:"System.IDisposable"}
    return aot.emit_c(methods,list(methods),fields={"0x04000001":binding("state",0),"0x04000002":binding("disposed",4)},
        ref_types={OWNER:"Generic.Component",STATE_TYPE:STATE_NAME,**external},external_types=external,unity_registry=True)

COROUTINE_RUNTIME=r"""
typedef uint32_t (*IterMove)(unsigned char *);
typedef void (*IterDispose)(unsigned char *);
typedef struct { unsigned char *identity; IterMove move; IterDispose dispose; } IteratorBinding;
typedef struct { SceneObject *owner; IteratorBinding binding; uint32_t active, resume_frame; } NativeCoroutine;
#define CO_CAP 8u
static NativeCoroutine co_slots[CO_CAP];
static uint32_t co_used, co_frame;
static IteratorBinding co_registry[CO_CAP];
static uint32_t co_registered;
static void co_finish(NativeCoroutine *c) {
    if (!c->active) return;
    c->active=0;
    if (c->binding.dispose) c->binding.dispose(c->binding.identity);
}
static void co_cancel_inactive(void) {
    for (uint32_t i=0;i<co_used;++i)
        if (co_slots[i].active && !co_slots[i].owner->effective_active) co_finish(&co_slots[i]);
}
static int co_register(unsigned char *identity, IterMove move, IterDispose dispose) {
    if (!identity || !move || co_registered>=CO_CAP) return 1;
    for (uint32_t i=0;i<co_registered;++i) if (co_registry[i].identity==identity) return 1;
    co_registry[co_registered++]=(IteratorBinding){identity,move,dispose};
    return 0;
}
static const IteratorBinding *co_find(unsigned char *iterator) {
    for (uint32_t i=0;i<co_registered;++i) if (co_registry[i].identity==iterator) return &co_registry[i];
    __builtin_trap();
}
uint32_t cup_rt_iter_move(unsigned char *iterator) {
    const IteratorBinding *binding=co_find(iterator);
    uint32_t result=binding->move(iterator);
    if (result>1) __builtin_trap();
    return result;
}
void cup_rt_iter_dispose(unsigned char *iterator) {
    const IteratorBinding *binding=co_find(iterator);
    if (!binding->dispose) __builtin_trap();
    binding->dispose(iterator);
}
static void co_step(NativeCoroutine *c) {
    uint32_t result=c->binding.move(c->binding.identity);
    if (result>1) __builtin_trap();
    if (!result) co_finish(c);
    else { if (co_frame==0xffffffffu) __builtin_trap(); c->resume_frame=co_frame+1; }
}
unsigned char *cup_u_start_coroutine(unsigned char *component,unsigned char *iterator) {
    SceneObject *owner=(SceneObject *)cup_u_get_game_object(component);
    if (!owner->effective_active || co_used>=CO_CAP || co_frame==0xffffffffu) __builtin_trap();
    const IteratorBinding *binding=NULL;
    for (uint32_t i=0;i<co_registered;++i) if (co_registry[i].identity==iterator) binding=&co_registry[i];
    if (!binding) __builtin_trap();
    for (uint32_t i=0;i<co_used;++i)
        if (co_slots[i].active && co_slots[i].binding.identity==iterator) __builtin_trap();
    NativeCoroutine *c=&co_slots[co_used++];
    *c=(NativeCoroutine){owner,*binding,1,co_frame};
    co_step(c);
    return c->active ? (unsigned char *)c : NULL;
}
static void co_tick(void) {
    if (co_frame==0xffffffffu) __builtin_trap();
    ++co_frame;
    co_cancel_inactive();
    uint32_t limit=co_used;
    for (uint32_t i=0;i<limit;++i)
        if (co_slots[i].active && co_slots[i].resume_frame<=co_frame) co_step(&co_slots[i]);
}
extern unsigned char *cup_aot_06000301(unsigned char *,unsigned char *);
extern uint32_t cup_aot_06000302(unsigned char *);
extern void cup_aot_06000303(unsigned char *);
extern uint32_t cup_aot_06000304(unsigned char *);
extern void cup_aot_06000305(unsigned char *);
static int verify_coroutines(const char *path) {
    Scene scene={0};
    int status=scene_load(&scene,path);
    if (status) return status;
    uint32_t first[2]={0,0},second[2]={0,0},immediate[2]={2,0},manual[2]={0,0};
    co_used=co_frame=co_registered=0;
    api_scene=&scene; api_owner=1;
    api_activity_hook=co_cancel_inactive;
    if (co_register((unsigned char *)first,cup_aot_06000302,cup_aot_06000303) ||
        co_register((unsigned char *)second,cup_aot_06000302,cup_aot_06000303) ||
        co_register((unsigned char *)immediate,cup_aot_06000302,cup_aot_06000303) ||
        co_register((unsigned char *)manual,cup_aot_06000302,cup_aot_06000303) ||
        !co_register((unsigned char *)first,cup_aot_06000302,cup_aot_06000303)) return 80;
    if (!cup_aot_06000304((unsigned char *)manual) || manual[0]!=1) return 89;
    cup_aot_06000305((unsigned char *)manual);
    if (manual[1]!=1) return 90;
    if (!cup_aot_06000301(&api_component,(unsigned char *)first) || first[0]!=1 || first[1]) return 81;
    if (!cup_aot_06000301(&api_component,(unsigned char *)second) || second[0]!=1 || second[1]) return 82;
    if (cup_aot_06000301(&api_component,(unsigned char *)immediate) || immediate[0]!=3 || immediate[1]!=1) return 83;
    co_tick();
    if (first[0]!=2 || second[0]!=2 || first[1] || second[1]) return 84;
    co_tick();
    if (first[0]!=3 || second[0]!=3 || first[1]!=1 || second[1]!=1 || immediate[1]!=1) return 85;
    first[0]=first[1]=0; second[0]=second[1]=0;
    if (!cup_aot_06000301(&api_component,(unsigned char *)first) ||
        !cup_aot_06000301(&api_component,(unsigned char *)second)) return 86;
    api_owner=0;
    cup_aot_06000201(&api_component); // disable parent; cancel child coroutines immediately
    if (first[0]!=1 || second[0]!=1 || first[1]!=1 || second[1]!=1) return 87;
    cup_aot_06000202(&api_component); // re-enable; cancelled routines must not restart
    co_tick();
    if (first[0]!=1 || second[0]!=1 || first[1]!=1 || second[1]!=1) return 88;
    api_activity_hook=NULL; api_scene=NULL;
    return 0;
}
"""
