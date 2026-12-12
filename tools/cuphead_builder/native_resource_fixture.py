"""Independent test of the generic typed resource lookup ABI."""
import cuphead_arm11_aot as aot
from native_string_fixture import STRING

A="0x02000001"
B="0x02000002"
REFS={A:"Fixture.ResourceA",B:"Fixture.ResourceB",STRING:"System.String"}
def resource_operand(type_code):
    return {"kind":"metadata_token","table":"MethodSpec","declaring_symbol":"UnityEngine.Resources::Load",
            "scope_assembly":"UnityEngine.CoreModule","signature_hex":"1001011e000e",
            "instantiation_hex":"0a0112"+type_code}
def resource_source(bound=None,operand=None):
    methods={}
    for i,code in enumerate(("04","08"),1):
        ops=[("ldarg.0",None),("call",operand or resource_operand(code)),("ret",None)]
        methods[0x06000700+i]={"signature_hex":"000112"+code+"0e",
            "body_status":"decoded","exception_handlers":[],
            "instructions":[{"offset":j,"opcode":op,"operand":arg} for j,(op,arg) in enumerate(ops)]}
    return aot.emit_c(methods,list(methods),ref_types=REFS,external_types={STRING:"System.String"},
                    unity_registry=True,resource_types={A,B} if bound is None else bound)

RESOURCE_RUNTIME=r"""
/* Fixture-owned entries, not an implementation of a complete Unity archive. */
static unsigned char resource_a, resource_b;
static const uint16_t resource_path[]={0x73,0x61,0x6d,0x70,0x6c,0x65};
static const uint16_t resource_other[]={0x6f,0x74,0x68,0x65,0x72};
static NativeString resource_names[]={{6,resource_path},{5,resource_other},{4,resource_path}};
unsigned char *cup_rt_resource_load(uint32_t type,unsigned char *path) {
    const NativeString *s=NULL;
    for(size_t i=0;i<sizeof(resource_names)/sizeof(resource_names[0]);++i)
        if(path==(unsigned char *)&resource_names[i]) s=&resource_names[i];
    if(!s) return NULL;
    if(type==0x02000001u && s->length==6 && !memcmp(s->data,resource_path,sizeof(resource_path))) return &resource_a;
    if(type==0x02000002u && s->length==5 && !memcmp(s->data,resource_other,sizeof(resource_other))) return &resource_b;
    return NULL;
}
extern unsigned char *cup_aot_06000701(unsigned char *), *cup_aot_06000702(unsigned char *);
static int verify_resources(void) {
    unsigned char *a=(unsigned char *)&resource_names[0], *b=(unsigned char *)&resource_names[1];
    if(cup_aot_06000701(a)!=&resource_a || cup_aot_06000702(b)!=&resource_b) return 121;
    if(cup_aot_06000701(b) || cup_aot_06000702(a) ||
       cup_aot_06000701((unsigned char *)&resource_names[2]) || cup_aot_06000702(NULL)) return 122;
    return 0;
}
"""
