"""Strict source fields remain private and only matching raw ABI gets writes."""
from types import SimpleNamespace
import os
import unittest
try:
    from . import cuphead_prefab_scalar_source as src
    from .cuphead_prefab_binding import PrefabBindingError
    from .cuphead_player_nested_layout import CONFIG, SHADOW, append_exact_fields
except ImportError:
    import cuphead_prefab_scalar_source as src
    from cuphead_prefab_binding import PrefabBindingError
    from cuphead_player_nested_layout import CONFIG, SHADOW, append_exact_fields


class PrefabScalarSourceTests(unittest.TestCase):
    def fixture(self):
        owner=("local",1,"GameObject")
        original=("local",2,"MonoBehaviour")
        field=lambda name,sig,offset:dict(symbol="Inherited::"+name,signature_hex=sig,offset=offset)
        fake=lambda token,name:dict(assembly_sha256="A",ref_types={token:name},object_sizes={token:64},
                                     fields={"a":field("first","060c",4),"b":field("flag","0602",0),
                                             "c":field("third","0608",16),"d":field("no","061c",20)})
        layouts=[fake(t,n) for t,n in zip(src.IDENTITIES,src.NAMES)]
        proof=SimpleNamespace(assembly_sha256="A",controller=layouts[0],motor=layouts[1],
                              player_input=layouts[2],animation=layouts[3],layouts=tuple(layouts),
                              scoped_layouts=tuple(zip(src.IDENTITIES,src.NAMES,layouts)))
        comp=dict(identity=original,metadata_status="script_generated",
                  script=("Assembly-CSharp","",src.NAMES[0],("local",3,"MonoScript")))
        words=src.source_scalars({"first":-0.0,"flag":True,"third":-2,"no":7,"ptr":{}},
                                 ("first","flag","third","no","ptr"))
        plan=dict(owners=[dict(owner=owner,components=[comp])],
                  private_strict_scalar_sources=[dict(identity=original,words=words)])
        return plan,proof

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_verified_scalar_words_reach_arm11_payload(self):
        plan,proof=self.fixture()
        rows=src.bind_scalar_rows(plan,proof)
        self.assertEqual(src.execute_scalar_writes_arm11(rows,os.environ["ARM11_CC"]),3)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_gnu_single_word_aggregate_copy_runs_with_arm11_vfp(self):
        # A one-row constant fixture lets GNU specialize the local component
        # aggregate; GCC can generate VLDR/VSTR even for this I4-only input.
        rows=src.VerifiedScalarRows(((0x02000a1d,220,200,2),),((1,0,2468),),1,0)
        self.assertEqual(src.execute_scalar_writes_arm11(rows,os.environ["ARM11_CC"]),1)

    def test_exact_types_preserve_raw_bits_and_ignore_unsupported_fields(self):
        plan,proof=self.fixture()
        found=src.bind_scalar_rows(plan,proof)
        self.assertEqual(found.slots,((0x02000a1d,64,4,3),(0x02000a1d,64,0,1),(0x02000a1d,64,16,2)))
        self.assertEqual(found.writes,((1,0,0x80000000),(1,1,1),(1,2,0xfffffffe)))
        self.assertEqual((found.captured_component_count,found.unbound_word_count),(1,1))
        self.assertNotIn("2147483648",repr(found))

    def test_snapshot_can_never_override_header_or_sneak_in_outside_target(self):
        plan,proof=self.fixture()
        plan["owners"][0]["components"][0]["metadata_status"]="script_header"
        with self.assertRaisesRegex(PrefabBindingError,"not_strict_source"):
            src.bind_scalar_rows(plan,proof)
        plan,proof=self.fixture()
        plan["private_strict_scalar_sources"][0]["identity"]=("other",2,"MonoBehaviour")
        with self.assertRaisesRegex(PrefabBindingError,"not_in_exact_plan"):
            src.bind_scalar_rows(plan,proof)

    def test_shadowed_and_type_inconsistent_fields_are_not_guessed(self):
        plan,proof=self.fixture()
        proof.controller["fields"]["shadow"]={"symbol":"Child::first","signature_hex":"060c","offset":24}
        plan["private_strict_scalar_sources"][0]["words"]["flag"]=(2,1)
        self.assertEqual(src.bind_scalar_rows(plan,proof).writes,((1,0,0xfffffffe),))
        self.assertEqual(src.source_scalars(dict(a=0.1,b=float("inf"),c=1<<32),("a","b","c")),{})


    def test_managers_and_support_types_use_exact_scope_and_raw_slot(self):
        for token,name in zip(src.IDENTITIES[4:],src.NAMES[4:]):
            plan,proof=self.fixture()
            comp=plan["owners"][0]["components"][0]
            comp["script"]=("Assembly-CSharp","",name,comp["script"][3])
            found=src.bind_scalar_rows(plan,proof)
            self.assertEqual(tuple(row[0] for row in found.slots),(int(token,16),)*3)
            comp["script"]=("DifferentAssembly","",name,comp["script"][3])
            self.assertEqual(src.bind_scalar_rows(plan,proof).writes,())

    def test_shadow_only_binds_three_exact_signed_scalar_fields(self):
        plan,proof=self.fixture()
        comp=plan["owners"][0]["components"][0]
        comp["script"]=("Assembly-CSharp","", "LevelPlayerShadow",comp["script"][3])
        layout=proof.layouts[-1]
        name,parent,raw_members=CONFIG[SHADOW]
        layout.update(fields={}, object_sizes={parent:52},
                      inherited_prefixes={}, reference_slot_shapes={})
        append_exact_fields(layout,SHADOW,tuple((rid,field,bytes.fromhex(sig))
                            for rid,field,sig in raw_members),lambda coded:f"0x{(coded>>2)|0x01000000:08x}")
        plan["private_strict_scalar_sources"][0]["words"]={
            "maxDistance":(2,7),"groundMask":(2,0x80000000),"ceilingMask":(2,19),
            "spriteRenderer":(2,10), "unknown":(2,12),
        }
        found=src.bind_scalar_rows(plan,proof)
        self.assertEqual(found.slots,tuple((int(SHADOW,16),76,offset,2) for offset in (72,68,52)))
        self.assertEqual(found.writes,((1,0,19),(1,1,0x80000000),(1,2,7)))
        self.assertEqual(found.unbound_word_count,2)

    def test_incomplete_composition_is_refused(self):
        plan,proof=self.fixture()
        proof.layouts=proof.layouts[:-1]
        with self.assertRaisesRegex(PrefabBindingError,"prefab_scalar_layout_scope"):
            src.bind_scalar_rows(plan,proof)
