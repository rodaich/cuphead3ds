"""Exact original loader BGM callbacks for the branch with no eligible track.

These bindings inspect live lists. Audio operations, save writes, and the
playlist coroutine are deliberately unavailable rather than fabricated.
"""
from hashlib import sha256
from .cuphead_collision_layout import CilMethodBody,_DnfileMethodBodyReader,blob
from .cuphead_boot_noise_group_init import prove as prove_source_enumerator
from .cuphead_playerdata_list_proof import check_member
from .cuphead_startup_prefab_source import need
from .cuphead_transform_list_proof import at,exact_method,check_opcodes

LABEL="boot_audio_bgm_route_unverified"
SPEC=(
    (0xc54,"StartBGM","7ad655f80a1c2ed0514d916ec05e1f1d80b5896c2bb6492682320885b0145a8b",
     "0702128f2c1511825d01128f2c",((18,76,76,90),)),
    (0xc56,"StopBGM","e61c3173b99780fb922ee1637d0557ac405e6926646c1ace2868b8e8a02b741c",
     "0704128f2c1511825d01128f2c128f2c1511825d01128f2c",((12,48,48,62),(74,110,110,124))),
    (0xc5f,"StartBGMPlaylist","e4ac1070f2795d668a0f10ca8f97e6a077eb8c3e95026ac455f417073f5625c7",
     "07030208129064",()),
)
EH_KEYS=("try_start","try_end","handler_start","handler_end")


def verify_archive(game):
    for rid,name,digest,locals_hex,eh in SPEC:
        a=game[0x06000000|rid]
        need(a["type"]=="AudioManagerComponent" and a["declaring_type_token"]=="0x020003c9" and
             a["name"]==name and a["signature_hex"]=="200001" and not a["is_static"] and
             a["local_signature_hex"]==locals_hex and
             sha256(bytes.fromhex("".join(i["bytes"] for i in a["instructions"]))).hexdigest()==digest and
             all(str(x["handler_type"])=="2" for x in a["exception_handlers"]) and
             tuple(tuple(x[k] for k in EH_KEYS) for x in a["exception_handlers"])==eh,LABEL)


def prove(md,game):
    verify_archive(game)
    prove_source_enumerator(md,game)
    t=md.game.net.mdtables
    for rid,name,digest,locals_hex,eh in SPEC:
        method=exact_method(t,0x3c9,rid,name,"200001")
        a=game[0x06000000|rid]
        b=CilMethodBody(_DnfileMethodBodyReader(md.game,method))
        need(not method.Flags.mdStatic and int(method.Rva)==a["rva"] and b.local_var_sig_tok is not None and
             blob(at(t,"StandAloneSig",b.local_var_sig_tok.rid).Signature).hex()==locals_hex and
             sha256(b"".join(i.get_bytes() for i in b.instructions)).hexdigest()==digest and
             all(x.is_finally() for x in b.exception_handlers) and
             tuple(tuple(getattr(x,k) for k in EH_KEYS) for x in b.exception_handlers)==eh,LABEL)
    # Group list member signatures and matching authentic signed CLR bodies.
    from .cuphead_playerdata_layout import signed_mscorlib
    _,scope=signed_mscorlib(md,at(t,"TypeRef",1),"System.Collections.Generic.List`1")
    mono=md.load(md.directory/"mscorlib.dll")
    need(mono.net.mdtables is scope,LABEL)
    for rid,name,sig,target in (
        (0x5ee,"get_Item","2001130008",0xd5c),
        (0x5ef,"get_Count","200008",0xd5b),
    ):
        check_member(t,rid,name,sig,"15120501128f28")
        row=exact_method(scope,0x10e,target,name,sig)
        code=CilMethodBody(_DnfileMethodBodyReader(mono,row))
        need(not row.Flags.mdStatic and not code.exception_handlers,LABEL)
        if target==0xd5b:
            check_opcodes(code.instructions,"ldarg.0 ldfld ret",{1:0x0a0000f7})
        else:
            # Same bounds, array and generic-element semantics as the
            # authenticated Mono List<T> used by the PlayerData binding.
            exact_item(code.instructions)


def exact_item(code):
    check_opcodes(code,
        "ldarg.1 ldarg.0 ldfld blt.un ldstr newobj throw ldarg.0 ldfld ldarg.1 ldelem ret",
        {2:0x0a0000f7,5:0x06003b1c,8:0x0a0000f2,10:0x1b00008e},{3:7})


def emit(game):
    verify_archive(game)
    return r"""
#define VERIFY_NATIVE_BGM_NO_TRACK 1
static int bgm_manager_current(const void *ctx,unsigned char *manager)
{
    if (!ctx || !manager) return 0;
    uint32_t g=*(const uint32_t *)ctx;
    unsigned char *owner=0,*transform=0;
    return g && g==cup_rt_generation() && g==original_group_bindings.generation &&
           manager==original_group_bindings.manager &&
           cup_rt_matches_payload(manager,0x020003c9u,noise_manager_fields[0]) &&
           cup_u_read_component_gameobject(manager,&owner) &&
           (transform=cup_u_get_transform(owner,CUP_NATIVE_TRANSFORM)) &&
           cup_u_scene_contains_live(g,manager,0x020003c9u,transform);
}

static int bgm_empty_source_list(unsigned char *manager,uint32_t field)
{
    const unsigned char *list=(const unsigned char *)(uintptr_t)original_word(manager+field);
    CupProgressRefListState list_state;
    return cup_progress_ref_list_state(CUP_BOOT_NOISE_SOURCE_LIST,list,&list_state) && list_state.size==0u;
}

static int bgm_no_track_music(void *ctx,unsigned char *manager)
{
    const uint32_t *m=noise_manager_fields;
    /* StopBGM (sources, then alternates), then StartBGM (sources again).
       A nonempty list needs real Stop/Play/PlayLooped and is not admitted. */
    return bgm_manager_current(ctx,manager) && bgm_empty_source_list(manager,m[2]) &&
        bgm_empty_source_list(manager,m[3]) && bgm_empty_source_list(manager,m[2]);
}

static int bgm_no_track_playlist(void *ctx,unsigned char *manager)
{
    if (!bgm_manager_current(ctx,manager)) return 0;
    unsigned char *list=(unsigned char *)(uintptr_t)original_word(manager+noise_manager_fields[5]);
    const enum CupProgressRefKind kind=CUP_BOOT_NOISE_SOUND_GROUP_LIST;
    CupProgressRefListState state;
    if (!cup_progress_ref_list_state(kind,list,&state)) return 0;
    uint32_t all_manual=1u;
    for (uint32_t i=0;i<state.size;++i) {
        unsigned char *group=0;
        if (!cup_progress_ref_list_get(kind,list,i,&group) ||
            !cup_rt_matches_payload(group,0x020003cau,noise_group_fields[0]) ||
            group[noise_group_fields[6]]>1u) return 0;
        if (!group[noise_group_fields[6]]) all_manual=0u;
    }
    /* The original returns before touching save data if every group is
       manual (including empty). An eligible track is not silently skipped. */
    return all_manual;
}
"""


def profile(authored):
    return (len(authored["bgmSources"]),len(authored["bgmAlternates"]),
            len(authored["bgmPlaylist"]),sum(not row.get("activatedManually",0) for row in authored["bgmPlaylist"]))

def emit_test(authored):
    sources,alternates,_,eligible=profile(authored)
    music=int(not (sources or alternates))
    playlist=int(not eligible)
    invoked=int((not authored["autoplayBGM"] or music) and
                (not authored["autoplayBGMPlaylist"] or playlist))
    return r"""
static int verify_no_track_bgm_callbacks(uint32_t g)
{
    CupBootAudioEvents *s=&original_audio_event_state;
    unsigned char *manager=original_group_bindings.manager;
    unsigned char *first=s->scene[0],*second=s->scene[1];
    uint32_t count=s->scene_count;
    if (bgm_no_track_music(&g,manager)!=@MUSIC@ || bgm_no_track_playlist(&g,manager)!=@PLAYLIST@ ||
        bgm_no_track_music(&g,0) || bgm_no_track_playlist(&g,0)) return 0;
    if (cup_boot_audio_finish_loader_event(s,g,bgm_no_track_music,bgm_no_track_playlist,&g)!=@INVOKED@)
        return 0;
    return @INVOKED@ ? (!s->scene_count && !s->scene[0] && !s->scene[1]) :
        (s->scene_count==count && s->scene[0]==first && s->scene[1]==second);
}
""".replace("@MUSIC@",str(music)).replace("@PLAYLIST@",str(playlist)).replace("@INVOKED@",str(invoked))
