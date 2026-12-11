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
