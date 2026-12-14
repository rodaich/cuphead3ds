"""Independent interface-return ABI test; no app-specific code or assets."""
import cuphead_arm11_aot as aot
A="0x02000001"
B="0x02000002"
I="0x02000003"
REFS={A:"Example.Implementation",B:"Example.Unrelated",I:"Example.Interface"}
def interface_source(bindings=None, wrong=False):
    methods={}
    for i,sig,ops in [
        (1,"0001120c1204",[("ldarg.0",None),("ret",None)]),
        (2,"0000120c",[("ldnull",None),("ret",None)]),
    ]:
        if wrong and i==1: sig="0001120c1208"
        methods[0x06000800+i]={"signature_hex":sig,"body_status":"decoded","exception_handlers":[],
            "instructions":[{"offset":j,"opcode":op,"operand":arg} for j,(op,arg) in enumerate(ops)]}
    return aot.emit_c(methods,list(methods),ref_types=REFS,
                      interface_returns={(A,I)} if bindings is None else bindings)

INTERFACE_RUNTIME=r"""
extern unsigned char *cup_aot_06000801(unsigned char *);
extern unsigned char *cup_aot_06000802(void);
static int verify_interfaces(void) {
    unsigned char value=42;
    if(cup_aot_06000801(&value)!=&value || cup_aot_06000801(NULL)!=NULL ||
       cup_aot_06000802()!=NULL) return 123;
    return 0;
}
"""
