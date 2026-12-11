"""Synthetic static field/runtime boundary, no external application content."""
import cuphead_arm11_aot as aot
OWNER="0x02000001"
REF="0x02000002"
REFS={OWNER:"Example",REF:"Item"}
def field(rid,name,sig):
    operand={"kind":"metadata_token","table":"Field","rid":rid,
             "declaring_type_token":OWNER,"symbol":"Example::"+name}
    return operand,{"static":True,"owner_token":OWNER,"symbol":operand["symbol"],"signature_hex":sig}
COUNT, count=field(1,"count","0608")
RATIO, ratio=field(2,"ratio","060c")
ITEM, item=field(3,"item","061208")
BOOL, flag=field(4,"flag","0602")
BINDINGS={f"0x0400000{i}":row for i,row in enumerate((count,ratio,item,flag),1)}
def methods():
    return {0x06000600+i:{"signature_hex":sig,"body_status":"decoded","exception_handlers":[],
              "instructions":[{"offset":j,"opcode":op,"operand":arg} for j,(op,arg) in enumerate(ops)]}
            for i,(sig,ops) in enumerate([
        ("000008",[("ldsfld",COUNT),("ret",None)]),
        ("00010108",[("ldarg.0",None),("stsfld",COUNT),("ret",None)]),
        ("00000c",[("ldsfld",RATIO),("ret",None)]),
        ("0001010c",[("ldarg.0",None),("stsfld",RATIO),("ret",None)]),
        ("00001208",[("ldsfld",ITEM),("ret",None)]),
        ("0001011208",[("ldarg.0",None),("stsfld",ITEM),("ret",None)]),
        ("000002",[("ldsfld",BOOL),("ret",None)]),
    ],1)}
def static_source(bindings=BINDINGS):
    m=methods()
    return aot.emit_c(m,list(m),ref_types=REFS,static_fields=bindings)

STATIC_RUNTIME=r"""
#include <stdint.h>
#include <string.h>
static unsigned int static_initialized, static_init_calls, static_count, static_ratio, static_flag;
static unsigned char fixture_item;
static unsigned char *static_item;
/* Class initialization must precede all accesses and execute once. */
static void ensure_static(unsigned int owner) {
    if(owner!=0x02000001u) __builtin_trap();
    if(static_initialized) return;
    static_initialized=1; ++static_init_calls;
    static_count=17; static_ratio=0x3fc00000u; static_flag=42; static_item=&fixture_item;
}
uint32_t cup_rt_load_static_u32(uint32_t owner,uint32_t field) {
    ensure_static(owner);
    if(field==0x04000001u) return static_count;
    if(field==0x04000002u) return static_ratio;
    if(field==0x04000004u) return static_flag;
    __builtin_trap();
}
void cup_rt_store_static_u32(uint32_t owner,uint32_t field,uint32_t value) {
    ensure_static(owner);
    if(field==0x04000001u) static_count=value;
    else if(field==0x04000002u) static_ratio=value;
    else __builtin_trap();
}
unsigned char *cup_rt_load_static_ref(uint32_t owner,uint32_t field,uint32_t type) {
    ensure_static(owner);
    if(field!=0x04000003u || type!=0x02000002u) __builtin_trap();
    return static_item;
}
void cup_rt_store_static_ref(uint32_t owner,uint32_t field,uint32_t type,unsigned char *value) {
    ensure_static(owner);
    if(field!=0x04000003u || type!=0x02000002u || (value && value!=&fixture_item)) __builtin_trap();
    static_item=value;
}
extern uint32_t cup_aot_06000601(void);
extern void cup_aot_06000602(uint32_t);
extern float cup_aot_06000603(void);
extern void cup_aot_06000604(float);
extern unsigned char *cup_aot_06000605(void);
extern void cup_aot_06000606(unsigned char *);
extern uint32_t cup_aot_06000607(void);
static int verify_statics(void) {
    if(static_init_calls || cup_aot_06000601()!=17 || static_init_calls!=1) return 101;
    cup_aot_06000602(81);
    if(cup_aot_06000601()!=81 || cup_aot_06000603()!=1.5f) return 102;
    cup_aot_06000604(-2.25f);
    if(cup_aot_06000603()!=-2.25f || cup_aot_06000607()!=1) return 103;
    if(cup_aot_06000605()!=&fixture_item) return 104;
    cup_aot_06000606(0);
    if(cup_aot_06000605()!=0) return 105;
    cup_aot_06000606(&fixture_item);
    if(cup_aot_06000605()!=&fixture_item || static_init_calls!=1) return 106;
    return 0;
}
"""
