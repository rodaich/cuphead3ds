"""Verify runtime probe wiring without executing a game or shipping its data."""
import ctypes as c
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools.cuphead_builder import cuphead_levels_mono_inputs as acquire
from tools.cuphead_builder import cuphead_levels_mono_runtime_probe as probe


class ProbeTests(unittest.TestCase):
    def test_class_correct_unsigned_arrays_and_independent_clones(self):
        words = (0,) * (probe.LEVEL_COUNT-1) + (0xffffffff,)
        def api(*, same=False, wrong=False):
            objects = {}
            def invoke(*_):
                key = 1 if same else len(objects)+1
                if key not in objects:
                    objects[key]=(c.c_uint32*len(words))(*words)
                return key
            return SimpleNamespace(mono_get_method=lambda *_:51,mono_class_get=lambda *_:52,
                mono_class_get_type=lambda *_:53, mono_type_get_object=lambda *_:54,
                mono_gchandle_new=lambda obj,_:obj,mono_gchandle_get_target=lambda h:h,
                mono_gchandle_free=lambda _:None,mono_runtime_invoke=invoke,
                mono_object_get_class=lambda _:55,mono_class_get_element_class=lambda _:6 if wrong else 52,
                mono_array_length=lambda a:len(objects[a]),
                mono_array_addr_with_size=lambda a,size,i:c.addressof(objects[a])+size*i)
        probe.checked_calls(api(),1,2,3,words)
        with self.assertRaisesRegex(probe.ProbeError,"not_independent_clone"):
            probe.checked_calls(api(same=True),1,2,3,words)
        with self.assertRaisesRegex(probe.ProbeError,"shape_mismatch"):
            probe.checked_calls(api(wrong=True),1,2,3,words)

    def test_private_archive_selection_exact_parent_and_duplicates(self):
        selected = acquire.matching(["Outer/Cuphead_Data/Managed/Assembly-CSharp.dll",
                                    "outer/Cuphead_Data/Managed/mscorlib.dll",
                                    "Outer/Cuphead_Data/Mono/mono.dll",
                                    "different/Cuphead_Data/Mono/mono.dll"])
        self.assertEqual(len(selected),3)
        self.assertEqual(selected[acquire.GAME],"Outer/Cuphead_Data/Managed/Assembly-CSharp.dll")
        with self.assertRaises(ValueError):
            acquire.matching([*selected.values(),"outer/Cuphead_Data/Mono/Mono.dll"])
        with self.assertRaises(ValueError):
            acquire.matching([*selected.values(),"Outer/MonoBleedingEdge/EmbedRuntime/mono-2.0-bdwgc.dll"])

    def test_pe_classification_and_refusal(self):
        with tempfile.TemporaryDirectory() as tmp:
            dll=Path(tmp)/"runtime.dll"
            head=bytearray(70)
            head[:2]=b"MZ"
            struct.pack_into("<I",head,60,64)
            head[64:68]=b"PE\0\0"
            for k,n in probe.IMAGE_MACHINE.items():
                struct.pack_into("<H",head,68,n)
                dll.write_bytes(head)
                self.assertEqual(probe.architecture(dll),k)
            struct.pack_into("<H",head,68,0)
            dll.write_bytes(head)
            with self.assertRaisesRegex(probe.ProbeError,"arch_unsupported"):
                probe.architecture(dll)

    def test_unknown_child_output_is_never_republished(self):
        with patch.object(probe.subprocess,"run",return_value=SimpleNamespace(
                returncode=1,stdout=b"untrusted forbidden fixture bytes")):
            with patch("builtins.print") as output:
                self.assertEqual(probe.main(["not-inspected-here"]),1)
                output.assert_called_once_with(probe.FAILURE+":mono_child_unverified_or_crashed")
