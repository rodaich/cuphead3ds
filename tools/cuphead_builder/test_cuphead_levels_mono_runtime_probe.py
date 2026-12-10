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

    def test_observed_cursor_exact_current_and_stably_done(self):
        words = (0,0,0x80000000,0xffffffff)
        enum, array, cursor = 123,124,125
        simple, boolean, invalid, iface, disposable=(0x0200002b,0x02000022,0x0200067b,0x02000017,0x02000019)
        def new_api(*, wrong_word=False, wrong_box=False, restarts=False, disposes=False, virtual=True):
            boxes, history = {}, []
            index=-1
            def make_box(value,cls):
                handle=1000+len(boxes)
                boxes[handle]=(c.c_uint32(value),cls)
                return handle
            def obj_class(obj):
                return simple if obj==cursor else invalid if obj==126 else boxes[obj][1]
            def invoke(method, receiver, _, exc):
                nonlocal index
                rid=method&0xffffff
                history.append(rid)
                if rid==0x416:
                    self.assertEqual(receiver,array)
                    return cursor
                self.assertEqual(receiver,cursor)
                if rid==0x48b:
                    index+=1
                    if restarts and index>len(words):
                        index=0
                    return make_box(index<len(words),boolean)
                if rid==0x48a:
                    if index<0 or index>=len(words):
                        c.cast(exc,c.POINTER(c.c_void_p))[0]=126
                        return None
                    return make_box(words[index]^(wrong_word and index==2),
                                    boolean if wrong_box and index==2 else enum)
                self.fail("unverified method")
            api=SimpleNamespace(mono_class_get=lambda _,t:t,mono_get_method=lambda _,t,__:t,
                mono_object_get_class=obj_class,mono_object_unbox=lambda o:c.addressof(boxes[o][0]),
                mono_runtime_invoke=invoke,mono_gchandle_get_target=lambda o:o,
                mono_object_isinst=lambda o,c_:o if c_==iface or (c_==disposable and disposes) else None)
            if virtual:
                api.mono_object_get_virtual_method=lambda _,t:0x0600048a if t==0x0600016f else 0x0600048b
            return api,history
        good,trace=new_api()
        probe.check_cursor(good,1,array,enum,words,lambda o:o)
        self.assertEqual(trace,[0x416,0x48a]+[0x48b,0x48a]*(len(words)+3))
        legacy,_=new_api(virtual=False)
        del legacy.mono_object_isinst
        legacy.mono_class_is_assignable_from=lambda c_,_:c_==iface
        probe.check_cursor(legacy,1,array,enum,words,lambda o:o)
        for change,label in (("wrong_word","bits_mismatch"),("wrong_box","type_mismatch"),
                             ("restarts","not_stably_done"),("disposes","disposable")):
            api,_=new_api(**{change:True})
            with self.subTest(change=change),self.assertRaisesRegex(probe.ProbeError,label):
                probe.check_cursor(api,1,array,enum,words,lambda o:o)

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

    def test_startup_dependencies_share_the_exact_managed_directory(self):
        base = ["Outer/" + part.as_posix() for part in (acquire.GAME, acquire.CLR, acquire.RUNTIMES[0])]
        core, physics = ["Outer/" + part.as_posix() for part in acquire.STARTUP_REQUIRED]
        optional = "outer/" + acquire.STARTUP_OPTIONAL[0].as_posix()
        decoy = "Elsewhere/" + acquire.STARTUP_REQUIRED[1].as_posix()
        unknown = "Outer/Cuphead_Data/Managed/Unrelated.dll"
        with self.assertRaisesRegex(ValueError, "exact startup dependency missing"):
            acquire.matching([*base, core, decoy], startup_modules=True)
        all_paths = [*base, core, physics, optional, decoy, unknown]
        self.assertEqual(set(acquire.matching(all_paths)), {acquire.GAME, acquire.CLR, acquire.RUNTIMES[0]})
        selected = acquire.matching(all_paths, startup_modules=True)
        self.assertEqual(len(selected), 6)
        self.assertEqual(selected[acquire.STARTUP_REQUIRED[1]], physics)
        with self.assertRaisesRegex(ValueError, "image path ambiguous"):
            acquire.matching([*all_paths, physics.swapcase()], startup_modules=True)

    def test_camera_layout_dependencies_are_opt_in_exact_managed_siblings(self):
        base = ["Outer/" + p.as_posix() for p in
                (acquire.GAME, acquire.CLR, acquire.RUNTIMES[0], *acquire.STARTUP_REQUIRED)]
        camera = acquire.CAMERA_LAYOUT_DEPENDENCIES
        self.assertEqual([p.name for p in camera],
                         ["UnityEngine.AnimationModule.dll", "UnityEngine.PhysicsModule.dll"])
        wanted = ["outer/" + p.as_posix().swapcase() for p in camera]
        paths = [*base, *wanted, *("Other/" + p.as_posix() for p in camera),
                 "outer/Cuphead_Data/Managed/backup/UnityEngine.AnimationModule.dll",
                 "outer/Cuphead_Data/Managed/UnityEngine.PhysicsModule.dll.bak"]
        self.assertTrue(set(camera).isdisjoint(acquire.matching(paths)))
        selected = acquire.matching(paths, startup_modules=True)
        self.assertEqual(set(selected), {acquire.GAME, acquire.CLR, acquire.RUNTIMES[0],
                                         *acquire.STARTUP_REQUIRED, *camera})
        self.assertEqual([selected[p] for p in camera], wanted)
        self.assertTrue(set(camera).isdisjoint(acquire.matching(base, startup_modules=True)))
        for path in wanted:
            with self.assertRaisesRegex(ValueError, "image path ambiguous"):
                acquire.matching([*paths, path.swapcase()], startup_modules=True)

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
