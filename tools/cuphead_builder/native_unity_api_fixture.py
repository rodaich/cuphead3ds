"""Generic Unity API call lowering and bounded scene-object registry proof."""
import cuphead_arm11_aot as aot

OWNER="0x02000001"
GAME="0x01000001"

def member(symbol,sig):
    return {"kind":"metadata_token","table":"MemberRef","symbol":symbol,
            "scope_assembly":"UnityEngine.CoreModule","signature_hex":sig}

def api_fixture_source():
    rate=member("UnityEngine.Application::set_targetFrameRate","00010108")
    go=member("UnityEngine.Component::get_gameObject","20001205")
    active=member("UnityEngine.GameObject::SetActive","20010102")
    methods={}
    for token,ops in [(0x06000201,[("ldc.i4",30),("call",rate),("ldarg.0",None),
                                   ("callvirt",go),("ldc.i4.0",None),("callvirt",active),("ret",None)]),
                      (0x06000202,[("ldc.i4.m1",None),("call",rate),("ldarg.0",None),
                                   ("callvirt",go),("ldc.i4.1",None),("callvirt",active),("ret",None)])]:
        methods[token]={"type":"Generic.Component","declaring_type_token":OWNER,
                        "signature_hex":"200001","body_status":"decoded","exception_handlers":[],
                        "instructions":[{"offset":i,"opcode":op,"operand":operand}
                                          for i,(op,operand) in enumerate(ops)]}
    return aot.emit_c(methods,list(methods),ref_types={OWNER:"Generic.Component",GAME:"UnityEngine.GameObject"},
                      external_types={GAME:"UnityEngine.GameObject"},unity_registry=True)

API_RUNTIME=r"""
static Scene *api_scene;
static unsigned char api_component;
static uint32_t api_owner, api_requested_rate;
static void (*api_activity_hook)(void);
void cup_u_set_target_frame_rate(uint32_t rate) {
    // Store the request (not a promise that the display supports that rate).
    if (rate != 0xffffffffu && (rate==0 || rate>1000u)) __builtin_trap();
    api_requested_rate=rate;
}
unsigned char *cup_u_get_game_object(unsigned char *component) {
    if (!api_scene || component!=&api_component || api_owner>=api_scene->count) __builtin_trap();
    return (unsigned char *)&api_scene->objects[api_owner];
}
void cup_u_set_active(unsigned char *object, uint32_t active) {
    if (!api_scene || active>1) __builtin_trap();
    uint32_t i=0;
    for (;i<api_scene->count;++i)
        if ((unsigned char *)&api_scene->objects[i]==object) break;
    if (i==api_scene->count) __builtin_trap();
    api_scene->objects[i].local_active=active;
    for (uint32_t j=0;j<api_scene->count;++j) {
        SceneObject *o=&api_scene->objects[j];
        o->effective_active=o->local_active &&
            (o->parent==SCENE_ROOT || api_scene->objects[o->parent].effective_active);
    }
    if (api_activity_hook) api_activity_hook();
}
extern void cup_aot_06000201(unsigned char *);
extern void cup_aot_06000202(unsigned char *);
static int verify_unity_api(const char *path) {
    Scene scene={0};
    int status=scene_load(&scene,path);
    if (status) return status;
    api_scene=&scene; api_owner=0;
    cup_aot_06000201(&api_component);
    if (api_requested_rate!=30 || scene.objects[0].local_active ||
        scene.objects[0].effective_active || scene.objects[1].effective_active ||
        scene.objects[2].effective_active || scene.objects[3].effective_active) return 70;
    cup_aot_06000202(&api_component);
    if (api_requested_rate!=0xffffffffu || !scene.objects[0].local_active ||
        !scene.objects[0].effective_active || !scene.objects[1].effective_active ||
        scene.objects[2].effective_active || scene.objects[3].effective_active) return 71;
    api_scene=NULL;
    return 0;
}
"""
