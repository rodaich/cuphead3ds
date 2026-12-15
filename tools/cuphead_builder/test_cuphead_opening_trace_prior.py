from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools.cuphead_builder.cuphead_opening_trace_prior import verify_prior


class TracePriorTest(unittest.TestCase):
    def test_same_draw_and_authentication(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            ids="cuphead-opening-surface-ids-v1 285 2 0000000000000088 0000000000000099\n"
            src,prior,post=b"0123",b"4567",b"89ab"
            for role,data in (("source",src),("prior",prior),("destination",post)):
                (root/f"opening-{role}.private.rgba").write_bytes(data)
            def rec(label,text):
                name=f"opening-{label}.private.txt"
                (root/name).write_text(text,encoding="ascii")
                (root/(name+".entered")).touch()
            for phase in ("before","after"):
                rec("surfaces-"+phase,ids+"end\n")
            rec("prior",ids+f"prior 1 1 {sha256(prior).hexdigest()}\nend\n")
            rec("rgba",f"cuphead-opening-rgba-v1\nsource 1 1 {sha256(src).hexdigest()}\n"
                f"destination 1 1 {sha256(post).hexdigest()}\nend\n")
            rec("material-blit","cuphead-opening-material-blit-v1 0 1 2 1\nR 1 1 0 1 0 0\nR 1 1 0 1 0 0\nend\n")
            binding=dict(draw_call=70,shader_pass=2)
            marker=dict(shader_candidates=[70],shader_pass=2)
            view=dict(width=1,height=1,samples=1,mip=0)
            target=dict(binding,source=view,destination=view)
            self.assertTrue(verify_prior(root,binding,marker,target))
            self.assertEqual(verify_prior(root,binding,marker,target,dict(binding,desc={"write_mask":7})),
                             (True,False))
            self.assertEqual(verify_prior(root,binding,marker,target,dict(binding,desc={"write_mask":15})),
                             (True,True))
            with self.assertRaises(ValueError):
                verify_prior(root,binding,marker,dict(target,draw_call=71))
            rec("surfaces-after",ids.replace(" 285 "," 286 ")+"end\n")
            with self.assertRaises(ValueError):
                verify_prior(root,binding,marker,target)
            rec("surfaces-after",ids+"end\n")
            (root/"opening-prior.private.rgba").write_bytes(b"4568")
            with self.assertRaises(ValueError):
                verify_prior(root,binding,marker,target)
