import unittest
from managed_native_preflight import classify,blob_hex,full_name
from types import SimpleNamespace as NS

class NativePreflightTests(unittest.TestCase):
    def test_aggregate_categories(self):
        for s,e in [("newobj requires verified object layout","object_layout"),
                    ("unbound class signature TypeRef","reference_abi"),
                    ("call requires a same-module MethodDef","external_call"),
                    ("method body was not decoded","method_metadata"),
                    ("unsupported opcode: example","unsupported_opcode")]:
            self.assertEqual(classify(ValueError(s)),e)
    def test_metadata_helpers(self):
        self.assertEqual(blob_hex(NS(value=b"\x20\x00\x01")),"200001")
        self.assertEqual(full_name(NS(TypeNamespace="System",TypeName="Object")),"System.Object")

class MethodSpecTests(unittest.TestCase):
    def test_public_member_spec_decoded(self):
        from managed_native_preflight import Records
        owner=NS(TypeNamespace="UnityEngine",TypeName="Component",ResolutionScope=NS(row=NS(Name="UnityEngine.CoreModule",PublicKey=NS(value=b""))))
        member=NS(Class=NS(row=owner),Name="GetComponent",Signature=NS(value=bytes.fromhex("3001001e00")))
        spec=NS(Method=NS(row=member),Instantiation=NS(value=bytes.fromhex("0a011204")))
        records=Records.__new__(Records)
        records.row=lambda table,rid: spec
        result=records.operand(NS(table=43,rid=1))
        self.assertEqual(result["declaring_symbol"],"UnityEngine.Component::GetComponent")
        self.assertEqual(result["scope_assembly"],"UnityEngine.CoreModule")
        self.assertEqual(result["signature_hex"],"3001001e00")
        self.assertEqual(result["instantiation_hex"],"0a011204")
    def test_local_generic_method_is_not_fabricated_as_memberref(self):
        from managed_native_preflight import Records
        records=Records.__new__(Records)
        records.row=lambda table,rid: NS(Method=NS(row=NS(Name="Local")),Instantiation=NS(value=b""))
        result=records.operand(NS(table=43,rid=1))
        self.assertNotIn("declaring_symbol",result)
