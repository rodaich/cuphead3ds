"""Scoped original SetChannels lowering over authenticated Unity mixer routes.

Private authored PPtrs become one-based handles within this forest only. This
does not start playback or bind a 3DS mixer service.
"""
from hashlib import sha256

from .cuphead_boot_audio_mixer_resource import GROUP_NAMES
from .cuphead_collision_layout import CilMethodBody, _DnfileMethodBodyReader, blob, table_name, type_name
from .cuphead_prefab_sprite_links import identity
from .cuphead_stage_audio_links import GROUP_CLASSES
from .cuphead_startup_prefab_source import need
from .cuphead_transform_list_proof import at, exact_body, exact_method


# Raw method bodies, authored instance signatures and finally offsets.
CALLS=(
    (0x3c9,0xc71,"SetChannels","200001",
     "34f81bdfad159e902661de904a65a8683382d9f4aa386b700b356e701991aa44",
     "070c128f34128095128095128095128095118ee0128f2c1511825d01128f2c128f281511825d01128f28128f281511825d01128f28",
     ((100,167,167,181),(194,233,233,247),(260,299,299,313))),
    (0x3ca,0xc74,"SetMixerGroup","200101128095",
     "cee578560e3d5825c5061cf53d1413fcdf8ff7992ada7a71d74afdfdc14423e5",
     "0702128f2c1511825d01128f2c",((12,93,93,107),)),
)
GETTERS=((0xc9e,4,"get_bgm"),(0xc9f,5,"get_levelBgm"),
         (0xca1,7,"get_sfx"),(0xca2,8,"get_levelSfx"),
         (0xca8,14,"get_noiseConstant"),(0xca9,15,"get_noiseShortterm"))


def prove(md,game):
    from .cuphead_playerdata_list_proof import check_member
    t=md.game.net.mdtables
    label="boot_audio_channel_metadata_unverified"
    for owner,rid,name,sig,digest,locals_sig,handlers in CALLS:
        method=exact_method(t,owner,rid,name,sig)
        body=CilMethodBody(_DnfileMethodBodyReader(md.game,method))
        archived=game[0x06000000|rid]
        need(not method.Flags.mdStatic and int(method.Rva)==archived["rva"] and
             archived["local_signature_hex"]==locals_sig and body.local_var_sig_tok is not None and
             blob(at(t,"StandAloneSig",body.local_var_sig_tok.rid).Signature).hex()==locals_sig and
             sha256(b"".join(i.get_bytes() for i in body.instructions)).hexdigest()==digest and
             sha256(bytes.fromhex("".join(i["bytes"] for i in archived["instructions"]))).hexdigest()==digest and
             all(e.is_finally() for e in body.exception_handlers) and
             tuple((e.try_start,e.try_end,e.handler_start,e.handler_end) for e in body.exception_handlers)==handlers,
             label)
    for rid,field,name in GETTERS:
        exact_body(md.game,game,0x3cd,rid,name,"2000128095","ldarg.0 ldfld ret",{1:0x0400162a+field})
    for rid,name,sig,closed in (
        (0x5e4,"GetEnumerator","20001511825d011300","15120501128f28"),
        (0x5e5,"get_Current","20001300","1511825d01128f28"),
        (0x5e7,"MoveNext","200002","1511825d01128f28"),
    ):
        check_member(t,rid,name,sig,closed)
    need(blob(at(t,"TypeSpec",457).Signature).hex()=="1511825d01128f28",label)
    for rid,name,sig in (
        (0x600,"get_outputAudioMixerGroup","2000128095"),
        (0x601,"set_outputAudioMixerGroup","200101128095"),
        (0x167,"op_Inequality","000202128205128205"),
    ):
        m=at(t,"MemberRef",rid)
        need(str(m.Name)==name and blob(m.Signature).hex()==sig and table_name(m.Class)=="TypeRef",label)
        tables,linked,scope=md.resolve_ref(t,m.Class.row)
        expected=("UnityEngine.Object","UnityEngine.CoreModule") if rid==0x167 else (
                  "UnityEngine.AudioSource","UnityEngine.AudioModule")
        group_rid=0x20   # AudioMixerGroup TypeDef in linked AudioModule
        if rid==0x167:
            linked_sig="00020212830c12830c"
            need(linked is at(tables,"TypeDef",0xc3),label)
        else:
            need(type_name(at(tables,"TypeDef",group_rid))=="UnityEngine.Audio.AudioMixerGroup",label)
            linked_sig=sig.replace("128095","128080")
        need((type_name(linked),scope)==expected and
             sum(str(x.row.Name)==name and blob(x.row.Signature).hex()==linked_sig and
                 bool(x.row.Flags.mdStatic)==(rid==0x167) for x in linked.MethodList)==1,label)


def routes(group_refs,source_rows,leaf,manager):
    """Independent expected write order from authored lists and exact identities."""
    label="boot_audio_channel_plan_unverified"
    need(len(group_refs)==len(GROUP_NAMES) and len(source_rows)<=128,label)
    ids={}
    def handle(key):
        need(isinstance(key,(list,tuple)) and len(key)==3 and key[2] in GROUP_CLASSES,label)
        k=identity(key,key[2])
        return ids.setdefault(k,len(ids)+1)
    dests=tuple(handle(k) if k is not None else 0 for k in group_refs)
    initial={}
    sizes=[sum(len(c) for c in leaf["kinds"][:i]) for i in range(len(leaf["kinds"]))]
    expected_slots=[sizes[i]+j for i,owner in enumerate(leaf["kinds"]) for j,k in enumerate(owner)
                    if k=="AudioSource"]
    need([row["slot"] for row in source_rows]==expected_slots,label)
    for row in source_rows:
        slot=row["slot"]
        mix=row["mixer"]
        s= mix["status"]
        k= mix["identity"]
        if s=="explicit_null" and k is None:
            initial[slot]=0
        else:
            need(s in ("resolved_local","resolved_external"),label)
            initial[slot]=handle(k)
    channel=manager["channel"]
    need(type(channel) is int and -(1<<31)<=channel<(1<<31),label)
    bgm,sfx=(dests[5],dests[8]) if channel==1 else (dests[4],dests[7])
    current=initial.copy()
    writes=[]
    def foreach(rows,dest,guard):
        for r in rows:
            slot=r["audio_slot"]
            if slot is None and guard:
                continue
            need(slot in current,label)
            if not current[slot]:
                writes.append((slot,dest))
                current[slot]=dest
    foreach(manager["bgmSources"],bgm,False)
    for name,dest in (("sounds",sfx),("bgmPlaylist",bgm)):
        for g in manager[name]:
            foreach(g["sources"],dest,True)
    return dests,tuple(initial.items()),tuple(current.items()),tuple(writes)


def emit(group_refs,source_rows,leaf,manager):
    dests,initial,final,writes=routes(group_refs,source_rows,leaf,manager)
    code=r"""
#define VERIFY_NATIVE_NOISE_SET_CHANNELS 1
typedef struct { uint32_t slot,mixer; } NoiseMixerRoute;
static const uint32_t noise_group_routes[]={@DEST@};
static const NoiseMixerRoute noise_initial_routes[]={@INIT@};
static const NoiseMixerRoute noise_final_routes[]={@FINAL@};
static const NoiseMixerRoute noise_expected_writes[]={@WRITES@{0,0}};
static NoiseMixerRoute current_routes[NOISE_AUDIO_COUNT];
static uint32_t mixer_write_count;
static unsigned char *mixer_ref(uint32_t word) { return (unsigned char *)(uintptr_t)word; }

static int source_mixer_route(uint32_t g,unsigned char *row,unsigned char **parts,uint32_t dest,int guard)
{
    if (g!=cup_rt_generation() ||
        !cup_rt_matches_payload(row,0x020003cbu,noise_source_layout.bytes)) return 0;
    unsigned char *target=mixer_ref(original_word(row+noise_source_layout.audio));
    if (target && !cup_u_is_known_component(target,CUP_NATIVE_AUDIO_SOURCE)) return 0;
    if (guard && cup_u_equal(target,0)) return 1;
    if (!target || cup_u_equal(target,0)) return 0;
    for (uint32_t i=0;i<NOISE_AUDIO_COUNT;++i) {
        NoiseMixerRoute *route=current_routes+i;
        if (target!=parts[route->slot]) continue;
        if (route->mixer) return 1;
        if (mixer_write_count>=@COUNT@ ||
            noise_expected_writes[mixer_write_count].slot!=route->slot ||
            noise_expected_writes[mixer_write_count].mixer!=dest) return 0;
        ++mixer_write_count;
        route->mixer=dest;
        return 1;
    }
    return 0;
}

static int foreach_mixer_route(uint32_t g,unsigned char *list,unsigned char **parts,
                               uint32_t dest,int groups,int guard)
{
    const enum CupProgressRefKind kind=groups ? CUP_BOOT_NOISE_SOUND_GROUP_LIST : CUP_BOOT_NOISE_SOURCE_LIST;
    CupProgressRefListState before,now;
    if (!cup_progress_ref_list_state(kind,list,&before)) return 0;
    for (uint32_t i=0;;++i) {
        /* Mono validates the captured version at each MoveNext, including EOF.
         * These exact body paths cannot change list sizes; failure refuses the
         * slice instead of pretending to propagate arbitrary CLR exceptions. */
        if (g!=cup_rt_generation() || !cup_progress_ref_list_state(kind,list,&now) ||
            now.version!=before.version || now.items!=before.items || now.size!=before.size) return 0;
        if (i==now.size) return 1;
        unsigned char *row=0;
        if (!cup_progress_ref_list_get(kind,list,i,&row)) return 0;
        if (groups) {
            const uint32_t *f=noise_group_fields;
            if (!cup_rt_matches_payload(row,0x020003cau,f[0])) return 0;
            unsigned char *sources=mixer_ref(original_word(row+f[1]));
            if (!foreach_mixer_route(g,sources,parts,dest,0,1)) return 0;
        } else if (!source_mixer_route(g,row,parts,dest,guard)) return 0;
    }
}

static int verify_observed_set_channels(uint32_t g,unsigned char **parts)
{
    const uint32_t *m=noise_manager_fields;
    unsigned char *manager=original_group_bindings.manager;
    if (g!=cup_rt_generation() || original_group_bindings.generation!=g ||
        !cup_rt_matches_payload(manager,0x020003c9u,m[0]) ||
        sizeof(noise_initial_routes)/sizeof(*noise_initial_routes)!=NOISE_AUDIO_COUNT ||
        sizeof(noise_final_routes)/sizeof(*noise_final_routes)!=NOISE_AUDIO_COUNT) return 0;
    mixer_write_count=0;
    for (uint32_t i=0;i<NOISE_AUDIO_COUNT;++i) {
        if (noise_initial_routes[i].slot!=noise_audio_slots[i]) return 0;
        current_routes[i]=noise_initial_routes[i];
    }
    const uint32_t channel=original_word(manager+m[1]);
    if (channel!=@CHANNEL@) return 0;
    const uint32_t bgm=noise_group_routes[channel==1u ? 5u:4u];
    const uint32_t sfx=noise_group_routes[channel==1u ? 8u:7u];
    /* The two noise-group getters on the default path are verified simple
     * field reads into unused locals; they have no side effects. */
    if (!foreach_mixer_route(g,mixer_ref(original_word(manager+m[2])),parts,bgm,0,0) ||
        !foreach_mixer_route(g,mixer_ref(original_word(manager+m[4])),parts,sfx,1,1) ||
        !foreach_mixer_route(g,mixer_ref(original_word(manager+m[5])),parts,bgm,1,1) ||
        mixer_write_count!=@COUNT@) return 0;
    for (uint32_t i=0;i<NOISE_AUDIO_COUNT;++i)
        if (current_routes[i].slot!=noise_final_routes[i].slot ||
            current_routes[i].mixer!=noise_final_routes[i].mixer) return 0;
    return 1;
}
"""
    def pairs(rows):
        return "".join("{"+str(a)+"u,"+str(b)+"u}," for a,b in rows)
    # Avoid unsigned-zero diagnostics from GCC in the original no-write path.
    code=code.replace("mixer_write_count>=@COUNT@",
                      "mixer_write_count==@COUNT@")
    for mark,value in (("@DEST@",",".join(str(n)+"u" for n in dests)),("@INIT@",pairs(initial)),
                       ("@FINAL@",pairs(final)),("@WRITES@",pairs(writes)),
                       ("@COUNT@",str(len(writes))+"u"),("@CHANNEL@",str(manager["channel"]&0xffffffff)+"u")):
        code=code.replace(mark,value)
    return code
