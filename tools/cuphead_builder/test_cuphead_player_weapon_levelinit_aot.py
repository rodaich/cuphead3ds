"""Compile the original WeaponManager method with a scoped signed Int32[] local."""
import os
from pathlib import Path
import shlex
import tempfile
import unittest

try:
    from . import cuphead_arm11_aot as aot
except ImportError:
    import cuphead_arm11_aot as aot


class WeaponLevelInitAotTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv("CUPHEAD_LOCAL_ARCHIVE") or os.getenv("CUPHEAD_PRIVATE_AUDIT"),
                        "requires authorized original CIL audit")
    def test_original_levelinit_preserves_distinct_weapon_branches_and_shared_rng(self):
        local=os.getenv("CUPHEAD_LOCAL_ARCHIVE")
        log=Path(local)/"methods.jsonl" if local else Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        original=aot.read_methods(log,"Assembly-CSharp.dll")
        root=aot.WEAPON_LEVELINIT
        m={root:original[root],0x060012c4:{}}
        null=(0x06000e87,0x06000e99,0x06000ee4,0x06003b11,0x06003cdd)
        scalar=(0x06003b14,0x06004299)
        # Untouched original caller, fixture dependency signatures selected
        # solely to test ABI and emitted scope, not real PlayerData or gameplay.
        for target in (*null,*scalar,0x06003e93,0x06003e98):
            body=[dict(offset=0,opcode="ldnull" if target in null else "ldc.i4.0")] if target in (*null,*scalar) else []
            body.append(dict(offset=1,opcode="ret"))
            m[target]=dict(original[target],instructions=body,local_signature_hex="")
        classes={"0x0200040b":"PlayerData","0x0200040e":"PlayerLoadouts","0x0200040f":"PlayerLoadout",
          "0x020009d2":"AbstractPlayerController","0x02000a0f":"AbstractLevelPlayerComponent",
          "0x02000a1d":"LevelPlayerController","0x02000ad3":"PlayerStatsManager","0x02000a39":"LevelPlayerWeaponManager",
          "0x02000a40":"WeaponPrefabs","0x02000a41":"SuperPrefabs","0x01000003":"UnityEngine.Transform"}
        fields={}
        for name,owner,rid,sig,offset in (
            ("primaryWeapon","0x0200040f",0x17f7,"06118d5c",0),("charm","0x0200040f",0x17fa,"06118d64",4),
            ("weaponPrefabs","0x02000a39",0x456d,"0612a900",0),("superPrefabs","0x02000a39",0x456e,"0612a904",4),
            ("currentWeapon","0x02000a39",0x4574,"06118d5c",8),("weaponsRoot","0x02000a39",0x4581,"06120d",12)):
            fields[f"0x04{rid:06x}"]=dict(owner=classes[owner],owner_token=owner,symbol=classes[owner]+"::"+name,
                                           signature_hex=sig,offset=offset,object_size=16)
        raw=dict(method=root,local_signature=aot.WEAPON_LEVELINIT_LOCALS,array_local=1,array_field=0x04001216,
                 cctor=0x06000887,length=9,sites=aot.CURSE_WEAPON_SITES)
        receipt=dict(original_find_player_controllers_verified=True,controller_type=0x020009d2,call_offset=1,
                     player_weapon_levelinit=raw)
        options=dict(player_find_proof=receipt,fields=fields,ref_types=classes,
                     enum32={"0x02000ac8":"08","0x02000357":"08","0x02000359":"08"},
                     base_prefixes={"0x02000a39":"0x02000a0f","0x02000a1d":"0x020009d2"},
                     unity_registry=True,arena_ref_writes=True,external_types={"0x01000003":"UnityEngine.Transform"})
        source=aot.emit_c(m,[root],**options)
        self.assertEqual(source.count("if (!cup_u_read_curse_weapon_array("),1)
        self.assertEqual(source.count("if (!cup_u_curse_weapon_array_length("),1)
        self.assertEqual(source.count("if (!cup_u_curse_weapon_array_element("),1)
        self.assertEqual(source.count("if (cup_u_startup_random_range("),1)
        if os.getenv("ARM11_CC"):
            with tempfile.TemporaryDirectory() as tmp:
                aot.compile_object(source,Path(tmp)/"original-weapons.o",shlex.split(os.environ["ARM11_CC"]))
        raw["length"]=8
        with self.assertRaisesRegex(aot.Unsupported,"Curse weapon array proof"):
            aot.emit_c(m,[root],**options)
