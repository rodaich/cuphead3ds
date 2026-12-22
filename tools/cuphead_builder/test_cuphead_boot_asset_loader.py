import os
import unittest

from .cuphead_boot_asset_loader import source
from .cuphead_player_template_native import run_private_arm11

FIXTURE = r"""
#include "cuphead_boot_asset_loader.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

static _Alignas(8) unsigned char arena[4096];

int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    uint32_t g=cup_rt_generation();
    unsigned char *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    unsigned char *music=cup_rt_new(CUP_BOOT_MUSIC_LOADER,20);
    unsigned char *second=cup_rt_new(CUP_BOOT_MUSIC_LOADER,20);
    unsigned char *atlas=cup_rt_new(CUP_BOOT_ATLAS_LOADER,24);
    unsigned char *texture=cup_rt_new(CUP_BOOT_TEXTURE_LOADER,20);
    unsigned char *out=texture;
    if (!owner || !music || !second || !atlas || !texture ||
        !cup_u_register(owner,owner) || !cup_u_register(music,owner) ||
        !cup_u_register(atlas,owner) || !cup_u_register(texture,owner))
        return 2;
    if (cup_aot_boot_music_loader_current(0,&out) || out!=texture ||
        !cup_aot_boot_asset_loader_current(g,CUP_BOOT_MUSIC_LOADER,&out) || out ||
        cup_aot_boot_asset_loader_awake(g,owner)!=CUP_BOOT_LOADER_FAULT ||
        cup_aot_boot_asset_loader_awake(g,second)!=CUP_BOOT_LOADER_FAULT ||
        cup_aot_boot_asset_loader_awake(g+1,music)!=CUP_BOOT_LOADER_FAULT) return 3;

    if (cup_aot_boot_asset_loader_awake(g,music)!=CUP_BOOT_LOADER_PUBLISHED ||
        cup_aot_boot_asset_loader_awake(g,texture)!=CUP_BOOT_LOADER_PUBLISHED ||
        cup_aot_boot_asset_loader_awake(g,atlas)!=CUP_BOOT_LOADER_PUBLISHED ||
        !cup_u_register(second,owner) ||
        cup_aot_boot_asset_loader_awake(g,second)!=CUP_BOOT_LOADER_DUPLICATE_THROW ||
        !cup_aot_boot_music_loader_current(0,&out) || out!=music ||
        !cup_aot_boot_asset_loader_current(g,CUP_BOOT_ATLAS_LOADER,&out) || out!=atlas ||
        !cup_aot_boot_asset_loader_current(g,CUP_BOOT_TEXTURE_LOADER,&out) || out!=texture) return 4;

    if (!cup_u_finalize_destroy(music) ||
        !cup_aot_boot_asset_loader_current(g,CUP_BOOT_MUSIC_LOADER,&out) || out!=music ||
        cup_aot_boot_music_loader_current(0,&out) || out!=music ||
        cup_aot_boot_asset_loader_awake(g,second)!=CUP_BOOT_LOADER_PUBLISHED ||
        !cup_aot_boot_music_loader_current(0,&out) || out!=second) return 5;

    if (!cup_rt_unbind_arena(arena,g) || !cup_rt_bind_arena(arena,sizeof arena)) return 6;
    uint32_t next=cup_rt_generation();
    if (next==g || cup_aot_boot_asset_loader_current(g,CUP_BOOT_MUSIC_LOADER,&out) || out!=second ||
        !cup_aot_boot_asset_loader_current(next,CUP_BOOT_MUSIC_LOADER,&out) || out ||
        !cup_aot_boot_asset_loader_current(next,CUP_BOOT_ATLAS_LOADER,&out) || out ||
        !cup_aot_boot_asset_loader_current(next,CUP_BOOT_TEXTURE_LOADER,&out) || out) return 7;
    return 0;
}
"""


class BootAssetLoaderTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv("ARM11_CC") and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                         "requires ARM11 toolchain and exact private original DLL")
    def test_original_closed_loader_awake_and_destroyed_reference_on_arm11(self):
        unit=source(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"])
        run_private_arm11(unit+FIXTURE,os.environ["ARM11_CC"])
