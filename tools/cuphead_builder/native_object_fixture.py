"""Generic native arena allocation for verified managed constructors."""
import cuphead_arm11_aot as aot
from managed_native_layout import plan_payload

NAME="Generic.Payload"
TYPE="0x02000001"
STATE={"kind":"metadata_token","table":"Field","rid":1,"symbol":NAME+"::state","declaring_type_token":TYPE}
LINK={"kind":"metadata_token","table":"Field","rid":3,"symbol":NAME+"::link","declaring_type_token":TYPE}
BASE={"kind":"metadata_token","table":"MemberRef","symbol":"System.Object::.ctor","signature_hex":"200001",
      "scope_assembly":"mscorlib","scope_public_key_token":"b77a5c561934e089"}

def object_source():
    size,slots=plan_payload([("0x04000001",NAME+"::state","0609"),("0x04000002",NAME+"::unset","0609"),("0x04000003",NAME+"::link","061204")],{TYPE:NAME})
    fields={token:{"owner":NAME,"owner_token":TYPE,"symbol":symbol,"signature_hex":sig,
                   "offset":offset,"object_size":size} for token,(symbol,sig,offset) in slots.items()}
    methods={}
    for token,name,sig,ops,static in [
        (0x06000401,".ctor","20010109",[("ldarg.0",None),("call",BASE),("ldarg.0",None),("ldarg.1",None),("stfld",STATE),("ret",None)],False),
        (0x06000402,"Create","0001120409",[("ldarg.0",None),("newobj",{"kind":"metadata_token","table":"MethodDef","rid":0x401}),("ret",None)],True),
        (0x06000403,"SetLink","00020112041204",[("ldarg.0",None),("ldarg.1",None),("stfld",LINK),("ret",None)],True),
        (0x06000404,"ClearLink","0001011204",[("ldarg.0",None),("ldnull",None),("stfld",LINK),("ret",None)],True),
    ]:
        methods[token]={"type":NAME,"name":name,"signature_hex":sig,"declaring_type_token":TYPE,
                        "is_static":static,"is_virtual":False,"is_final":False,"body_status":"decoded",
                        "exception_handlers":[],"instructions":[{"offset":i,"opcode":op,"operand":arg} for i,(op,arg) in enumerate(ops)]}
    return aot.emit_c(methods,[0x06000402,0x06000403,0x06000404],fields=fields,ref_types={TYPE:NAME},object_sizes={TYPE:size},arena_ref_writes=True)

OBJECT_RUNTIME=r"""
#include <stdint.h>
#include <string.h>
#define ARENA_BYTES 1024u
#define ARENA_OBJECTS 16u
static _Alignas(4) unsigned char native_arena[ARENA_BYTES];
typedef struct { unsigned char *ptr; uint32_t type,size; } NativeAllocation;
static NativeAllocation allocations[ARENA_OBJECTS];
static uint32_t arena_used, arena_count;
unsigned char *cup_rt_new(uint32_t type,uint32_t size) {
    if ((type>>24)!=2 || !(type&0xffffffu) || !size || size>ARENA_BYTES ||
        arena_count>=ARENA_OBJECTS) return NULL;
    uint32_t padded=(size+3u)&~3u;
    if (padded>ARENA_BYTES-arena_used) return NULL;
    unsigned char *p=native_arena+arena_used;
    memset(p,0,padded);
    allocations[arena_count++]=(NativeAllocation){p,type,size};
    arena_used+=padded;
    return p;
}
/* Registered pointer slots only. This arena never collects or moves objects. */
int cup_rt_store_ref(unsigned char *slot,unsigned char *object,uint32_t type) {
    int destination=0,source=object==NULL;
    for(uint32_t i=0;i<arena_count;++i) {
        NativeAllocation *a=&allocations[i];
        if(a->type==0x02000001u && a->size==12u && slot==a->ptr+8u && type==0x02000001u)
            destination=1;
        if(a->ptr==object && a->type==type) source=1;
    }
    uintptr_t ptr=(uintptr_t)object;
    if(!destination || !source || ptr>UINT32_MAX) return 0;
    for(unsigned n=0;n<4;++n) slot[n]=(unsigned char)((uint32_t)ptr>>(8*n));
    return 1;
}
extern unsigned char *cup_aot_06000402(uint32_t);
extern void cup_aot_06000403(unsigned char *,unsigned char *);
extern void cup_aot_06000404(unsigned char *);
static uint32_t link_bits(const unsigned char *a) {
    return ((uint32_t)a[8]) | ((uint32_t)a[9]<<8) | ((uint32_t)a[10]<<16) | ((uint32_t)a[11]<<24);
}
static int verify_objects(void) {
    arena_used=arena_count=0;
    memset(native_arena,0xcd,sizeof(native_arena));
    unsigned char *a=cup_aot_06000402(0x12345678u);
    unsigned char *b=cup_aot_06000402(0x87654321u);
    if (!a || !b || a==b || arena_count!=2 || arena_used!=24 ||
        allocations[0].ptr!=a || allocations[1].ptr!=b ||
        allocations[0].type!=0x02000001u || allocations[0].size!=12) return 91;
    if (memcmp(a,"\x78\x56\x34\x12\x00\x00\x00\x00",8) ||
        memcmp(b,"\x21\x43\x65\x87\x00\x00\x00\x00",8)) return 92;
    if(link_bits(a)||link_bits(b)) return 107;
    cup_aot_06000403(a,b);
    if(link_bits(a)!=(uint32_t)(uintptr_t)b || link_bits(b)) return 108;
    if(cup_rt_store_ref(a,b,0x02000001u) || cup_rt_store_ref(a+8,b+1,0x02000001u) ||
       cup_rt_store_ref(a+8,b,0x02000002u) || link_bits(a)!=(uint32_t)(uintptr_t)b) return 109;
    cup_aot_06000404(a);
    if(link_bits(a)) return 110;
    if (cup_rt_new(0x06000001u,8) || cup_rt_new(0x02000001u,0) ||
        cup_rt_new(0x02000001u,1024) || arena_count!=2 || arena_used!=24) return 93;
    for (uint32_t i=2;i<ARENA_OBJECTS;++i)
        if (!cup_rt_new(0x02000002u,4)) return 94;
    if (cup_rt_new(0x02000002u,4) || arena_count!=ARENA_OBJECTS) return 95;
    return 0;
}
"""
