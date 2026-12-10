"""Probe tests: redaction, bounded aggregate facts, and optional exact original source."""
import json
import os
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

try:
    from . import cuphead_transform_list_growth_probe as probe
except ImportError:
    import cuphead_transform_list_growth_probe as probe

try:
    from .cuphead_transform_list_proof import check_opcodes
except ImportError:
    from cuphead_transform_list_proof import check_opcodes


def instruction(name, operand=None):
    return NS(opcode=NS(name=name), operand=operand)


class TransformListGrowthProbeTests(unittest.TestCase):
    def test_summary_aggregates_numbers_and_never_serializes_unknown_operands(self):
        code = [instruction("ldstr", "secret sentinel"), instruction("ldc.i4.4"), instruction("ldc.i4.s", 4),
                instruction("ldc.i4.2"), instruction("ldc.i4.m1"), instruction("mul"), instruction("ble.s", 829),
                instruction("ldlen"), instruction("newarr", "private metadata"), instruction("ldsfld", "private field")]
        got = probe.safe_capacity_facts(code)
        self.assertEqual(got["signed_int_literal_counts"], [(-1, 1), (2, 1), (4, 2)])
        self.assertEqual(got["arithmetic_counts"], {"mul": 1})
        self.assertEqual(got["comparison_counts"], {"ble": 1})
        self.assertEqual((got["array_length_reads"], got["array_allocations"], got["static_field_reads"]), (1, 1, 1))
        self.assertNotIn("secret", json.dumps(got))
        self.assertNotIn("private", json.dumps(got))
        self.assertNotIn("829", json.dumps(got))
        with self.assertRaises(probe.TransformListProofError):
            probe.safe_capacity_facts([instruction("ldc.i4.s", "not an integer")])
        with self.assertRaises(probe.TransformListProofError):
            probe.safe_capacity_facts(code * 50)

    def test_requires_canonical_source(self):
        with self.assertRaisesRegex(probe.TransformListProofError, "requires_fresh_canonical"):
            probe.prove_growth_probe(Path("/unused"), Path("/missing"))

    @unittest.skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT"),"set CUPHEAD_PRIVATE_AUDIT")
    def test_actual_original_archived_growth_shape_and_operand_order(self):
        directory=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])
        log=directory/"CUPHEAD-MANAGED-METHODS.jsonl"
        if not log.is_file():
            log=directory/"methods.jsonl"
        methods=probe.aot.read_methods(log,probe.CLR)
        def decoded(token):
            code=[]
            for source in methods[0x06000000|token]["instructions"]:
                arg=source["operand"]
                if isinstance(arg,dict):
                    table={"MemberRef":10,"TypeSpec":27,"MethodSpec":43,"MethodDef":6}.get(arg["table"])
                    arg=NS(value=(table<<24)|arg["rid"]) if table is not None else None
                code.append(NS(offset=source["offset"],opcode=NS(name=source["opcode"]),operand=arg))
            return code
        check_opcodes(decoded(0xd1d),probe.ADD_OPS,probe.ADD_EDGES,{6:10})
        grow=decoded(0xd1e)
        check_opcodes(grow,probe.GROW_OPS,probe.GROW_EDGES,{10:21})
        check_opcodes(decoded(0xd59),probe.GET_CAPACITY_OPS,{1:0x0a0000f2})
        check_opcodes(decoded(0xd5a),probe.SET_CAPACITY_OPS,probe.SET_EDGES,{3:6})
        check_opcodes(decoded(0x3f0f),probe.MAX_OPS,branches={2:5,4:6})
        check_opcodes(decoded(0x468),probe.RESIZE_OPS,{11:0x2b000018},{3:6,5:10})
        grow[14].opcode.name="ldc.i4.3"
        with self.assertRaisesRegex(probe.TransformListProofError,"opcode_shape_changed"):
            check_opcodes(grow,probe.GROW_OPS,probe.GROW_EDGES,{10:21})

    @unittest.skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY") and os.getenv("CUPHEAD_PRIVATE_AUDIT"),
                         "requires original raw DLL and canonical audit")
    def test_actual_mono_growth_probe(self):
        result = probe.prove_growth_probe(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"], os.environ["CUPHEAD_PRIVATE_AUDIT"])
        self.assertTrue(result["add_grows_only_when_full"])
        self.assertTrue(result["add_requests_one_extra_element"])
        self.assertIn("grow_if_needed", result["observed_method_facts"])
        self.assertTrue(result["exact_growth_policy_proven"])
        self.assertEqual((result["minimum_growth_capacity"], result["capacity_multiplier"]), (4, 2))
        self.assertFalse(result["runtime_growth_or_exception_support_proven"])
