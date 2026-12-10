"""Execute the untouched original collider setup with real native property stores.

Fixture pose/activation boundaries only observe calls and publish supplied
snapshots. They do not implement Unity TRS, physics or script callbacks.
"""
import json
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

try:
    from . import cuphead_arm11_aot as aot
    from . import test_cuphead_fixed_time as arm
    from .test_cuphead_bounds_positions import original_expected_bits
    from .test_cuphead_level_activation import (
        GAME, CORE, CLR, REFS, EXT, VALUES, PROBE_NAMES, BOUND_OFFSETS, legacy_call_scope)
except ImportError:
    import cuphead_arm11_aot as aot
    import test_cuphead_fixed_time as arm
    from test_cuphead_bounds_positions import original_expected_bits
    from test_cuphead_level_activation import (
        GAME, CORE, CLR, REFS, EXT, VALUES, PROBE_NAMES, BOUND_OFFSETS, legacy_call_scope)

NATIVE = Path(__file__).resolve().with_name("native")


def private_bounds(path):
    """Read original ground-only boot flags without printing private data."""
    item = json.loads(path.read_text())
    if not (isinstance(item,dict) and set(item) == {"scene","script","extents_in_original_field_order",
                                                    "boot_enabled_in_original_side_order"}
            and item["scene"] == "level12" and item["script"] == "Assembly-CSharp::VeggiesLevel"):
        raise ValueError("unexpected private level12 bounds fixture schema")
    extents, flags = item["extents_in_original_field_order"], item["boot_enabled_in_original_side_order"]
    if not (isinstance(extents,list) and len(extents) == 4
            and all(type(v) is int and -(1<<31) < v < 1<<31 for v in extents)
            and -extents[0] < extents[1] and -extents[3] < extents[2]
            and isinstance(flags,list) and all(type(v) is bool for v in flags)
            and flags == [False,False,False,True]):
        raise ValueError("private level12 fixture does not establish valid original ground-only Bounds")
    return extents, flags


def units_c(name, text):
    units = text.encode("utf-16-le")
    numbers = [int.from_bytes(units[i:i+2],"little") for i in range(0,len(units),2)]
    # The final zero merely makes an empty literal a valid C object.
    return f"static const uint16_t {name}[] = {{" + ",".join(map(str,[*numbers,0])) + "};"


FIXTURE_MAIN = r"""
#include <stdint.h>
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_create.h"
#include "cuphead_managed_string.h"
#include "cuphead_unity_layers.h"
#include "cuphead_unity_physics_state.h"
#include "cuphead_bounds_slots.h"
#include "expected.h"
#define CHECK(p) do {if (!(p)) return __LINE__;} while (0)
#define T CUP_NATIVE_TRANSFORM
#define BOUNDS 0x02000494u
#define LEVEL 0x02000491u
#define INTERN(v) cup_rt_intern_string(v, sizeof(v)/sizeof((v)[0])-1)
static _Alignas(8) unsigned char arena[8192];
static unsigned char *parents, *anchor, *root_owner, *transforms[4], *owners[4];
static unsigned root_phase, constructing;
/* Explicit fixture pose; the separate original graph audit proves authored
   identity, not the live pose of a Windows Unity runtime. */
static const CupTransformPoseWords fixture_identity = {
    {0,0,0}, {0,0,0,0x3f800000u}, {0x3f800000u,0x3f800000u,0x3f800000u}
};
#if CREATE_MODE
extern unsigned char *__real_cup_u_create_named_gameobject(const unsigned char *);
unsigned char *__wrap_cup_u_create_named_gameobject(const unsigned char *name) {
    unsigned char *owner=__real_cup_u_create_named_gameobject(name);
    if (owner && constructing && !root_owner) {
        root_owner=owner;
        if (!cup_u_publish_gameobject_active_self(root_owner,1) ||
            !cup_u_publish_complete_world_pose(cup_u_get_transform(root_owner,T),&fixture_identity)) return 0;
    }
    return owner;
}
#endif
static unsigned side, reset_phase[4], did_euler[4], did_parent[4], wrote_position[4], n_activation;
extern unsigned char *cup_aot_060012cc(unsigned char *,uint32_t);
extern void cup_aot_060012cb(unsigned char *);

static int all_equal(const uint32_t xyz[3], uint32_t word) {
    return xyz[0]==word && xyz[1]==word && xyz[2]==word;
}
int cup_u_set_transform_local_position(unsigned char *tr,const uint32_t v[3]) {
    if (CREATE_MODE && constructing && tr==parents) {
        if (root_phase!=0 || !all_equal(v,0)) return 0;
        ++root_phase;
        CupTransformPoseWords local;
        return cup_u_read_verified_local_pose(tr,&local) && all_equal(local.position,0);
    }
    if (side>3 || transforms[side] || !cup_u_transform_is_plain(tr) || !all_equal(v,0)) return 0;
    transforms[side]=tr;
    reset_phase[side]=1;
    /* Labelled fixture: the newly created root has an observed zero snapshot.
       Publishing it in the fixture is not a general local/world conversion. */
    return cup_u_publish_transform_world_position(tr,T,v);
}
int cup_u_set_transform_local_euler_angles(unsigned char *tr,const uint32_t v[3]) {
    if (CREATE_MODE && constructing && tr==parents) {
        if (root_phase!=1 || !all_equal(v,0)) return 0;
        ++root_phase;
        return 1;
    }
    if (tr!=transforms[side] || reset_phase[side]!=1 || !all_equal(v,0)) return 0;
    reset_phase[side]=2;
    return 1;
}
int cup_u_set_transform_local_scale(unsigned char *tr,const uint32_t v[3]) {
    if (CREATE_MODE && constructing && tr==parents) {
        if (root_phase!=2 || !all_equal(v,0x3f800000u)) return 0;
        ++root_phase;
        return 1;
    }
    if (tr!=transforms[side] || reset_phase[side]!=2 || !all_equal(v,0x3f800000u)) return 0;
    reset_phase[side]=3;
    return 1;
}
int cup_u_read_transform_euler_angles(const unsigned char *tr,uint32_t out[3]) {
    if (tr!=transforms[side] || reset_phase[side]!=3 || did_parent[side]) return 0;
    out[0]=out[1]=out[2]=0;
    return 1;
}
int cup_u_set_transform_euler_angles(unsigned char *tr,const uint32_t v[3]) {
    static const uint32_t z[] = {0x42b40000u,0xc2b40000u,0u,0x43340000u}; /* Original 90,-90,0,180. */
    if (tr!=transforms[side] || reset_phase[side]!=3 || v[0] || v[1] || v[2]!=z[side] || did_euler[side]) return 0;
    did_euler[side]=1;
    return 1;
}
int cup_u_set_transform_parent_world(unsigned char *child,unsigned char *parent,uint32_t keep_world) {
    uint32_t before[3];
    if (CREATE_MODE && constructing && !parents) {
        if (!root_owner || child!=cup_u_get_transform(root_owner,T) || parent!=anchor || keep_world!=1u) return 0;
        if (!cup_u_reparent_leaf_into_identity(child,parent)) return 0;
        parents=child;
        return 1;
    }
    if (child!=transforms[side] || parent!=parents || keep_world!=1u || !did_euler[side] || did_parent[side]
        || !cup_u_read_transform_world_position(child,T,before) || !all_equal(before,0)) return 0;
    did_parent[side]=1;
    /* Explicit fixture-only published relation for subsequent native queries.
       No authored Unity parent TRS or callbacks are claimed here. */
    return cup_u_publish_transform_parent(child,parent,T);
}
int cup_u_set_transform_position(unsigned char *tr,const uint32_t v[3]) {
    for (unsigned dst=0;dst<4;++dst) if (transforms[dst]==tr) {
        if (!did_parent[dst]) {
            if (dst!=side || reset_phase[dst]!=3 || !all_equal(v,0)) return 0;
        } else if (v[0]!=expected_xy[dst][0] || v[1]!=expected_xy[dst][1] || v[2]) {
            return 0;
        }
        ++wrote_position[dst];
        return cup_u_publish_transform_world_position(tr,T,v);
    }
    return 0;
}
int cup_u_set_gameobject_active_world(unsigned char *owner,uint32_t active) {
    if (!did_parent[side] || owners[side] || active!=enabled[side] || !wrote_position[side]
        || cup_u_get_transform(owner,T)!=transforms[side]) return 0;
    owners[side]=owner;
    ++n_activation;
    /* Labelled observations only, not a production activation callback. */
    int result=cup_u_publish_gameobject_active_self(owner,active);
    if (CREATE_MODE && result) ++side;
    return result;
}
static int box_type(uint32_t n) {return n==CUP_NATIVE_BOX_COLLIDER_2D;}
static int rigidbody_type(uint32_t n) {return n==CUP_NATIVE_RIGIDBODY_2D;}

int main(void) {
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
#if ORIGINAL_REGISTRY
    extern int cup_install_publish_tagmanager(void);
    CHECK(cup_install_publish_tagmanager());
    const unsigned char *tags[] = { TAGS };
#else
    const unsigned char *layer_names[32];
    for (unsigned i=0;i<32;++i) layer_names[i]=0;
    layer_names[7]=INTERN(layer_walls); layer_names[14]=INTERN(layer_ceiling); layer_names[21]=INTERN(layer_ground);
    CHECK(cup_u_publish_layer_names(layer_names));
    const unsigned char *tags[] = { TAGS };
    const unsigned char *unique[4]; uint32_t unique_n=0;
    for (unsigned i=0;i<4;++i) {
        unsigned seen=0;
        CHECK(tags[i]);
        for (unsigned j=0;j<unique_n;++j) if (unique[j]==tags[i]) seen=1;
        if (!seen) unique[unique_n++]=tags[i];
    }
    CHECK(cup_u_publish_project_tags(unique,unique_n));
#endif
    const unsigned char *names[] = { NAMES };
    unsigned char *container=cup_u_create_named_gameobject(INTERN(container_name));
    anchor=cup_u_get_transform(container,T);
    CHECK(container && anchor && cup_u_publish_gameobject_active_self(container,1));
    if (CREATE_MODE) CHECK(cup_u_publish_complete_world_pose(anchor,&fixture_identity));
    if (!CREATE_MODE) parents=anchor;
    unsigned char *level=cup_rt_new(LEVEL,20), *bounds=cup_rt_new(BOUNDS,24), *dict=cup_rt_new_bounds_slots();
    CHECK(level && bounds && dict && cup_rt_store_ref(level+4,parents,T) && cup_rt_store_ref(level+8,bounds,BOUNDS)
          && cup_rt_store_ref(bounds+20,dict,CUP_BOUNDS_SLOTS_TAG));
    uint32_t *words=(uint32_t *)bounds;
    for (unsigned i=0;i<4;++i) words[i]=extents[i];
    bounds[18]=enabled[0]; bounds[19]=enabled[1]; bounds[16]=enabled[2]; bounds[17]=enabled[3];
    if (CREATE_MODE) {
        CHECK(cup_u_register(level,container));
        uint32_t *layout=(uint32_t *)level;
        layout[4]=1u;      /* Original early-return playerMode branch. */
        cup_aot_060012cb(level);
        CHECK(!parents && !root_owner && !layout[1] && !n_activation);
        layout[4]=0u;
        constructing=1;
        cup_aot_060012cb(level);
        constructing=0;
        CHECK(root_owner && parents && root_phase==3 && side==4 && level[12]==1);
        CHECK(layout[0]==(uint32_t)(uintptr_t)anchor && layout[1]==(uint32_t)(uintptr_t)parents);
        unsigned char *actual=0;
        CHECK(cup_u_read_transform_parent(parents,T,&actual) && actual==anchor);
        const unsigned char *root_name=0;
        CHECK(cup_u_read_named_gameobject(root_owner,&root_name) && root_name==INTERN(original_container_name));
    }
    CupOwnedBoundaryBox boundaries[4];
    uint32_t layer_witness[4];
    for (side=first_side;side<4;++side) {
        if (!CREATE_MODE) {
            unsigned char *returned=cup_aot_060012cc(level,side);
            CHECK(returned==transforms[side] && returned);
        }
        CHECK(transforms[side] && owners[side]);
        const unsigned char *s=0;
        unsigned char *box=0, *parent=0;
        uint32_t bit=99, layer=99, world[3];
        CupBoxCollider2DState collider;
        CupRigidbody2DState body;

        CHECK(cup_u_read_named_gameobject(owners[side],&s) && s==names[side]);
        CHECK(cup_u_read_gameobject_tag(owners[side],&s) && s==tags[side]);
        CHECK(cup_u_read_gameobject_layer(owners[side],&layer) && layer==expected_layers[side]);
        CHECK(cup_u_read_gameobject_active_self(owners[side],&bit) && bit==enabled[side]);
        CHECK(cup_u_read_transform_owner_active_in_hierarchy(transforms[side],T,&bit) && bit==enabled[side]);
        CHECK(cup_u_read_transform_parent(transforms[side],T,&parent) && parent==parents);
        CHECK(cup_rt_bounds_slots_get(dict,side,&box) && box && box==cup_u_get_component(owners[side],box_type));
        CHECK(cup_u_read_box_collider_state(box,&collider) && collider.is_trigger==1u
              && collider.size_xy[0]==0x461c4000u && collider.size_xy[1]==0x43c80000u);
        unsigned char *rigid=cup_u_get_component(owners[side],rigidbody_type);
        CHECK(cup_u_read_rigidbody_state(rigid,&body)
              && !body.gravity_scale && !body.drag && !body.angular_drag && body.is_kinematic==1u);
        uint32_t eligible=99;
        CHECK(!cup_u_filter_owned_boundary_box(box,rigid,transforms[side],1u<<layer,query_triggers,&eligible)
              && eligible==99);
        /* Explicit engine-flag fixture, not a claim about Unity constructor defaults. */
        CHECK(cup_u_publish_box_collider_enabled(box,1) && cup_u_publish_rigidbody_simulated(rigid,1));
        CHECK(cup_u_filter_owned_boundary_box(box,rigid,transforms[side],1u<<layer,query_triggers,&eligible)
              && eligible==(enabled[side] && query_triggers));
        boundaries[side].box=box;
        boundaries[side].body=rigid;
        boundaries[side].transform=transforms[side];
        layer_witness[side]=layer;
        CHECK(cup_u_read_transform_world_position(transforms[side],T,world)
              && world[0]==expected_xy[side][0] && world[1]==expected_xy[side][1] && world[2]==0);
    }
    for (unsigned i=0;i<first_side;++i) {
        uint32_t present=99;
        CHECK(cup_rt_bounds_slots_contains(dict,i,&present) && !present);
    }
    if (first_side==3) {
        /* The ground-only fixture has one explicitly complete boundary domain.
           Eligible ground still needs a geometric cast. Never synthesize a hit. */
        uint32_t empty=99u, mask=1u<<layer_witness[3];
        CHECK(!cup_u_confirm_empty_boundary_cast(boundaries+3,1,mask,1u<<1,query_triggers,&empty) && empty==99u);
        CHECK(cup_u_confirm_empty_boundary_cast(boundaries+3,1,mask,mask,query_triggers,&empty));
        CHECK(empty==!query_triggers);
    } else {
        /* Fixture-only complete set: the left and right layers share one mask.
           One valid candidate prevents claiming a definite miss for the layer. */
        uint32_t empty=99u, mask=1u<<layer_witness[0];
        CHECK(cup_u_confirm_empty_boundary_cast(boundaries,4,mask,mask,query_triggers,&empty));
        CHECK(empty==!(query_triggers && (enabled[0] || enabled[1])));
    }
    CHECK(n_activation==4-first_side);
    for (unsigned i=first_side;i<4;++i) CHECK(wrote_position[i]==5-i);
    return 0;
}
"""


class FullColliderFixtureTests(unittest.TestCase):
    def test_rejects_unproven_private_bounds_shape(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"bad.json"
            path.write_text(json.dumps(dict(scene="level12",script="Assembly-CSharp::VeggiesLevel",
                extents_in_original_field_order=[2,4,1,3],boot_enabled_in_original_side_order=[0,0,0,1])))
            with self.assertRaisesRegex(ValueError,"ground-only"):
                private_bounds(path)

    def test_whole_setup_native_properties_arm11(self):
        audit, cc = os.getenv("CUPHEAD_PRIVATE_AUDIT"), os.getenv("ARM11_CC")
        if not audit or not cc:
            self.skipTest("set CUPHEAD_PRIVATE_AUDIT and ARM11_CC")
        folder = Path(audit)
        log = folder/"CUPHEAD-MANAGED-METHODS.jsonl"
        canonical = log.is_file()
        if not canonical:
            log = folder/"methods.jsonl"
        methods = aot.read_methods(log,GAME)
        core = aot.read_methods(log,CORE)
        type_path = folder/("CUPHEAD-MANAGED-TYPE-INDEX.json" if canonical else "types.json")
        idx = json.loads(type_path.read_text())
        enums = aot.enums_from_type_index(idx,GAME)
        legacy = not canonical and "type_references" not in idx
        if legacy:
            legacy_call_scope(methods[t] for t in (aot.SETUP_COLLIDER,0x06000a18,0x06000a1a,0x06001312))
        original = methods[aot.SETUP_COLLIDER]
        create = methods[aot.SETUP_COLLIDER-1]
        sites = aot.setup_layer_sites(original)
        def literal(index):
            ins = original["instructions"][index]
            self.assertEqual(ins["opcode"],"ldstr")
            self.assertEqual(ins["operand"]["kind"],"string")
            return ins["operand"]["value"]
        names, tags = zip(*[(literal(site-6),literal(site-4)) for site,_ in sites.values()])
        core_index = {"classes":[dict(row,layout_kind=row.get("layout_kind","sequential")) if legacy else row
                      for row in idx["classes"] if row["assembly"]==CORE and row["full_name"] in
                      ("UnityEngine.Vector2","UnityEngine.Vector3","UnityEngine.Rect")]}
        transform = aot.audit_transform_reset_constants(core_index,core)
        names_by_enum = PROBE_NAMES
        original_dll = os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY")
        if original_dll:
            if not canonical or "type_references" not in idx:
                raise ValueError("raw whole-collider fixture requires fresh canonical audit")
            raw_path = Path(original_dll)
            names_by_enum = aot.prove_setup_layer_names(raw_path,original)
            aot.prove_setup_bounds_add(raw_path,original)
            aot.prove_setup_activation(raw_path,original)
            aot.audit_gameobject_activation(idx,core)
            aot.audit_transform_parent_property(idx,core)
            aot.audit_nullable_float(idx,aot.read_methods(log,CLR))
            aot.check_prefixes({"0x02000491":"0x020009c8","0x020009c8":"0x0200035c"},idx,GAME,
                               {**REFS,"0x020009c8":"AbstractPausableComponent","0x0200035c":"AbstractMonoBehaviour"})

        fields = {}
        for owner,offs,size in (("Level",{"collidersRoot":4,"bounds":8,"playerMode":16},20),("Bounds",BOUND_OFFSETS,24),
                               ("AbstractMonoBehaviour",{"_transform":0,"_transformCached":12},20)):
            row = next(c for c in idx["classes"] if c["assembly"]==GAME and c["full_name"]==owner)
            for name,offset in offs.items():
                meta = next(f for f in row["field_metadata"] if f["name"]==name)
                fields[meta["metadata_token"]] = dict(owner=owner,owner_token=row["metadata_token"],symbol=owner+"::"+name,
                                                     offset=offset,object_size=size,signature_hex=meta["signature_hex"])
        instance_types = {**REFS,"0x020009c8":"AbstractPausableComponent","0x0200035c":"AbstractMonoBehaviour"}
        prefixes = {"0x02000491":"0x020009c8","0x020009c8":"0x0200035c"}
        source = aot.emit_c(methods,[aot.SETUP_COLLIDER,aot.SETUP_COLLIDER-1],fields=fields,enum32=enums,
                            ref_types=instance_types,external_types=EXT,base_prefixes=prefixes,arena_ref_writes=True,
                            value_types=VALUES,vector2_math=TAG_VECTOR2,unity_registry=True,managed_strings=True,
                            nullable_float=True,transform_helpers=transform,transform_parent_property=True,
                            level_bounds_insert=True,bounds_positions=True,level_world_activation=True,
                            setup_layer_names=names_by_enum)
        datasets = [([2,4,1,3],[True,False,True,False],0,False),
                    ([2,4,1,3],[True,False,True,False],0,True)]
        real = os.getenv("CUPHEAD_VEGGIES_BOUNDS_JSON")
        if real:
            extents, enabled = private_bounds(Path(real))
            datasets.append((extents,enabled,3,False))
        tag_source, original_ground_layer, original_query_triggers = None, None, None
        if real and original_dll:
            try:
                from .cuphead_physics_settings import read_settings_roots
                from .cuphead_tagmanager_boot import emit_tagmanager_initializer
            except ImportError:
                from cuphead_physics_settings import read_settings_roots
                from cuphead_tagmanager_boot import emit_tagmanager_initializer
            physics, tag_tree = read_settings_roots(Path(original_dll).parent.parent)
            original_query_triggers = physics.get("m_QueriesHitTriggers")
            self.assertIs(type(original_query_triggers), bool)
            tag_source = emit_tagmanager_initializer(tag_tree)
            original_ground_layer = tag_tree["layers"].index(names_by_enum[20])
            self.assertEqual(original_ground_layer, 20, "original player ground mask must match TagManager")
        with tempfile.TemporaryDirectory() as temp:
            work, compiler = Path(temp), shlex.split(cc)
            aot.compile_object(source,work/"game.o",compiler)
            aot.compile_object(aot.core_rect_source(core,core_index),work/"rect.o",compiler)
            (work/"test.ld").write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            code = FIXTURE_MAIN.replace("TAGS",",".join(f"INTERN(tag{i})" for i in range(4)))
            code = code.replace("NAMES",",".join(f"INTERN(name{i})" for i in range(4)))
            (work/"main.c").write_text(code)
            creation_literals = [i["operand"]["value"] for i in create["instructions"] if i["opcode"]=="ldstr"]
            self.assertEqual(len(creation_literals),1)
            for extents,enabled,first,create_mode in datasets:
                expected = original_expected_bits(extents)
                original_registry = tag_source is not None and first == 3
                if original_registry:
                    (work/"tagmanager.c").write_text(tag_source, encoding="ascii")
                expected_layer_indices = [0, 0, 0, original_ground_layer] if original_registry else [7, 7, 14, 21]
                lines = ["static const uint32_t extents[4] = {" + ",".join(str(v & 0xffffffff)+"u" for v in extents) + "};",
                         "static const uint32_t enabled[4] = {" + ",".join(str(int(v)) for v in enabled) + "};",
                         "static const uint32_t expected_xy[4][2] = {" +
                         ",".join("{"+",".join(f"0x{w:08x}u" for w in xy)+"}" for xy in expected) + "};",
                         f"static const unsigned first_side={first};",
                         f"static const uint32_t query_triggers={int(original_query_triggers) if original_registry else 1}u;",
                         "static const uint32_t expected_layers[4] = {" +
                         ",".join(f"{i}u" for i in expected_layer_indices)+"};",
                         units_c("container_name","FixtureRoot"), units_c("original_container_name",creation_literals[0])]
                lines += [units_c(f"name{i}",s) for i,s in enumerate(names)]
                lines += [units_c(f"tag{i}",s) for i,s in enumerate(tags)]
                lines += [units_c(k,names_by_enum[n]) for n,k in zip((18,19,20),("layer_walls","layer_ceiling","layer_ground"))]
                (work/"expected.h").write_text("\n".join(lines))
                compiled = subprocess.run([*compiler,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                                "-fno-sanitize=all","-nostdlib","-O2",f"-I{NATIVE}",f"-Wl,-e,main,-T,{work/'test.ld'}",
                                f"-DCREATE_MODE={int(create_mode)}", f"-DORIGINAL_REGISTRY={int(original_registry)}",
                                *([str(work/"tagmanager.c")] if original_registry else []),
                                *(["-Wl,--wrap=cup_u_create_named_gameobject"] if create_mode else []),
                                str(work/"game.o"),str(work/"rect.o"),str(work/"main.c"),
                                *[str(NATIVE/n) for n in ("cuphead_object_arena.c","cuphead_unity_objects.c",
                                  "cuphead_unity_create.c","cuphead_managed_string.c","cuphead_unity_layers.c",
                                  "cuphead_bounds_slots.c","cuphead_unity_physics_state.c")],"-o",str(work/"test.elf")],capture_output=True)
                self.assertEqual(compiled.returncode, 0, "private whole-collider ARM11 fixture compilation failed")
                arm.FixedTimeTests.run_elf(self,work/"test.elf",instruction_budget=2_000_000)


TAG_VECTOR2 = "0x0100000b"
