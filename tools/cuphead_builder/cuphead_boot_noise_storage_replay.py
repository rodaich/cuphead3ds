"""Replay authenticated Mono *storage* on ARM11, without claiming restored objects."""

import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from .cuphead_player_template_native import run_private_arm11


def storage_c(rows):
    if type(rows) is not list or not 1 <= len(rows) <= 128:
        raise ValueError("invalid_observed_list_inventory")
    data=[]
    for n,row in enumerate(rows):
        path=row["path"]
        kind=("CUP_BOOT_NOISE_SOUND_GROUP_LIST" if
              tuple(path) in (("sounds",),("bgmPlaylist",)) else "CUP_BOOT_NOISE_SOURCE_LIST")
        if kind=="CUP_BOOT_NOISE_SOURCE_LIST" and not (
            tuple(path) in (("bgmSources",),("bgmAlternates",)) or
            len(path)==3 and path[0] in ("sounds","bgmPlaylist") and path[2]=="sources"
            and type(path[1]) is int and 0<=path[1]<64
        ):
            raise ValueError("invalid_observed_list_path")
        size,cap,ver,backing,share=(row[k] for k in ("size","capacity","version_bits","backing_identity","shared_empty"))
        if not (all(type(x) is int for x in (size,cap,ver,backing)) and type(share) is bool and
                row["identity"]==n and 0<=size<=64 and size<=cap<=256 and
                0<=ver<=0xffffffff and 0<=backing<256 and (not share or cap==0)):
            raise ValueError("invalid_observed_list_words")
        data.append(f"{{ {kind}, {{{size}u,{cap}u,{ver}u,{int(share)}u}}, {backing}u }}")
    return '''
#include "cuphead_progress_ref_list.h"
#include "cuphead_object_arena.h"
static _Alignas(8) unsigned char arena[196608];
typedef struct {
    enum CupProgressRefKind kind;
    CupBootObservedListState expected;
    uint32_t backing;
} Row;
static const Row plan[]={@ROWS@};
static unsigned char *backings[256];

int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    const uint32_t generation=cup_rt_generation();
    for (uint32_t i=0;i<sizeof plan/sizeof plan[0];++i) {
        const Row *row=&plan[i];
        const uint32_t tag=row->kind==CUP_BOOT_NOISE_SOURCE_LIST ? 0x020003cbu : 0x020003cau;
        unsigned char *refs[64];
        for (uint32_t n=0;n<row->expected.size;++n) {
            // Placeholder payloads of the exact type. This replays list storage,
            // not the actual managed Source or SoundGroup contents.
            refs[n]=cup_rt_new(tag,4u);
            if (!refs[n]) return 2;
        }
        unsigned char *list=cup_boot_noise_import_list(row->kind,generation,&row->expected,refs);
        CupProgressRefListState state;
        if (!list || !cup_progress_ref_list_state(row->kind,list,&state) ||
            state.size!=row->expected.size || state.capacity!=row->expected.capacity ||
            state.version!=row->expected.version) return 3;
        if (backings[row->backing]) {
            if (backings[row->backing]!=state.items || !row->expected.use_mono_empty) return 4;
        } else {
            for (uint32_t j=0;j<256u;++j) if (backings[j]==state.items) return 5;
            backings[row->backing]=state.items;
        }
        for (uint32_t n=0;n<state.size;++n) {
            unsigned char *actual=0;
            if (!cup_progress_ref_list_get(row->kind,list,n,&actual) || actual!=refs[n]) return 6;
        }
    }
    return 0;
}
'''.replace("@ROWS@",",\n".join(data))


def verify_storage_replay(rows, compiler=None):
    if compiler is None:
        compiler=(sys.executable,"-m","ziglang","cc","-target","arm-freestanding-eabihf")
        arch="-mcpu=mpcore"
    else:
        arch="-march=armv6k"
    with TemporaryDirectory(prefix="cuphead-private-storage-cache-") as tmp:
        env=os.environ.copy()
        env.update(ZIG_GLOBAL_CACHE_DIR=str(Path(tmp)/"global"),ZIG_LOCAL_CACHE_DIR=str(Path(tmp)/"local"))
        run_private_arm11(storage_c(rows),compiler,architecture=arch,compile_env=env,
                          extra_sources=("cuphead_progress_ref_list.c",))
    print("Original boot audio storage: arm11_layout_replay=true objects_materialized=false lifecycle=false")
