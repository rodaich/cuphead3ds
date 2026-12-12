"""Exact original managed Source.Init(false) slice, with an authenticated clip provider."""
from hashlib import sha256

from .cuphead_arm11_aot import class_token_at
from .cuphead_collision_layout import blob,table_name,type_name
from .cuphead_startup_prefab_source import need
from .cuphead_transform_list_proof import GAME,at,exact_body,exact_method

INIT=0x06000c86
SIG="20010102"
DIGEST="3fcf23022fc7dfb1d74c514abf203ea216bfb3d3f735fcf803d57f9c9540836a"
EDGES={3:0x04001621,4:0x2b000061,8:0x0a000167,11:0x06000b95,
       13:0x04001621,15:0x0a000167,18:0x04001621,19:0x0a000603,
       21:0x0a000167,24:0x04001621,26:0x0a0005db,29:0x04001621,
       30:0x0a000604,31:0x04001622}


def verify_body(game):
    row=game[INIT]
    need(tuple(row.get(k) for k in ("assembly","type","declaring_type_token","name","signature_hex",
                                   "is_static","is_virtual","exception_handlers","local_signature_hex"))==
         (GAME,"Source","0x020003cb","Init",SIG,False,False,[],"0701128eac") and
         sha256(bytes.fromhex("".join(i["bytes"] for i in row["instructions"]))).hexdigest()==DIGEST,
         "boot_audio_source_init_body_unverified")


def prove(md,game):
    verify_body(game)
    t=md.game.net.mdtables
    exact_body(md.game,game,0x3cb,0xc86,"Init",SIG,edges=EDGES,branches={1:12,9:12,16:32,22:32})
    label="boot_audio_source_init_provider_unverified"
    for rid,name,sig in ((0x167,"op_Inequality","000202128205128205"),
                         (0x603,"get_clip","2000128121"),(0x604,"get_volume","20000c"),
                         (0x5db,"set_ignoreListenerPause","20010102")):
        ref=at(t,"MemberRef",rid)
        need(str(ref.Name)==name and blob(ref.Signature).hex()==sig and table_name(ref.Class)=="TypeRef",label)
        m,owner,module=md.resolve_ref(t,ref.Class.row)
        if name=="op_Inequality":
            need(module=="UnityEngine.CoreModule" and owner is at(m,"TypeDef",0xc3)
                 and type_name(owner)=="UnityEngine.Object",label)
            method=exact_method(m,0xc3,0xfb1,name,"00020212830c12830c")
            need(method.Flags.mdStatic and method.Rva and not method.ImplFlags.miInternalCall,label)
            continue
        need(module=="UnityEngine.AudioModule" and type_name(owner)=="UnityEngine.AudioSource",label)
        hit=[x.row for x in owner.MethodList if str(x.row.Name)==name]
        need(len(hit)==1 and not hit[0].Flags.mdStatic and not hit[0].Rva and
             hit[0].ImplFlags.miInternalCall,label)
        linked=blob(hit[0].Signature)
        if name=="get_clip":
            token,end=class_token_at(bytes.fromhex(sig),3,allow_external=True)
            a,clip,scope=md.resolve_ref(t,at(t,"TypeRef",int(token,16)&0xffffff))
            raw,end_raw=class_token_at(linked,3)
            need(linked[:3]==bytes.fromhex("200012") and end==len(bytes.fromhex(sig)) and
                 end_raw==len(linked) and a is m and scope==module and
                 clip is at(m,"TypeDef",int(raw,16)&0xffffff) and type_name(clip)=="UnityEngine.AudioClip",label)
        else:
            need(linked.hex()==sig,label)



def prove_deferred_query(md,game):
    """Pin the exact generic GetComponent and conditional deferred call."""
    prove(md,game)
    t=md.game.net.mdtables
    label="boot_audio_source_init_deferred_scope_unverified"
    spec=at(t,"MethodSpec",0x61)
    known=at(t,"MethodSpec",0x54)
    target=at(t,"TypeDef",0x3ab)
    need(blob(spec.Instantiation).hex()=="0a01128eac" and
         table_name(spec.Method)=="MemberRef" and spec.Method.row is known.Method.row and
         type_name(target)=="DeferredAudioSource",label)
    general=spec.Method.row
    need(str(general.Name)=="GetComponent" and blob(general.Signature).hex()=="3001001e00" and
         table_name(general.Class)=="TypeRef",label)
    core,owner,scope=md.resolve_ref(t,general.Class.row)
    need(scope=="UnityEngine.CoreModule" and owner is at(core,"TypeDef",0x28)
         and type_name(owner)=="UnityEngine.Component",label)
    method=exact_method(t,0x3ab,0xb95,"Initialize","200001")
    need(not method.Flags.mdStatic and method.Rva,label)

def emit(game):
    verify_body(game)
    return r"""
#include "cuphead_boot_noise_groups.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_audio_source_state.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

typedef int (*CupSourceInitClip)(void *,uint32_t,const unsigned char *,uint32_t *);

static uint32_t source_init_word(const unsigned char *p)
{
    return p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24);
}

/* Only the false (non-deferred) argument of the exact original method.
 * A missing asset provider is a refusal, not a fake null clip.
 * The trusted synchronous provider supplies exact live Unity asset nullity.
 * A distinct entry for DeferredAudioSource.Initialize is still required. */
int cup_aot_boot_source_init_nondeferred(uint32_t g,unsigned char *row,uint32_t initialize_deferred,
    CupSourceInitClip clip_live,void *ctx)
{
    const CupBootNoiseSourceLayout *l=&noise_source_layout;
    if (!g || g!=cup_rt_generation() || initialize_deferred!=0u ||
        !cup_rt_matches_payload(row,0x020003cbu,l->bytes)) return 0;
    unsigned char *audio=(unsigned char *)(uintptr_t)source_init_word(row+l->audio);
    if (!audio) return 1;
    if (!cup_u_is_known_component(audio,CUP_NATIVE_AUDIO_SOURCE)) return 0;
    if (cup_u_equal(audio,0)) return 1;
    uint32_t has_clip=2;
    if (!clip_live || !clip_live(ctx,g,audio,&has_clip) || has_clip>1u ||
        g!=cup_rt_generation()) return 0;
    if (!has_clip) return 1;
    CupAudioSourceAuthoredScalars state;
    if (!cup_u_audio_source_set_ignore_listener_pause(audio,1u) ||
        !cup_u_read_audio_source_scalars(audio,&state)) return 0;
    for (uint32_t i=0;i<4u;++i)
        row[l->original_volume+i]=(unsigned char)(state.volume>>(8u*i));
    return 1;
}
"""



def emit_observed_true_profile(profile):
    """Replay Original Source.Init(true) only where Unity witnessed no decorator."""
    from .cuphead_startup_prefab_source import need
    label="boot_audio_source_init_live_profile_unverified"
    need(type(profile) is dict and 0<len(profile)<=48,label)
    for slot,(count,clip) in profile.items():
        need(type(slot) is int and 0<=slot<48 and count==0 and clip in (0,1),label)
    entries=",".join(f"{{ {slot}u,{clip}u }}" for slot,(_,clip) in sorted(profile.items()))
    return r"""
#define VERIFY_NATIVE_NOISE_SOURCE_INIT_TRUE 1
static const uint32_t observed_source_query[][2]={@PROFILE@};

static int observed_clip(void *opaque,uint32_t g,const unsigned char *receiver,uint32_t *out)
{
    unsigned char *const *parts=opaque;
    if (!parts || !out || g!=original_sources.generation || g!=cup_rt_generation()) return 0;
    for (uint32_t i=0;i<sizeof observed_source_query/sizeof observed_source_query[0];++i) {
        const uint32_t slot=observed_source_query[i][0];
        if (slot<NOISE_COMPONENTS && receiver==parts[slot] &&
            noise_components[slot].exact_native_tag==CUP_NATIVE_AUDIO_SOURCE) {
            *out=observed_source_query[i][1];
            return 1;
        }
    }
    return 0;
}

static int verify_observed_source_init_true(uint32_t g,unsigned char **owners,unsigned char **parts)
{
    if (!cup_u_match_registered_forest(g,owners,NOISE_OWNERS,parts,NOISE_COMPONENTS)) return 0;
    uint32_t verified=0;
    for (uint32_t i=0;i<original_sources.count;++i) {
        unsigned char *row=original_sources.rows[i],*audio=original_group_bindings.audio[i];
        if (!audio) continue; /* It is removed earlier by SoundGroup.Init. */
        uint32_t has_clip=2,was_pause=2;
        if (!cup_u_is_registered_component(audio,CUP_NATIVE_AUDIO_SOURCE) ||
            !observed_clip(parts,g,audio,&has_clip)) return 0;
        const uint32_t initial=source_init_word(row+noise_source_layout.original_volume);
        const int pause_initial=cup_u_audio_source_read_ignore_listener_pause(audio,&was_pause);
        /* Exact MethodSpec + live same-owner query inventory prove the true
           optional GetComponent branch returned null for this receiver. */
        if (!cup_aot_boot_source_init_nondeferred(g,row,0,observed_clip,parts)) return 0;
        uint32_t pause=2;
        int pause_set=cup_u_audio_source_read_ignore_listener_pause(audio,&pause);
        uint32_t volume=source_init_word(row+noise_source_layout.original_volume);
        if (has_clip) {
            CupAudioSourceAuthoredScalars state;
            if (!pause_set || pause!=1u || !cup_u_read_audio_source_scalars(audio,&state) ||
                volume!=state.volume) return 0;
        } else if (pause_initial!=pause_set || (pause_set && was_pause!=pause) || volume!=initial) return 0;
        ++verified;
    }
    return verified!=0u;
}
""".replace("@PROFILE@",entries)


def verify_nondeferred(game,source_layout,compiler):
    from .cuphead_boot_noise_manager import emit_source_storage
    from .cuphead_player_template_native import run_private_arm11
    # Only the preceding layout is shared here; full source materialization
    # requires the linked prefab and does not run inside this test.
    declared=emit_source_storage(source_layout).split("int cup_boot_noise_restore_source_rows",1)[0]
    includes='#include "cuphead_boot_noise_groups.h"\n'
    run_private_arm11(includes+declared+emit(game)+r"""
static _Alignas(8) unsigned char arena[16384];
static unsigned clip_mode,calls;
static const unsigned char *expected;
static int get_clip(void *c,uint32_t g,const unsigned char *audio,uint32_t *out)
{
    if (c || g!=cup_rt_generation() || audio!=expected) return 0;
    calls++;
    *out=clip_mode&3u;
    return (clip_mode&4u)==0u;
}
int main(void)
{
    uint32_t pause=2;
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    const uint32_t g=cup_rt_generation(),tag=0x020003cbu;
    unsigned char *row=cup_rt_new(tag,noise_source_layout.bytes);
    unsigned char *audio=cup_rt_new(CUP_NATIVE_AUDIO_SOURCE,cup_u_audio_source_scalar_payload_bytes());
    unsigned char *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    if (!row || !audio || !owner || !cup_rt_store_ref(row+noise_source_layout.audio,0,CUP_NATIVE_AUDIO_SOURCE) ||
        !cup_aot_boot_source_init_nondeferred(g,row,0,0,0) ||
        cup_aot_boot_source_init_nondeferred(g,row,1,get_clip,0) || calls) return 2;
    if (!cup_rt_store_ref(row+noise_source_layout.audio,audio,CUP_NATIVE_AUDIO_SOURCE) ||
        cup_aot_boot_source_init_nondeferred(g,row,0,get_clip,0) || calls) return 3;
    static const CupAudioSourceAuthoredScalars state={0,32,0,0x80000000u,0x3f800000u,0,0,0,0};
    if (!cup_u_register(owner,owner) || !cup_u_register(audio,owner) ||
        !cup_u_publish_audio_source_scalars(audio,&state)) return 4;
    expected=audio;
    if (cup_aot_boot_source_init_nondeferred(g,row,0,0,0)) return 5;
    clip_mode=4;
    if (cup_aot_boot_source_init_nondeferred(g,row,0,get_clip,0) || calls!=1) return 6;
    clip_mode=0;
    if (!cup_aot_boot_source_init_nondeferred(g,row,0,get_clip,0) || calls!=2 ||
        cup_u_audio_source_read_ignore_listener_pause(audio,&pause) ||
        source_init_word(row+noise_source_layout.original_volume)) return 7;
    clip_mode=1;
    if (!cup_aot_boot_source_init_nondeferred(g,row,0,get_clip,0) || calls!=3 ||
        !cup_u_audio_source_read_ignore_listener_pause(audio,&pause) || pause!=1 ||
        source_init_word(row+noise_source_layout.original_volume)!=state.volume) return 8;
    if (!cup_u_finalize_destroy(audio) || !cup_aot_boot_source_init_nondeferred(g,row,0,get_clip,0) ||
        calls!=3 || source_init_word(row+noise_source_layout.original_volume)!=state.volume ||
        !cup_rt_bind_arena(arena,sizeof arena) ||
        cup_aot_boot_source_init_nondeferred(g,row,0,get_clip,0)) return 9;
    return 0;
}
""",compiler,extra_sources=("cuphead_unity_audio_source_state.c",))
