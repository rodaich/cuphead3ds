"""Synthetic instance callbacks lowered by the generic CIL compiler."""
import cuphead_arm11_aot as aot
from synthetic_scene_runtime import SCENE_FIXTURE

OWNER="Generic.Lifecycle"
TYPE="0x02000001"
FIELD={"kind":"metadata_token","table":"Field","rid":1,
       "symbol":OWNER+"::state","declaring_type_token":TYPE}
BINDINGS={"0x04000001":{"owner":OWNER,"owner_token":TYPE,"symbol":OWNER+"::state",
                       "signature_hex":"0609","offset":0,"object_size":4}}
TOKENS=[0x06000100+i for i in range(1,7)]

def callback_source():
    methods={}
    for token,delta in zip(TOKENS,range(1,7)):
        ops=[("ldarg.0",None),("ldarg.0",None),("ldfld",FIELD),
             ("ldc.i4",delta),("add",None),("stfld",FIELD),("ret",None)]
        methods[token]={"type":OWNER,"name":"Callback","declaring_type_token":TYPE,
                        "signature_hex":"200001","body_status":"decoded","exception_handlers":[],
                        "instructions":[{"offset":i,"opcode":op,"operand":operand}
                                          for i,(op,operand) in enumerate(ops)]}
    return aot.emit_c(methods,TOKENS,fields=BINDINGS,ref_types={TYPE:OWNER})

def native_scene_fixture():
    declarations="\n".join("extern void "+aot.export_name(t)+"(unsigned char *);" for t in TOKENS)
    dispatch="switch (delta) {\n"+"\n".join(
        f"case {i}: {aot.export_name(t)}((unsigned char *)state); break;"
        for i,t in enumerate(TOKENS,1))+"\ndefault: return 1;\n}"
    return SCENE_FIXTURE.replace("extern unsigned int cup_aot_06000005(unsigned int, unsigned int);",declarations).replace(
        "*state = cup_aot_06000005(*state, delta);",dispatch)
