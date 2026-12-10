"""Compile the exact original SetSprites and its property accessors to ARM11."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

try:
    from . import cuphead_arm11_aot as aot
    from . import test_cuphead_fixed_time as arm
    from . import cuphead_level_player_sprite_links_proof as p
except ImportError:
    import cuphead_arm11_aot as aot
    import test_cuphead_fixed_time as arm
    import cuphead_level_player_sprite_links_proof as p


class PlayerSpriteAotTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv("CUPHEAD_LOCAL_ARCHIVE") or os.getenv("CUPHEAD_PRIVATE_AUDIT"),
                         "requires authorized original audit")
    def test_complete_original_setsprites_preserves_activation_and_instance_sites(self):
        local=os.getenv("CUPHEAD_LOCAL_ARCHIVE")
        path=Path(local)/"methods.jsonl" if local else Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        raw=aot.read_methods(path,p.GAME)
        methods={k:dict(raw[k]) for k in (p.SET_SPRITES,p.RENDERER_GET,p.RENDERER_SET)}
        methods[0x060012c4]={} # only an enrolled proof anchor, not a test root
        slots=((0x4437,"cuphead","061249"),(0x4438,"mugman","061249"),(0x4439,"chalice","061249"),
               (0x4452,"<spriteRenderer>k__BackingField","061241"),(0x445b,"tempMaterial","06124d"))
        # Fixture offsets test emission, not a replacement for the raw prefab layout.
        fields={f"0x0400{rid:04x}":dict(owner="LevelPlayerAnimationController",
            owner_token="0x02000a11",signature_hex=sig,offset=4*i,object_size=20,
            symbol="LevelPlayerAnimationController::"+name) for i,(rid,name,sig) in enumerate(slots)}
        b=dict(caller=p.SET_SPRITES,set_active_member=p.SET_ACTIVE,set_active_sites=p.FOCUS,
            set_active_icall=p.CORE_SET_ACTIVE,component_spec=p.COMPONENT_SPEC,component_sites=p.QUERIES,
            component_wrapper=p.CORE_QUERY,component_icall=p.CORE_QUERY_ICALL,sprite_renderer_type=0x01000010,
            renderer_get=p.RENDERER_GET,renderer_set=p.RENDERER_SET,renderer_field=p.RENDERER_FIELD,
            get_material_site=p.MATERIAL_SITE,get_material_member=p.MATERIAL_MEMBER,get_material_wrapper=p.CORE_MATERIAL,
            get_material_icall=p.CORE_MATERIAL_ICALL,material_type=0x01000013,
            material_field=p.MATERIAL_FIELD,material_semantics="renderer_instance_not_shared")
        receipt=dict(original_find_player_controllers_verified=True,controller_type=0x020009d2,call_offset=1,
            player_sprite_links=b)
        external={"0x01000010":"UnityEngine.SpriteRenderer","0x01000012":"UnityEngine.GameObject","0x01000013":"UnityEngine.Material"}
        options=dict(unity_registry=True,arena_ref_writes=True,player_find_proof=receipt,external_types=external,
            fields=fields,ref_types={**external,"0x02000a11":"LevelPlayerAnimationController",
                "0x020009d2":"AbstractPlayerController"})
        source=aot.emit_c(methods,[p.SET_SPRITES],**options)
        self.assertEqual(source.count("if (!cup_u_set_gameobject_active_scoped("),3)
        self.assertEqual(source.count("if (!cup_u_sprite_sites_get_component("),2)
        self.assertEqual(source.count("if (!cup_u_sprite_sites_get_material("),1)
        self.assertIn("0x02fffff2u",source)
        self.assertNotIn("0x02fffff3u",source)
        b["material_semantics"]="shared"
        with self.assertRaisesRegex(aot.Unsupported,"material proof"):
            aot.emit_c(methods,[p.SET_SPRITES],**options)
        if os.getenv("ARM11_CC"):
            with tempfile.TemporaryDirectory() as d:
                root=Path(d)
                obj,ld,elf=(root/name for name in ("sprites.o","entry.ld","check.elf"))
                cc=shlex.split(os.environ["ARM11_CC"])
                aot.compile_object(source,obj,cc)
                ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
                native=Path(__file__).with_name("native")
                sources=("cuphead_level_player_sprite_aot_test","cuphead_gameobject_activation",
                         "cuphead_unity_renderer_material","cuphead_unity_sprite_sites","cuphead_unity_sprite_links",
                         "cuphead_unity_sprite_state","cuphead_unity_objects","cuphead_object_arena")
                subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                                "-nostdlib","-std=c11","-O2","-Wall","-Wextra","-Werror",f"-Wl,-e,main,-T,{ld}",
                                *[str(native/(name+".c")) for name in sources],str(obj),"-o",str(elf)],check=True)
                arm.FixedTimeTests.run_elf(self,elf,instruction_budget=300000)
