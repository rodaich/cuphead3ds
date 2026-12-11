"""Prove observer dispatch, image identity, and failure paths without a game."""
import ctypes as c
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from tools.cuphead_builder.cuphead_tracker_mono_probe import ProbeError,observe


def runtime(core,*,size=1,alignment=1,actual_path=None,token_ok=True):
    delivered=[]
    @c.CFUNCTYPE(c.c_int32,c.c_void_p,c.POINTER(c.c_uint32))
    def value_size(klass,out):
        delivered.append(klass)
        out[0]=alignment
        return size
    api=SimpleNamespace(mono_domain_assembly_open=lambda domain,path:2 if
                        domain==1 and Path(path.decode()).samefile(core) else None,
                        mono_assembly_get_image=lambda asm:3 if asm==2 else None,
                        mono_image_get_filename=lambda image:str(actual_path or core).encode() if image==3 else b"",
                        mono_class_get=lambda image,token:4 if image==3 and token==0x02000317 and token_ok else None,
                        mono_class_value_size=value_size)
    return api,delivered


class TrackerMonoProbeTests(unittest.TestCase):
    def test_fixed_type_invokes_only_exported_size_and_alignment(self):
        with TemporaryDirectory() as root:
            core=Path(root)/"UnityEngine.CoreModule.dll"
            core.touch()
            api,delivered=runtime(core,size=1,alignment=1)
            self.assertEqual(observe(api,1,core,0x02000317),(1,1))
            self.assertEqual(delivered,[4])

    def test_wrong_loaded_image_or_type_never_calls_size_export(self):
        with TemporaryDirectory() as root:
            core,decoy=(Path(root)/f for f in ("UnityEngine.CoreModule.dll","decoy.dll"))
            core.touch()
            decoy.touch()
            api,delivered=runtime(core,actual_path=decoy)
            with self.assertRaisesRegex(ProbeError,"tracker_mono_image_mismatch"):
                observe(api,1,core,0x02000317)
            self.assertEqual(delivered,[])
            api,delivered=runtime(core,token_ok=False)
            with self.assertRaisesRegex(ProbeError,"tracker_mono_type_unverified"):
                observe(api,1,core,0x02000317)
            self.assertEqual(delivered,[])

    def test_unavailable_export_and_invalid_measurement_fail_closed(self):
        with TemporaryDirectory() as root:
            core=Path(root)/"UnityEngine.CoreModule.dll"
            core.touch()
            api,_=runtime(core)
            del api.mono_class_value_size
            with self.assertRaisesRegex(ProbeError,"tracker_mono_value_size_export_unavailable"):
                observe(api,1,core,0x02000317)
            for size,align in ((-1,1),(65,4),(1,0),(1,3)):
                with self.subTest(size=size,align=align),self.assertRaisesRegex(
                    ProbeError,"tracker_mono_value_size_invalid"):
                    observe(runtime(core,size=size,alignment=align)[0],1,core,0x02000317)
