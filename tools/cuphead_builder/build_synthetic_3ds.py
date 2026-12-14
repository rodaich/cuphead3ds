"""Build a standalone, asset-free Nintendo 3DS CIL compiler smoke test."""
import argparse
import os
from pathlib import Path
import shutil
import struct
import subprocess
import zlib

import cuphead_arm11_aot as aot
from test_arm_object import fixture_source
from test_arm_execution import harness_source
from synthetic_scene_runtime import SCENE_RUNTIME, FIXTURE_ROWS, scene_bytes
from synthetic_scene_router import ROUTER_RUNTIME, ROUTER_FIXTURE, route_files
from native_lifecycle_fixture import callback_source, native_scene_fixture
from native_unity_api_fixture import api_fixture_source, API_RUNTIME
from native_coroutine_fixture import coroutine_source, COROUTINE_RUNTIME
from native_object_fixture import object_source, OBJECT_RUNTIME
from native_string_fixture import string_source, STRING_RUNTIME
from native_resource_fixture import resource_source, RESOURCE_RUNTIME
from native_interface_fixture import interface_source, INTERFACE_RUNTIME
from test_native_prototype_fixture import generated as prototype_source, HARNESS as PROTOTYPE_HARNESS
from test_native_lifecycle_graph_fixture import callback_source as lifecycle_callback_source, HARNESS as LIFECYCLE_HARNESS
from native_static_fixture import static_source, STATIC_RUNTIME
from synthetic_sprite_runtime import SPRITE_RUNTIME, SPRITES, sprite_bytes


def package_bytes(lhs=7, rhs=5, expected=12):
    """Build an original, synthetic little-endian data fixture."""
    payload = struct.pack("<III", lhs, rhs, expected)
    return struct.pack("<4sIII", b"SYN1", 1, len(payload), zlib.crc32(payload)) + payload


PACKAGE_READER = r"""
#include <stdint.h>
#include <stdio.h>
#include <string.h>

extern unsigned int cup_aot_06000005(unsigned int, unsigned int);

static uint32_t u32le(const unsigned char *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static uint32_t package_crc32(const unsigned char *p, size_t size) {
    uint32_t crc = 0xffffffffu;
    for (size_t i = 0; i < size; ++i) {
        crc ^= p[i];
        for (unsigned bit = 0; bit < 8; ++bit)
            crc = (crc >> 1) ^ (0xedb88320u & (0u - (crc & 1u)));
    }
    return ~crc;
}

static int verify_package(const char *path) {
    unsigned char data[28];
    FILE *file = fopen(path, "rb");
    if (!file) return 34;
    size_t length = fread(data, 1, sizeof(data), file);
    int extra = fgetc(file);
    int error = ferror(file);
    fclose(file);
    if (error || length != sizeof(data) || extra != EOF ||
        memcmp(data, "SYN1", 4) || u32le(data + 4) != 1 ||
        u32le(data + 8) != 12) return 35;
    if (package_crc32(data + 16, 12) != u32le(data + 12)) return 36;
    if (cup_aot_06000005(u32le(data + 16), u32le(data + 20)) !=
        u32le(data + 24)) return 37;
    return 0;
}
"""


MAIN = r"""
#include <3ds.h>
#include <stdio.h>

extern int run(void);

int main(void) {
    gfxInitDefault();
    consoleInit(GFX_BOTTOM, NULL);
    gfxSetDoubleBuffering(GFX_TOP, false);
    int status = run();
    if (status == 0) status = verify_package("sdmc:/synthetic-input.bin");
    if (status == 0) status = verify_scene_boot("sdmc:/synthetic-scene.bin");
    if (status == 0) status = verify_unity_api("sdmc:/synthetic-scene.bin");
    if (status == 0) status = verify_coroutines("sdmc:/synthetic-scene.bin");
    if (status == 0) status = verify_objects();
    if (status == 0) status = verify_strings();
    if (status == 0) status = verify_resources();
    if (status == 0) status = verify_interfaces();
    if (status == 0) status = verify_statics();
    if (status == 0) status = verify_router(
        "sdmc:/synthetic-route-10.bin","sdmc:/synthetic-route-20.bin",
        "sdmc:/synthetic-route-30.bin","sdmc:/synthetic-route-40.bin",
        "sdmc:/synthetic-route-never-created.bin","sdmc:/synthetic-route-fail.bin");
    u16 fb_w=0, fb_h=0;
    unsigned char *fb = gfxGetFramebuffer(GFX_TOP, GFX_LEFT, &fb_w, &fb_h);
    if (status == 0 && (!fb || fb_w != VIEW_H || fb_h != VIEW_W)) status = 65;
    if (status == 0) status = render_scene(fb, "sdmc:/synthetic-scene.bin", "sdmc:/synthetic-sprites.bin");
    if (status == 0 && scene_crc(fb, VIEW_W*VIEW_H*3) != 0x8a525514u) status = 66;
    if (status == 0) {
        gfxFlushBuffers();
        gfxSwapBuffers();
        gspWaitForVBlank();
    }
    printf("Synthetic CIL / ARM11 smoke test\n\n");
    if (status == 0) {
        static const char marker[] = "SYNTHETIC_INTERFACE_RETURN_PASS_69";
        svcOutputDebugString(marker, sizeof(marker) - 1);
        FILE *proof = fopen("sdmc:/synthetic-arm11-pass.txt", "wb");
        if (proof) {
            fputs(marker, proof);
            fclose(proof);
        }
        printf("PASS: 69 functions + interface returns and scene routing\n");
    } else {
        printf("FAIL: fixture %d\n", status);
    }
    printf("\nSTART: exit\n");
    while (aptMainLoop()) {
        hidScanInput();
        if (hidKeysDown() & KEY_START) break;
        gfxFlushBuffers();
        gfxSwapBuffers();
        gspWaitForVBlank();
    }
    gfxExit();
    return status;
}
"""


PROTOTYPE_MAIN = r"""
#include <3ds.h>
#include <stdio.h>
extern int run(void);
int main(void) {
    gfxInitDefault();
    consoleInit(GFX_BOTTOM, NULL);
    int status = run();
    printf("Synthetic typed graph factory / ARM11\n");
    if (!status) {
        static const char marker[] = "SYNTHETIC_PROTOTYPE_GRAPH_PASS";
        FILE *proof = fopen("sdmc:/synthetic-prototype-pass.txt", "wb");
        if (proof) {
            fputs(marker, proof);
            fclose(proof);
        }
        printf("PASS: resource to clone, references, rollback\n");
    } else {
        printf("FAIL: fixture %d\n", status);
    }
    while (aptMainLoop()) {
        hidScanInput();
        if (hidKeysDown() & KEY_START) break;
        gfxFlushBuffers();
        gfxSwapBuffers();
        gspWaitForVBlank();
    }
    gfxExit();
    return status;
}
"""

def build_prototype_demo(output, common, ctru, converter):
    # Independent executable: the main historical smoke fixture has its own
    # mocked object arena. This one links the actual generic graph allocator.
    native = Path(__file__).resolve().parent / "native"
    generated = output / "prototype-generated.o"
    harness = output / "prototype-harness.c"
    main_c = output / "prototype-main.c"
    elf = output / "synthetic-prototype-smoke.elf"
    app = output / "synthetic-prototype-smoke.3dsx"
    aot.compile_object(prototype_source(), generated, common)
    harness.write_text(PROTOTYPE_HARNESS, encoding="utf-8")
    main_c.write_text(PROTOTYPE_MAIN, encoding="utf-8")
    subprocess.run([*common, "-march=armv6k", "-mtune=mpcore", "-marm",
                    "-mfloat-abi=hard", "-mfpu=vfp", "-O2", "-Wall",
                    "-Wextra", "-Werror", "-D__3DS__", "-specs=3dsx.specs",
                    "-I" + str(ctru / "include"), "-I" + str(native),
                    str(main_c), str(generated), str(harness),
                    str(native / "cuphead_object_arena.c"), "-L" + str(ctru / "lib"), "-lctru", "-lm",
                    "-o", str(elf)], check=True)
    subprocess.run([converter, str(elf), str(app)], check=True)
    with app.open("rb") as f:
        if f.read(4) != b"3DSX":
            raise SystemExit("Invalid prototype 3DSX magic")
    print(f"Verified prototype 3DSX: {app} ({app.stat().st_size} bytes)")


LIFECYCLE_MAIN = r"""
#include <3ds.h>
#include <citro2d.h>
#include <stdint.h>
#include <stdio.h>

extern int run_lifecycle(void), demo_begin(void), demo_step(void), demo_active(int);
extern uint32_t demo_value(void);

int main(void) {
    gfxInitDefault();
    consoleInit(GFX_BOTTOM, NULL);
    if (!C3D_Init(C3D_DEFAULT_CMDBUF_SIZE)) { gfxExit(); return 80; }
    if (!C2D_Init(C2D_DEFAULT_MAX_OBJECTS)) {
        C3D_Fini(); gfxExit(); return 81;
    }
    C2D_Prepare();
    C3D_RenderTarget *target = C2D_CreateScreenTarget(GFX_TOP, GFX_LEFT);
    if (!target) { C2D_Fini(); C3D_Fini(); gfxExit(); return 82; }
    int status = run_lifecycle();
    if (!status && !demo_begin()) status = 83;
    uint32_t initial = demo_value();
    unsigned frames = 0;
    int shift = 0, active = 1, proof_written = 0;
    printf("Synthetic graph lifecycle + PICA200\nA: toggle activity; D-pad: move; START: exit\n");
    if (status) printf("Fixture failed: %d\n", status);
    while (aptMainLoop()) {
        hidScanInput();
        u32 down = hidKeysDown(), held = hidKeysHeld();
        if (down & KEY_START) break;
        if (!status && (down & KEY_A)) {
            active = !active;
            if (!demo_active(active)) status = 84;
        }
        if ((held & KEY_LEFT) && shift > -60) --shift;
        if ((held & KEY_RIGHT) && shift < 60) ++shift;
        if (!status && !demo_step()) status = 85;
        if (C3D_FrameBegin(C3D_FRAME_SYNCDRAW)) {
            C2D_TargetClear(target, C2D_Color32(18,25,38,255));
            C2D_SceneBegin(target);
            int first = C2D_DrawRectSolid(30.0f,40.0f,0.5f,80.0f,65.0f,
                                          C2D_Color32(255,0,255,255));
            int second = C2D_DrawRectSolid(170.0f+(float)(demo_value()%60u)+shift,
                                           120.0f,0.5f,70.0f,50.0f,
                                           C2D_Color32(0,255,0,255));
            C3D_FrameEnd(0);
            if (!first || !second) status = 86;
            else ++frames;
        }
        if (!status && !proof_written && frames >= 12 && demo_value() != initial) {
            FILE *proof = fopen("sdmc:/synthetic-lifecycle-pass.txt", "wb");
            if (proof) {
                int wrote = fputs("SYNTHETIC_LIFECYCLE_GPU_PASS\n", proof);
                if (fclose(proof) == 0 && wrote >= 0) {
                    proof_written = 1;
                    printf("PASS: compiled lifecycle ticks + GPU submissions\n");
                }
            }
        }
    }
    C2D_Fini();
    C3D_Fini();
    gfxExit();
    return status;
}
"""


def build_lifecycle_demo(output, common, ctru, converter):
    native = Path(__file__).resolve().parent / "native"
    generated = output / "lifecycle-generated.o"
    callbacks = output / "lifecycle-callbacks.o"
    harness = output / "lifecycle-harness.c"
    main_c = output / "lifecycle-main.c"
    elf = output / "synthetic-lifecycle-smoke.elf"
    app = output / "synthetic-lifecycle-smoke.3dsx"
    aot.compile_object(prototype_source(), generated, common)
    aot.compile_object(lifecycle_callback_source(), callbacks, common)
    harness.write_text(LIFECYCLE_HARNESS, encoding="utf-8")
    main_c.write_text(LIFECYCLE_MAIN, encoding="utf-8")
    subprocess.run([*common, "-march=armv6k", "-mtune=mpcore", "-marm",
                    "-mfloat-abi=hard", "-mfpu=vfp", "-O2", "-Wall",
                    "-Wextra", "-Werror", "-D__3DS__", "-specs=3dsx.specs",
                    "-I" + str(ctru / "include"), "-I" + str(native),
                    str(main_c), str(generated), str(callbacks), str(harness),
                    str(native / "cuphead_object_arena.c"),
                    str(native / "cuphead_lifecycle.c"), "-L" + str(ctru / "lib"),
                    "-lcitro2d", "-lcitro3d", "-lctru", "-lm",
                    "-o", str(elf)], check=True)
    subprocess.run([converter, str(elf), str(app)], check=True)
    with app.open("rb") as f:
        if f.read(4) != b"3DSX":
            raise SystemExit("Invalid lifecycle 3DSX magic")
    print(f"Verified lifecycle GPU 3DSX: {app} ({app.stat().st_size} bytes)")


def build(output):
    devkitpro = Path(os.environ.get("DEVKITPRO", "/opt/devkitpro"))
    devkitarm = Path(os.environ.get("DEVKITARM", str(devkitpro / "devkitARM")))
    compiler = devkitarm / "bin/arm-none-eabi-gcc"
    tools = devkitpro / "tools/bin"
    converter = shutil.which("3dsxtool") or str(tools / "3dsxtool")
    if not compiler.is_file():
        raise SystemExit("devkitARM is required")
    if not Path(converter).is_file():
        raise SystemExit("3dsxtool is required")
    ctru = devkitpro / "libctru"
    output.mkdir(parents=True, exist_ok=True)
    methods, source = fixture_source()
    generated = output / "generated.o"
    harness = output / "harness.o"
    callbacks = output / "callbacks.o"
    api = output / "api.o"
    coroutine = output / "coroutine.o"
    objects = output / "objects.o"
    strings = output / "strings.o"
    resources = output / "resources.o"
    interfaces = output / "interfaces.o"
    statics = output / "statics.o"
    main_c = output / "main.c"
    elf = output / "synthetic-smoke.elf"
    app = output / "synthetic-smoke.3dsx"
    common = [str(compiler), "-mword-relocations", "-mtp=soft"]
    aot.compile_object(source, generated, common)
    aot.compile_object(harness_source(methods), harness, common)
    aot.compile_object(callback_source(), callbacks, common)
    aot.compile_object(api_fixture_source(), api, common)
    aot.compile_object(coroutine_source(), coroutine, common)
    aot.compile_object(object_source(), objects, common)
    aot.compile_object(string_source(), strings, common)
    aot.compile_object(resource_source(), resources, common)
    aot.compile_object(interface_source(), interfaces, common)
    aot.compile_object(static_source(), statics, common)
    main_c.write_text(PACKAGE_READER + SCENE_RUNTIME + ROUTER_RUNTIME + ROUTER_FIXTURE + native_scene_fixture() + API_RUNTIME + COROUTINE_RUNTIME + OBJECT_RUNTIME + STRING_RUNTIME + RESOURCE_RUNTIME + INTERFACE_RUNTIME + STATIC_RUNTIME + SPRITE_RUNTIME + MAIN, encoding="utf-8")
    (output / "synthetic-input.bin").write_bytes(package_bytes())
    (output / "synthetic-scene.bin").write_bytes(scene_bytes(FIXTURE_ROWS))
    (output / "synthetic-sprites.bin").write_bytes(sprite_bytes(SPRITES))
    for name,data in route_files().items(): (output / name).write_bytes(data)
    subprocess.run([*common, "-march=armv6k", "-mtune=mpcore", "-marm",
                    "-mfloat-abi=hard", "-mfpu=vfp", "-O2", "-Wall",
                    "-Wextra", "-Werror", "-D__3DS__", "-specs=3dsx.specs",
                    "-I" + str(ctru / "include"), str(main_c), str(generated),
                    str(harness), str(callbacks), str(api), str(coroutine), str(objects), str(strings), str(resources), str(interfaces), str(statics), "-L" + str(ctru / "lib"), "-lctru", "-lm",
                    "-o", str(elf)], check=True)
    subprocess.run([converter, str(elf), str(app)], check=True)
    with app.open("rb") as f:
        if f.read(4) != b"3DSX":
            raise SystemExit("Invalid 3DSX magic")
    print(f"Verified 3DSX header: {app} ({app.stat().st_size} bytes)")
    build_prototype_demo(output, common, ctru, converter)
    build_lifecycle_demo(output, common, ctru, converter)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    build(cli.parse_args().output.resolve())
