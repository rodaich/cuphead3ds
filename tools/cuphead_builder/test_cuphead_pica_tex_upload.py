"""Test PICA upload lifecycle on a host ledger (no GPU submission)."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


NATIVE = Path(__file__).resolve().parent / "native"

# Model only the interfaces used by this adapter, not Citro3D internals.
# The separate devkitPro syntax test below never includes this stand-in.
FIXTURE = r"""
#ifndef CUP_PICA_CITRO3D_FIXTURE_INCLUDED
#define CUP_PICA_CITRO3D_FIXTURE_INCLUDED
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
typedef uint32_t u32;
typedef struct {
    void *data;
    unsigned width, height, fmt, size, minLevel, maxLevel, type;
} C3D_Tex;
enum { GPU_RGBA8 = 42, GPU_TEX_2D = 99 };
bool C3D_TexInit(C3D_Tex *, uint16_t, uint16_t, unsigned);
void C3D_TexUpload(C3D_Tex *, const void *);
void C3D_TexDelete(C3D_Tex *);
static inline unsigned C3D_TexGetType(C3D_Tex *tex) { return tex->type; }
int GSPGPU_FlushDataCache(const void *, u32);
#define R_SUCCEEDED(result) ((result) >= 0)
#endif
"""

LEDGER = r"""
#include "cuphead_pica_tex_citro3d.h"
#include <citro3d.h>
#include <assert.h>
#include <string.h>

static CupPicaTextureSlot slot;
static unsigned char pixels[8u * 16u * 4u], linear[sizeof pixels];
static bool enabled, retired, borrowable, fail_allocation, fail_flush, wrong_capacity;
static unsigned creates, uploads, flushes, frees, permits[4];
static C3D_Tex *created;

static bool gate(void *ctx, const void *handle, CupPicaTextureUse use)
{
    assert(ctx == &slot);
    assert(!cup_pica_texture_borrow(&slot));
    assert(!cup_pica_texture_retire(&slot));
    assert(!cup_pica_texture_load(&slot, cup_pica_citro3d_ops(), NULL,
                                   8, 16, pixels, sizeof pixels));  /* blocked reentry */
    ++permits[use];
    if (use == CUP_PICA_BEFORE_CREATE) {
        assert(!handle);
        return enabled;
    }
    assert(handle == created);
    return enabled && (use == CUP_PICA_BEFORE_BORROW ? borrowable : retired);
}

bool C3D_TexInit(C3D_Tex *tex, uint16_t width, uint16_t height, unsigned fmt)
{
    assert(width == 8 && height == 16 && fmt == GPU_RGBA8 && !created);
    ++creates;
    if (fail_allocation)
        return false;
    memset(tex, 0, sizeof *tex);
    tex->data = linear;
    tex->width = width;
    tex->height = height;
    tex->fmt = fmt;
    tex->size = sizeof pixels - wrong_capacity;
    tex->type = GPU_TEX_2D;
    created = tex;
    return true;
}

void C3D_TexUpload(C3D_Tex *tex, const void *p)
{
    assert(tex == created && p == pixels);
    assert(!cup_pica_texture_borrow(&slot));
    memcpy(tex->data, p, tex->size);
    ++uploads;
}

int GSPGPU_FlushDataCache(const void *p, u32 size)
{
    assert(p == linear && size == sizeof pixels && !memcmp(linear,pixels,size));
    assert(!cup_pica_texture_borrow(&slot));
    ++flushes;
    return fail_flush ? -1 : 0;
}

void C3D_TexDelete(C3D_Tex *tex)
{
    assert(tex == created && !cup_pica_texture_borrow(&slot));
    ++frees;
    created = NULL;
}

int main(void)
{
    const CupPicaTextureOps *ops = cup_pica_citro3d_ops();
    CupPicaCitro3dGate admission = { &slot, gate };
    for (size_t i=0;i<sizeof pixels;++i)
        pixels[i] = (unsigned char)(i * 43u + 7u);
    assert(!cup_pica_texture_load(&slot, ops, &admission, 8, 16, pixels, 511));
    assert(!cup_pica_texture_load(&slot, ops, &admission, 8, 12, pixels, 384));
    assert(!cup_pica_texture_load(&slot, ops, &admission, 8, 2048, pixels, 65536));
    assert(!cup_pica_texture_load(&slot, ops, &admission, 8, 16, NULL, 512));
    assert(!permits[CUP_PICA_BEFORE_CREATE]);
    assert(!cup_pica_texture_load(&slot, ops, &admission, 8, 16, pixels, 512));
    assert(permits[CUP_PICA_BEFORE_CREATE] == 1 && !creates && !frees);
    enabled = true;
    fail_allocation = true;
    assert(!cup_pica_texture_load(&slot, ops, &admission, 8, 16, pixels, 512));
    assert(creates == 1 && !uploads && !frees);
    fail_allocation = false;
    wrong_capacity = true;
    assert(!cup_pica_texture_load(&slot, ops, &admission, 8, 16, pixels, 512));
    assert(creates == 2 && !uploads && frees == 1);
    wrong_capacity = false;
    fail_flush = true;
    assert(!cup_pica_texture_load(&slot, ops, &admission, 8, 16, pixels, 512));
    assert(uploads == 1 && flushes == 1 && frees == 2);
    assert(!cup_pica_texture_borrow(&slot));
    fail_flush = false;
    borrowable = true;
    assert(cup_pica_texture_load(&slot, ops, &admission, 8, 16, pixels, 512));
    assert(cup_pica_texture_borrow(&slot) == created);
    CupPicaTextureSlot copy = slot;
    assert(!cup_pica_texture_borrow(&copy));
    assert(!cup_pica_texture_retire(&copy));
    assert(!cup_pica_texture_load(&slot, ops, &admission, 8, 16, pixels, 512));
    assert(!cup_pica_texture_retire(&slot)); /* draw pending */
    assert(cup_pica_texture_borrow(&slot) == created);
    borrowable = false;
    assert(!cup_pica_texture_borrow(&slot));
    retired = true;
    assert(cup_pica_texture_retire(&slot));
    assert(cup_pica_texture_retire(&slot)); /* idempotent */
    assert(!cup_pica_texture_borrow(&slot));
    assert(creates == 4 && uploads == 2 && flushes == 2 && frees == 3);
    return 0;
}
"""


class PicaUploadTests(unittest.TestCase):
    def test_citro3d_upload_and_retirement_ledger(self):
        cc = shutil.which("cc") or shutil.which("clang")
        if cc is None:
            self.skipTest("host C compiler unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"citro3d.h").write_text(FIXTURE)
            (root/"ledger.c").write_text(LEDGER)
            dest = root / "ledger"
            subprocess.run([cc, "-std=c11", "-Wall", "-Wextra", "-Werror", "-D__3DS__",
                            "-I", str(root), "-I", str(NATIVE), str(root/"ledger.c"),
                            str(NATIVE/"cuphead_pica_tex_upload.c"),
                            str(NATIVE/"cuphead_pica_tex_citro3d.c"), "-o", str(dest)], check=True)
            subprocess.run([str(dest)], check=True)

    def test_compile_adapter_with_devkitpro(self):
        root = os.getenv("DEVKITPRO")
        compiler = shutil.which("arm-none-eabi-gcc")
        if compiler is None and root:
            candidate = Path(root)/"devkitARM"/"bin"/"arm-none-eabi-gcc"
            compiler = str(candidate) if candidate.is_file() else None
        if not root or not compiler:
            self.skipTest("official devkitPro ARM/Citro3D toolchain unavailable")
        libctru = Path(root)/"libctru"/"include"
        if not (libctru/"citro3d.h").is_file():
            self.skipTest("official Citro3D headers unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("cuphead_pica_tex_upload.c", "cuphead_pica_tex_citro3d.c"):
                subprocess.run([compiler,"-std=gnu11","-Wall","-Wextra","-Werror","-D__3DS__",
                                "-march=armv6k","-mfloat-abi=hard","-mfpu=vfp","-isystem",str(libctru),
                                "-c",str(NATIVE/name),"-o",str(Path(tmp)/(name+".o"))],check=True)
