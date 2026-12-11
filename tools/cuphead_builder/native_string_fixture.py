"""Synthetic, token-indexed UTF-16 literals for the generic native runtime."""
import cuphead_arm11_aot as aot
STRING="0x01000001"

def literal(rid):
    return {"kind":"metadata_token","table":"UserString","rid":rid}

def string_source():
    methods={}
    for token,sig,ops in [
        (0x06000501,"00000e",[("ldstr",literal(1)),("ret",None)]),
        (0x06000502,"000002",[("ldstr",literal(1)),("ldstr",literal(2)),("ceq",None),("ret",None)]),
        (0x06000503,"000002",[("ldstr",literal(1)),("ldstr",literal(3)),("ceq",None),("ret",None)]),
    ]:
        methods[token]={"signature_hex":sig,"body_status":"decoded","exception_handlers":[],
                        "instructions":[{"offset":i,"opcode":op,"operand":arg} for i,(op,arg) in enumerate(ops)]}
    return aot.emit_c(methods,list(methods),ref_types={STRING:"System.String"},external_types={STRING:"System.String"})

STRING_RUNTIME=r"""
#include <stdint.h>
#include <string.h>
typedef struct { uint32_t length; const uint16_t *data; } NativeString;
typedef struct { uint32_t token; NativeString *value; } NativeStringEntry;
static const uint16_t str_a[]={0x41,0x0000,0xd83d,0xde80};
static const uint16_t str_b[]={0x42};
static NativeString values[]={{4,str_a},{1,str_b}};
/* Multiple metadata tokens may refer to one interned UTF-16 value. */
static NativeStringEntry strings[]={{0x70000001u,&values[0]},
    {0x70000002u,&values[0]},{0x70000003u,&values[1]}};
unsigned char *cup_rt_get_string(uint32_t token) {
    if ((token>>24)!=0x70u) return NULL;
    for (uint32_t i=0;i<sizeof(strings)/sizeof(strings[0]);++i)
        if(strings[i].token==token) return (unsigned char *)strings[i].value;
    return NULL;
}
extern unsigned char *cup_aot_06000501(void);
extern uint32_t cup_aot_06000502(void),cup_aot_06000503(void);
static int verify_strings(void) {
    NativeString *value=(NativeString *)cup_aot_06000501();
    if (!value || value->length!=4 || memcmp(value->data,str_a,sizeof(str_a))) return 96;
    if (!cup_aot_06000502() || cup_aot_06000503()) return 97;
    if (cup_rt_get_string(0x70000004u) || cup_rt_get_string(0x06000001u)) return 98;
    return 0;
}
"""
