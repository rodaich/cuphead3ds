import contextlib
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from .cuphead_opening_pre_effect_observation import HEADER, NAME, main, parse


def capture(*, pre_active=b"active 0 0", post_active=b"active 0 0", last=11):
    camera=b"camera 2 0 -1 1"+b" 0"*12
    matrix=b" 0"*16
    def state(active):
        return [camera,active,b"hazards 0 0 0 0 0",b"view"+matrix,b"projection"+matrix]
    return b"\n".join((HEADER+b" 10 "+str(last).encode("ascii"),b"before",*state(pre_active),
                        b"after",*state(post_active),b"end"))+b"\n"


class OpeningPreEffectObservationTests(unittest.TestCase):
    def test_aggregate_never_grants_gpu_proof(self):
        self.assertEqual(parse(capture()),"stable_camera_state_only")
        self.assertEqual(parse(capture(pre_active=b"active 1 0",post_active=b"active 1 0")),"hazards_observed")
        self.assertEqual(parse(capture(post_active=b"active 0 1")),"changed")
        with TemporaryDirectory() as tmp:
            path=Path(tmp)
            for expected,data in (("not_observed",None),("stable_camera_state_only",capture()),("unverified",b"bad")):
                if data is not None:
                    (path/NAME).write_bytes(data)
                    (path/(NAME+".entered")).touch()
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(main([tmp]),0)
                self.assertEqual(out.getvalue(),f"Original Windows pre-effect camera: phase={expected}; gpu_proof=false; azahar=false\n")

    def test_rejects_half_windows_nonfinite_words_and_impossible_counts(self):
        good=capture()
        for bad in (capture(last=10),good.split(b"after")[0]+b"end\n",
                    good.replace(b"view 0",b"view 2139095040"),
                    good.replace(b"hazards 0 0 0 0 0",b"hazards 0 0 0 1 0"),
                    good.replace(b"camera 2 0",b"camera 9 0"),good+b"end\n"):
            with self.subTest(raw=bad[:60]),self.assertRaises(ValueError):
                parse(bad)
