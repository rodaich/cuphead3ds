import os
import unittest

from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11

from tools.cuphead_builder import cuphead_stage_forest_binding as b
from tools.cuphead_builder.cuphead_prefab_binding import PrefabBindingError
from tools.cuphead_builder.cuphead_stage_world_plan import build_plan, WorldPlanError
from tools.cuphead_builder.test_cuphead_stage_world_plan import fixture


def sample():
    g=fixture()
    src=next(row for row in g["objects"] if row["path_id"]==1)
    src["status"]="script_generated"
    src["references"] += [
        {"field":"/m_Script","file_id":1,"path_id":30,"target_type":"MonoScript",
         "target_file":"resources.assets","status":"resolved_external"},
        {"field":"/linked","file_id":0,"path_id":64,"target_type":"Transform","status":"resolved_local"},
        {"field":"/blank","file_id":0,"path_id":0,"status":"null"},
    ]
    sha="f"*64
    m={"assembly":"Assembly-CSharp.dll","assembly_sha256":sha,"class":"Authored",
       "namespace":"Game","abi":"cuphead-arm32-source-component-v1","typedef_token":0x02001234,
       "inherits_verified_engine_monobehaviour":True,"instance_payload_bytes":8}
    options={"mono_scripts":{("resources.assets",30):("Assembly-CSharp","Game","Authored")},
             "managed_capabilities":(m,),"assembly_sha256":sha,
             "engine_sizes":{"GameObject":4,"Transform":4,"RectTransform":4},
             "reference_contracts":((0x02001234,"/linked",0,0x02fffffe),
                                    (0x02001234,"/blank",4,0x02fffffe))}
    return g,src,options


class StageForestBindingTests(unittest.TestCase):
    def test_maps_cross_root_and_null_to_atomic_forest_abi(self):
        g,_,o=sample()
        x=b.bind_forest(g,**o)
        self.assertEqual(x.roots,2)
        self.assertEqual([r[1] for r in x.owners], [0xffffffff,0,0,0xffffffff])
        self.assertEqual([r[3] for r in x.owners], [1,2,1,1])
        self.assertEqual(x.member_paths, (20,22,21,23,61,1,63,62,64))
        self.assertEqual(x.components[1], (0,0x02001234,8))
        self.assertEqual(x.fixups,((5,0,8),(5,1,0xffffffff)))
        self.assertEqual(x.slots,((0x02001234,8,0,0x02fffffe),(0x02001234,8,4,0x02fffffe)))
        self.assertNotIn("resources.assets",repr(x))

    def test_refuses_namespace_alias_derived_tag_and_undecoded_field(self):
        for cause, change in (
            ("unverified_script_metadata", lambda s,o:s["references"][-3].update(target_file="other.assets")),
            ("unverified_script_payload", lambda s,o:s.update(status="script_header")),
            ("incompatible_reference_target",lambda s,o:s["references"][-2].update(path_id=23,target_type="GameObject")),
            ("bad_serialized_reference",lambda s,o:s["references"][-1].update(file_id=False)),
        ):
            g,s,o=sample()
            change(s,o)
            with self.subTest(cause=cause),self.assertRaisesRegex(WorldPlanError,cause):
                b.bind_forest(g,**o)
        g,s,o=sample()
        o["managed_capabilities"][0]["assembly_sha256"]="0"*64
        with self.assertRaisesRegex(PrefabBindingError,"bad_managed_registry"):
            b.bind_forest(g,**o)

    @unittest.skipUnless(os.environ.get("ARM11_CC"),"set ARM11_CC")
    def test_source_bound_rows_execute_native_scene_forest_transaction(self):
        g,_,o=sample()
        batch=b.bind_forest(g,**o)
        def c(v):
            if isinstance(v,tuple):
                return "{"+",".join(c(x) for x in v)+"}"
            return str(v)+"u"
        run_private_arm11(r"""
#include "cuphead_prefab_materialize.h"
#include "cuphead_object_arena.h"
static _Alignas(8) unsigned char arena[8192];
static const CupPrefabOwnerSpec owners[] = @owners@;
static const CupPrefabComponentSpec components[] = @components@;
static const CupPrefabReferenceSlot slots[] = @slots@;
static const CupPrefabReferenceFixup fixups[] = @fixups@;
static uint32_t load(const unsigned char *p) {
    return (uint32_t)p[0] | (uint32_t)p[1]<<8 | (uint32_t)p[2]<<16 | (uint32_t)p[3]<<24;
}
int main(void) {
    unsigned char *roots[4],*parts[5];
    if (!cup_rt_bind_arena(arena,sizeof arena) ||
        !cup_u_materialize_scene_forest(cup_rt_generation(),owners,4,components,5,2,
                                        slots,2,fixups,2,0,0,0,0,roots,parts)) return 1;
    if (cup_rt_typeof(parts[1])!=0x02001234u ||
        load(parts[1])!=(uintptr_t)parts[4] || load(parts[1]+4)!=0) return 2;
    return 0;
}
""".replace("@owners@",c(batch.owners)).replace("@components@",c(batch.components))
   .replace("@slots@",c(batch.slots)).replace("@fixups@",c(batch.fixups)),
            os.environ["ARM11_CC"],
            extra_sources=("cuphead_prefab_materialize.c","cuphead_prefab_reference_boot.c"))

    def test_transform_failure_labels_are_distinct(self):
        for issue,change in (
            ("transform_typetree_unverified",lambda s:s.update(status="typetree_error")),
            ("authored_root_order_missing",lambda s:s["fields"].pop("m_RootOrder")),
            ("authored_root_order_not_int32",lambda s:s["fields"].update(m_RootOrder=False)),
        ):
            g=fixture()
            change(next(r for r in g["objects"] if r["path_id"]==61))
            with self.subTest(issue=issue),self.assertRaisesRegex(WorldPlanError,issue):
                build_plan(g)
