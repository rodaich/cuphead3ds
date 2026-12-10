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

    def test_legacy_managed_access_uses_only_exact_methods_and_boxed_enums(self):
        words = (0,) * (probe.LEVEL_COUNT-1) + (0xffffffff,)
        arrays, boxes, calls = {}, {}, []
        def box(value, cls):
            handle = 1000+len(boxes)
            boxes[handle] = (c.c_uint32(value),cls)
            return handle
        def invoke(method, array, args, *_):
            calls.append(method)
            if method==0x060003cb:
                self.assertEqual(args[0],54)
                key = 100+len(arrays)
                arrays[key]=list(words)
                return key
            if method==0x06000405:
                return box(len(arrays[array]),90)
            if method==0x06000418:
                return box(arrays[array][c.c_int.from_address(args[0]).value],52)
            if method==0x06000421:
                value, cls = boxes[args[0]]
                self.assertEqual(cls,52)
                arrays[array][c.c_int.from_address(args[1]).value]=value.value
                return None
            self.fail("unexpected runtime call")
        api = SimpleNamespace(mono_get_method=lambda _,tok,__:tok,mono_class_get=lambda *_:52,
            mono_class_get_type=lambda *_:53, mono_type_get_object=lambda *_:54,
            mono_gchandle_new=lambda obj,_:obj,mono_gchandle_get_target=lambda h:h,
            mono_runtime_invoke=invoke, mono_array_class_get=lambda *_:55,
            mono_object_unbox=lambda b:c.addressof(boxes[b][0]),
            mono_object_get_class=lambda o:55 if o in arrays else boxes[o][1])
        probe.checked_calls(api,1,2,3,words)
        self.assertEqual(calls.count(0x060003cb),2)
        self.assertEqual(calls.count(0x06000421),1)
        self.assertNotEqual(arrays[100][0],arrays[101][0])
        self.assertEqual(tuple(arrays[101]),words)

    def test_legacy_name_lookup_must_prove_the_exact_token(self):
        api = SimpleNamespace(mono_class_from_name=lambda *_:1,mono_class_get_type_token=lambda _:2,
            mono_class_get_method_from_name=lambda *_:3,mono_method_get_token=lambda _:4)
        self.assertIsNone(probe.exact_class(api,9,probe.LEVELS,b"",b"Levels"))
        api.mono_class_get_type_token = lambda _:0x02000028
        self.assertIsNone(probe.enum_method(api,9))
        api.mono_method_get_token = lambda _:0x060003cb
        self.assertEqual(probe.enum_method(api,9),3)

    def test_bind_returns_only_specific_code_owned_export_labels(self):
        def fn(*_):
            return None
        api = SimpleNamespace()
        with self.assertRaisesRegex(probe.ProbeError,"^missing_mono_get_corlib$"):
            probe.bind(api,"v2.0.50727")
        names = (*probe.MANDATORY,"mono_jit_init","mono_class_from_name","mono_class_get_type_token",
                 "mono_get_method","mono_object_unbox","mono_array_class_get")
        for name in names:
            setattr(api,name,fn)
        probe.bind(api,"v2.0.50727")
        with self.assertRaisesRegex(probe.ProbeError,"^missing_profile_aware_jit$"):
            probe.bind(api,"v4.0.30319")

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

    def test_known_export_error_can_be_republished_but_not_extra_text(self):
        msg = probe.FAILURE+":missing_mono_image_get_filename"
        with patch.object(probe.subprocess,"run",return_value=SimpleNamespace(
                returncode=1,stdout=(msg+"\n").encode())):
            with patch("builtins.print") as output:
                self.assertEqual(probe.main(["not-inspected-here"]),1)
                output.assert_called_once_with(msg)

    def test_unknown_child_output_is_never_republished(self):
        with patch.object(probe.subprocess,"run",return_value=SimpleNamespace(
                returncode=1,stdout=b"untrusted forbidden fixture bytes")):
            with patch("builtins.print") as output:
                self.assertEqual(probe.main(["not-inspected-here"]),1)
                output.assert_called_once_with(probe.FAILURE+":mono_child_unverified_or_crashed")
