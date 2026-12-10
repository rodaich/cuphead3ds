"""Exact scoped inventory-layout proof and fail-closed call site tests."""
import os
from pathlib import Path
from types import SimpleNamespace as Row
import unittest

try:
    from . import cuphead_playerinventory_layout as p
    from .cuphead_arm11_aot import read_methods
    from .cuphead_collision_layout import Metadata
    from .cuphead_transform_list_proof import TransformListProofError
    from .cuphead_playerdata_layout import PlayerDataLayoutError
    from .cuphead_playerdata_list_proof import PlayerDataListProofError
except ImportError:
    import cuphead_playerinventory_layout as p
    from cuphead_arm11_aot import read_methods
    from cuphead_collision_layout import Metadata
    from cuphead_transform_list_proof import TransformListProofError
    from cuphead_playerdata_layout import PlayerDataLayoutError
    from cuphead_playerdata_list_proof import PlayerDataListProofError


class InventoryLayoutTests(unittest.TestCase):
    def test_reject_site_swap_and_weapon_seed_reordering(self):
        ctor=[Row(offset=0,operand=None) for _ in range(23)]
        for pos,spec in zip((6,9,12),p.LISTS):
            ctor[pos].offset=spec[-1]
        ctor[17].offset,ctor[21].offset=0x94525,0x94535
        ctor[16].operand,ctor[20].operand=1456773641,1457006169
        p.verify_ctor_offsets(ctor)
        ctor[16].operand,ctor[20].operand=ctor[20].operand,ctor[16].operand
        with self.assertRaisesRegex(p.PlayerInventoryLayoutError,"wrong_default_weapon_order"):
            p.verify_ctor_offsets(ctor)
        ctor[6].offset=ctor[9].offset
        with self.assertRaisesRegex(p.PlayerInventoryLayoutError,"wrong_closed_site"):
            p.verify_ctor_offsets(ctor)

    @unittest.skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT") and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                         "needs untouched linked original assemblies")
    def test_original_inventory_layouts_and_list_call_sites(self):
        md=None
        try:
            audit=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
            md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
            result=p.prove_inventory_startup(md,read_methods(audit,"Assembly-CSharp.dll"),read_methods(audit,p.CLR))
        except (p.PlayerInventoryLayoutError, TransformListProofError, PlayerDataLayoutError, PlayerDataListProofError) as error:
            self.fail(str(error))
        except Exception:
            self.fail("inventory_original_metadata_unavailable")
        finally:
            if md is not None:
                md.close()
        self.assertEqual(result["layouts"][p.INVENTORIES]["payload_size"],12)
        self.assertEqual(result["layouts"][p.INVENTORY]["payload_size"],20)
        self.assertEqual(result["layouts"][p.INVENTORY]["fields"][0x04001807][0],16)
        self.assertEqual(result["closed_list_ctors"][0x944fa][0],0x0a000686)
        self.assertEqual(result["weapon_add_sites"],(0x94525,0x94535))
        self.assertEqual(result["weapon_initial_growth_capacity"],4)
        self.assertFalse(result["supports_general_runtime_list"])
