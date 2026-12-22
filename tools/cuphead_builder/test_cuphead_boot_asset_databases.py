import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

from .cuphead_boot_asset_databases import emit,source
from .cuphead_player_template_native import run_private_arm11

NATIVE=Path(__file__).with_name("native")
PLATFORM=NATIVE.parent/"platform"
FIXTURE=r"""
#include "cuphead_boot_asset_databases.h"
#include "cuphead_object_arena.h"
#include "cuphead_managed_string.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_create.h"

static _Alignas(8) unsigned char arena[262144];
static unsigned char *objects[320],*previous[320];

static unsigned char *ref(const unsigned char *p)
{
    uint32_t u=(uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
    return (unsigned char *)(uintptr_t)u;
}

static int string(const unsigned char *p,const CupAuthoredPreloadString *s)
{
    uint16_t got[768];
    if (s->length>768u || !cup_rt_copy_string_units(p,got,s->length)) return 0;
    for (uint32_t i=0;i<s->length;++i)
        if (got[i]!=s->units[i]) return 0;
    return 1;
}

static int strings(unsigned char *a,const CupBootDatabaseStrings *s)
{
    uint32_t n=UINT32_MAX;
    if (!cup_rt_read_mapped_array_count(a,CUP_START_PRELOAD_NAMES,4u,0u,&n) || n!=s->count) return 0;
    for (uint32_t i=0;i<n;++i) {
        unsigned char *slot=cup_rt_array_reference_slot(a,CUP_START_PRELOAD_NAMES,i);
        if (!slot || !string(ref(slot),s->strings+i)) return 0;
    }
    return 1;
}

static int configure(unsigned char **list,const CupBootAssetDatabaseCatalog *cat)
{
    unsigned char *host=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4u);
    if (!host || !cup_u_register(host,host)) return 0;
    for (unsigned i=0;i<4;++i) {
        const CupBootAssetDbFixup *f=cat->loaders+i;
        list[f->index]=cup_rt_new(f->tag,f->payload_bytes);
        if (!list[f->index] || !cup_u_register(list[f->index],host)) return 0;
    }
    return 1;
}

int main(void)
{
    const CupBootAssetDatabaseCatalog *cat=&cup_original_boot_asset_databases;
    static CupBootAssetDatabaseBank bank;
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    const uint32_t g=cup_rt_generation(),n=cat->component_count,begin=cup_rt_allocation_checkpoint();
    if (!configure(objects,cat)) return 1;
    const CupBootAssetDbFixup *f=cat->loaders;
    const unsigned real=f[1].index;
    unsigned char *swap=objects[real];
    objects[real]=objects[f[2].index];
    if (cup_boot_asset_databases_restore(&bank,g,begin,objects,n) || bank.attempted ||
        cup_boot_asset_databases_restore(&bank,g+1,begin,objects,n) || bank.attempted)
        return 2;
    objects[real]=cup_rt_new(f[1].tag,f[1].payload_bytes); /* unregistered */
    if (!objects[real] || cup_boot_asset_databases_restore(&bank,g,begin,objects,n) || bank.attempted)
        return 22;
    unsigned char *wrong_owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4u);
    if (!wrong_owner || !cup_u_register(wrong_owner,wrong_owner) ||
        !cup_u_register(objects[real],wrong_owner) ||
        cup_boot_asset_databases_restore(&bank,g,begin,objects,n) || bank.attempted) return 23;
    objects[real]=swap;
    if (cup_boot_asset_databases_restore(&bank,g,cup_rt_allocation_checkpoint(),objects,n) ||
        bank.attempted) return 24;
    const uint32_t before=cup_rt_serialized_string_slots();
    if (!cup_boot_asset_databases_restore(&bank,g,begin,objects,n) ||
        cup_rt_serialized_string_slots()>=before ||
        cup_boot_asset_databases_restore(&bank,g,begin,objects,n)) return 3;

    for (uint32_t i=0;i<cat->count;++i) {
        const CupBootDatabaseSource *s=cat->databases+i;
        unsigned char *db=bank.objects[i];
        if (!cup_u_is_known_object(db,s->tag) || !strings(ref(db),&s->first)) return 4;
        if (s->tag==CUP_BOOT_LOCATION_DATABASE) {
            if (ref(db+4)) return 5;
            continue;
        }
        unsigned char *maps=ref(db+8);
        uint32_t count=0;
        if (!strings(ref(db+4),&s->second) ||
            !cup_rt_read_mapped_array_count(maps,CUP_BOOT_SCENE_MAPPING_ARRAY,4u,0u,&count) ||
            count!=s->scene_count || ref(db+12) || ref(db+16) || ref(db+20)) return 6;
        for (uint32_t j=0;j<count;++j) {
            const unsigned char *slot=cup_rt_array_reference_slot(maps,CUP_BOOT_SCENE_MAPPING_ARRAY,j);
            if (!slot) return 7;
            unsigned char *row=ref(slot);
            if (!cup_rt_matches_payload(row,CUP_BOOT_SCENE_MAPPING,8u) ||
                !string(ref(row),&s->scenes[j].scene) || !strings(ref(row+4),&s->scenes[j].assets)) return 7;
        }
    }

    uint32_t previous_start=cup_rt_allocation_checkpoint();
    if (!configure(previous,cat)) return 8;
    const uint32_t mark=cup_rt_allocation_checkpoint();
    if (!cup_boot_asset_databases_restore(&bank,g,previous_start,previous,n) || mark!=cup_rt_allocation_checkpoint())
        return 9;
    for (uint32_t i=0;i<4u;++i) {
        const CupBootAssetDbFixup *row=f+i;
        unsigned char *o=objects[row->index],*p=previous[row->index];
        if (o==p || ref(o)!=ref(p) || ref(o+4)!=ref(p+4) ||
            ref(o)!=(row->first==CUP_BOOT_DATABASE_NULL?0:bank.objects[row->first]) ||
            ref(o+4)!=(row->second==CUP_BOOT_DATABASE_NULL?0:bank.objects[row->second])) return 10;
    }
    if (ref(objects[f[0].index])!=ref(objects[f[1].index]+4) ||
        ref(objects[f[0].index]+4)!=ref(objects[f[2].index]+4) ||
        ref(objects[f[3].index]) || ref(objects[f[3].index]+4)) return 11;

    for (uint32_t i=0;i<cat->count;++i) {
        const CupBootDatabaseSource *s=cat->databases+i;
        if (s->tag!=CUP_BOOT_SCENE_DATABASE || !s->scene_count) continue;
        unsigned char *db=bank.objects[i],*map=0,*again=0,*a=0,*miss1=0,*miss2=0;
        const unsigned char *slot=cup_rt_array_reference_slot(ref(db+8),CUP_BOOT_SCENE_MAPPING_ARRAY,0);
        if (!slot) return 15;
        unsigned char *row=ref(slot);
        if (cup_boot_scene_asset_map(db,&map)!=CUP_BOOT_SCENE_MAP_OK || !map || ref(db+20)!=map ||
            cup_boot_scene_asset_map(db,&again)!=CUP_BOOT_SCENE_MAP_OK || map!=again ||
            cup_boot_scene_asset_names(db,ref(row),&a)!=CUP_BOOT_SCENE_MAP_OK || a!=ref(row+4))
            return 16;
        const uint16_t miss_data[]={0x2603,0xdfff};
        unsigned char *miss=cup_rt_new_serialized_string(miss_data,2u);
        uint32_t n=1;
        if (!miss || cup_boot_scene_asset_names(db,miss,&miss1)!=CUP_BOOT_SCENE_MAP_OK ||
            cup_boot_scene_asset_names(db,miss,&miss2)!=CUP_BOOT_SCENE_MAP_OK || miss1==miss2 ||
            !cup_rt_read_mapped_array_count(miss1,CUP_START_PRELOAD_NAMES,4u,0u,&n) || n)
            return 17;
        if (s->scene_count) {
            const CupAuthoredPreloadString *str=&s->scenes[0].scene;
            unsigned char *equal=cup_rt_new_serialized_string(str->units,str->length);
            if (!equal || equal==ref(row) ||
                cup_boot_scene_asset_names(db,equal,&again)!=CUP_BOOT_SCENE_MAP_OK || again!=a ||
                cup_boot_scene_asset_names(db,0,&again)!=CUP_BOOT_SCENE_MAP_NULL_KEY || again!=a)
                return 18;
        }
        if (cat->component_count==5u) {
            unsigned char *dupdb=cup_rt_new(CUP_BOOT_SCENE_DATABASE,24u);
            unsigned char *duprows=cup_rt_new_mapped_array(CUP_BOOT_SCENE_MAPPING_ARRAY,2u,4u,0u);
            unsigned char *duprow=cup_rt_new(CUP_BOOT_SCENE_MAPPING,8u);
            const CupAuthoredPreloadString *source=&s->scenes[0].scene;
            unsigned char *dupkey=cup_rt_new_serialized_string(source->units,source->length);
            if (!dupdb || !duprows || !duprow || !dupkey || dupkey==ref(row) ||
                !cup_rt_store_ref(duprow,dupkey,CUP_MANAGED_STRING_TAG) ||
                !cup_rt_store_ref(duprow+4,a,CUP_START_PRELOAD_NAMES) ||
                !cup_u_register(dupdb,dupdb) ||
                !cup_rt_store_ref(dupdb+8,duprows,CUP_BOOT_SCENE_MAPPING_ARRAY) ||
                !cup_rt_store_ref(cup_rt_array_reference_slot(duprows,CUP_BOOT_SCENE_MAPPING_ARRAY,0),
                   row,CUP_BOOT_SCENE_MAPPING) ||
                !cup_rt_store_ref(cup_rt_array_reference_slot(duprows,CUP_BOOT_SCENE_MAPPING_ARRAY,1),
                   duprow,CUP_BOOT_SCENE_MAPPING)) return 19;
            const uint32_t before_dup=cup_rt_allocation_checkpoint();
            if (cup_boot_scene_asset_map(dupdb,&again)!=CUP_BOOT_SCENE_MAP_DUPLICATE || again!=a ||
                !ref(dupdb+20) || cup_rt_allocation_checkpoint()==before_dup ||
                cup_boot_scene_asset_names(dupdb,ref(row),&again)!=CUP_BOOT_SCENE_MAP_OK || again!=a)
                return 20;
        }
    }

    /* The two arrays from separate restored scene DBs keep their actual
       references, unlike a reconstruction from this independent catalog. */
    if (cat->component_count==5u) {
        const CupBootDatabaseScene *row=cat->databases[2].scenes;
        const CupTitlePreloadCatalog title={row->scene,{
            {f[1].tag,1u,row->assets.count,row->assets.strings},
            {f[2].tag,1u,0u,0}
        }};
        unsigned char *atlas_row=ref(cup_rt_array_reference_slot(ref(bank.objects[2]+8),
                                      CUP_BOOT_SCENE_MAPPING_ARRAY,0));
        unsigned char *music_row=ref(cup_rt_array_reference_slot(ref(bank.objects[3]+8),
                                      CUP_BOOT_SCENE_MAPPING_ARRAY,0));
        unsigned char *a=ref(atlas_row+4),*m=ref(music_row+4),*out=0;
        unsigned char *key=ref(atlas_row),*slot=cup_rt_array_reference_slot(a,CUP_START_PRELOAD_NAMES,0);
        unsigned char *original=ref(slot);
        const uint32_t slots=cup_rt_serialized_string_slots();
        uint32_t ordinal=99;
        static CupTitlePreloadNames adopted;
        if (cup_title_preload_names_adopt(&adopted,&title,a,0) || adopted.attempted ||
            cup_title_preload_names_adopt(&adopted,&title,m,a) || adopted.attempted ||
            !cup_title_preload_names_adopt(&adopted,&title,a,m) ||
            cup_title_preload_names_adopt(&adopted,&title,a,m) ||
            slots!=cup_rt_serialized_string_slots() ||
            !cup_title_preload_names_lookup(&adopted,f[1].tag,key,&out) || out!=a ||
            !cup_title_preload_names_lookup(&adopted,f[2].tag,key,&out) || out!=m ||
            !cup_title_preload_names_ordinal(&adopted,f[1].tag,original,&ordinal) || ordinal)
            return 13;
        static CupTitlePreloadNames scoped;
        unsigned char *loader=objects[f[1].index],*music_loader=objects[f[2].index];
        unsigned char *not_registered=cup_rt_new(f[1].tag,f[1].payload_bytes);
        if (!not_registered ||
            cup_boot_scene_asset_loader_names(not_registered,f[1].tag,key,&out)!=CUP_BOOT_SCENE_MAP_FAULT ||
            cup_boot_scene_asset_loader_names(loader,f[2].tag,key,&out)!=CUP_BOOT_SCENE_MAP_FAULT ||
            cup_boot_scene_asset_loader_names(loader,f[1].tag,key,&out)!=CUP_BOOT_SCENE_MAP_OK || out!=a ||
            !cup_title_preload_names_bind_row(&scoped,&title,f[1].tag,key,a) ||
            cup_title_preload_names_lookup(&scoped,f[2].tag,key,&out) || out!=a ||
            !cup_title_preload_names_ordinal(&scoped,f[1].tag,original,&ordinal) || ordinal ||
            cup_boot_scene_asset_loader_names(music_loader,f[2].tag,key,&out)!=CUP_BOOT_SCENE_MAP_OK || out!=m ||
            !cup_title_preload_names_bind_row(&scoped,&title,f[2].tag,key,m) ||
            !cup_title_preload_names_lookup(&scoped,f[2].tag,key,&out) || out!=m ||
            !cup_title_preload_names_bind_row(&scoped,&title,f[1].tag,key,a))
            return 21;
        unsigned char *decoy=cup_rt_new_serialized_string(row->assets.strings[0].units,
                                                         row->assets.strings[0].length);
        if (!decoy || cup_title_preload_names_ordinal(&adopted,f[1].tag,decoy,&ordinal) ||
            !cup_rt_store_ref(slot,decoy,CUP_MANAGED_STRING_TAG) ||
            cup_title_preload_names_ordinal(&adopted,f[1].tag,original,&ordinal) ||
            cup_title_preload_names_ordinal(&adopted,f[1].tag,decoy,&ordinal) ||
            cup_title_preload_names_bind_row(&scoped,&title,f[1].tag,key,a)) return 14;
    }
    previous_start=cup_rt_allocation_checkpoint();
    if (!configure(previous,cat) || !cup_u_finalize_destroy(bank.objects[0]) ||
        cup_boot_asset_databases_restore(&bank,g,previous_start,previous,n) ||
        ref(previous[f[0].index]) || ref(previous[f[0].index]+4)) return 12;
    return 0;
}
"""

def fixture_plan():
    key=(0x74,)
    a=(0x61,)
    b=(0x62,)
    return 5,(
        (0x020003a9,(a,a),(),()),
        (0x020003a9,(b,),(),()),
        (0x020003b0,(a,),(b,),((key,(a,b)),)),
        (0x020003b0,(),(),((key,()),)),
    ),(
        (1,0x020003a1,12,0,1),(2,0x020003b2,24,2,0),
        (3,0x020003af,20,3,1),(4,0x020003b3,20,None,None),
    )


class BootAssetDatabasesTests(unittest.TestCase):
    def test_restore_preserves_authored_aliases_nulls_and_dirty_cells(self):
        cc=shutil.which("cc")
        if os.name=="nt" or not cc:
            self.skipTest("requires Unix C compiler")
        with TemporaryDirectory() as directory:
            p=Path(directory)
            c=p/"fixture.c"
            c.write_text(emit(fixture_plan())+FIXTURE,encoding="ascii")
            exe=p/"fixture"
            subprocess.run([cc,"-std=c11","-Wall","-Wextra","-Werror","-fsanitize=undefined","-no-pie",
                "-I",str(NATIVE),str(c),str(PLATFORM/"cuphead_boot_asset_databases.c"),
                *(str(NATIVE/f"cuphead_{n}.c") for n in ("managed_string","object_arena","unity_objects","title_preload_names")),
                "-o",str(exe)],check=True)
            subprocess.run([str(exe)],check=True)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM11 toolchain")
    def test_lazy_scene_database_lookup_on_arm11(self):
        run_private_arm11(emit(fixture_plan())+FIXTURE,os.environ["ARM11_CC"],extra_sources=(
            "cuphead_managed_string.c","cuphead_title_preload_names.c","../platform/cuphead_boot_asset_databases.c"))

    @unittest.skipUnless(os.getenv("ARM11_CC") and os.getenv("CUP_BOOT_ASSET_DB_DATA"),
                         "requires exact private Windows data and ARM11 toolchain")
    def test_original_serialized_databases_restore_on_arm11(self):
        compiled=source(Path(os.environ["CUP_BOOT_ASSET_DB_DATA"]))
        run_private_arm11(compiled+FIXTURE,os.environ["ARM11_CC"],extra_sources=(
            "cuphead_managed_string.c","cuphead_title_preload_names.c","../platform/cuphead_boot_asset_databases.c"))
