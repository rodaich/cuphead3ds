"""Test-only SDK integration using the production platform entry, no game data.

This CLI is deliberately separate from startup-link: it cannot produce a
validated original build and does not consume private inputs.
"""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from . import cuphead_arm11_runtime_link as core
from . import cuphead_original_startup_link as startup

FIXTURE=r"""
#include <3ds.h>
#include <citro2d.h>
#include <stdint.h>
#include <stdio.h>
#include "cuphead_original_startup_3ds.h"
#include "cuphead_object_arena.h"
#include "cuphead_first_awake.h"

_Alignas(8) static unsigned char arena[1024];
static C3D_RenderTarget *target;
static unsigned frames, loads, changed, proof;
static uint32_t first_generation;

int cup_original_startup_open(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena) ||
        !cup_u_first_awake_request_frame_rate(60)) return 0;
    first_generation=cup_rt_generation();
    gfxInitDefault();
    consoleInit(GFX_BOTTOM,NULL);
    if (!C3D_Init(C3D_DEFAULT_CMDBUF_SIZE)) { gfxExit(); return 0; }
    if (!C2D_Init(C2D_DEFAULT_MAX_OBJECTS)) {
        C3D_Fini(); gfxExit(); return 0;
    }
    C2D_Prepare();
    target=C2D_CreateScreenTarget(GFX_TOP,GFX_LEFT);
    if (!target) { C2D_Fini(); C3D_Fini(); gfxExit(); return 0; }
    puts("SDK platform loop integration test");
    return 1;
}

int cup_original_startup_tick(const Cup3dsHidSample *sample) {
    if (!sample || sample->frame!=frames+1 || loads!=frames ||
        sample->generation!=cup_rt_generation()) return CUP_STARTUP_FRAME_ERROR;
    ++frames;
    if (frames>12) {
        if (sample->generation==first_generation) return CUP_STARTUP_FRAME_ERROR;
        changed=1;
    }
    if (sample->down&KEY_START) return CUP_STARTUP_FRAME_EXIT;
    if (!C3D_FrameBegin(C3D_FRAME_SYNCDRAW)) return CUP_STARTUP_FRAME_ERROR;
    C2D_TargetClear(target,C2D_Color32(18,25,38,255));
    C2D_SceneBegin(target);
    int a=C2D_DrawRectSolid(30,40,0.5f,80,65,C2D_Color32(255,0,255,255));
    int b=C2D_DrawRectSolid(170+(float)(frames%50),120,0.5f,70,50,
                            C2D_Color32(0,255,0,255));
    C3D_FrameEnd(0);
    return a&&b ? CUP_STARTUP_FRAME_CONTINUE : CUP_STARTUP_FRAME_ERROR;
}

int cup_original_loader_step(void) {
    if (loads+1!=frames) return 0;
    ++loads;
    if (loads==12 && (!cup_rt_bind_arena(arena,sizeof arena) ||
                      !cup_u_first_awake_request_frame_rate(60))) return 0;
    if (loads>=24 && changed && !proof) {
        FILE *f=fopen("sdmc:/sdk-platform-pass.txt","wb");
        if (f) {
            int wrote=fputs("SDK_PLATFORM_LOOP_PASS\n",f);
            if (fclose(f)==0 && wrote>=0) {
                proof=1; puts("PASS: HID, loader, generation, GPU");
            }
        }
    }
    return 1;
}

void cup_original_startup_close(void) {
    C2D_Fini(); C3D_Fini(); gfxExit();
}
"""

def build(output):
    sdk=Path(os.environ.get("DEVKITPRO","/opt/devkitpro"))
    cc=sdk/"devkitARM/bin/arm-none-eabi-gcc"
    nm=sdk/"devkitARM/bin/arm-none-eabi-nm"
    ctru=sdk/"libctru"
    portlibs=sdk/"portlibs/3ds"
    conv=sdk/"tools/bin/3dsxtool"
    arch=(*core.FLAGS,"-mtp=soft")
    output.mkdir(parents=True,exist_ok=True)
    env={**os.environ,"DEVKITPRO":str(sdk),"DEVKITARM":str(sdk/"devkitARM")}
    with tempfile.TemporaryDirectory() as d:
        tmp=Path(d)
        runtime=tmp/"runtime.o"
        counts=core.build((str(cc),"-mtp=soft","-mword-relocations"),(str(nm),),runtime)
        print("Portable core units/private/system:",counts,flush=True)
        units=startup.compile_sdk_units(cc,arch,ctru,portlibs,tmp,env,diagnostic=True)
        fixture=tmp/"fixture.c"
        fixture.write_text(FIXTURE,encoding="utf-8")
        obj=tmp/"fixture.o"
        subprocess.run([cc,*arch,"-std=gnu11","-O2","-Wall","-Wextra","-Werror",
                        "-D__3DS__","-mword-relocations","-ffunction-sections","-fdata-sections",
                        "-I"+str(core.NATIVE),"-I"+str(startup.PLATFORM),
                        "-isystem",ctru/"include","-isystem",portlibs/"include",
                        "-c",fixture,"-o",obj],check=True,env=env)
        elf=tmp/"sdk-platform-test.elf"
        image=output/"sdk-platform-test.3dsx"
        subprocess.run([cc,*arch,"-specs=3dsx.specs","-Wl,--gc-sections",
                        *units,runtime,obj,"-L"+str(portlibs/"lib"),"-L"+str(ctru/"lib"),
                        "-Wl,--start-group","-lcitro2d","-lcitro3d","-lctru","-lm",
                        "-Wl,--end-group","-o",elf],check=True,env=env)
        subprocess.run([conv,elf,image],check=True,env=env)
        with image.open("rb") as f:
            if f.read(4)!=b"3DSX": raise ValueError("invalid SDK integration test image")
        print(f"SDK integration test 3DSX: {image.stat().st_size} bytes")

if __name__=="__main__":
    build(Path(sys.argv[1]))
