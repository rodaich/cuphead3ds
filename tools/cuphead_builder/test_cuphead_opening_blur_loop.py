from copy import deepcopy
import unittest

from .cuphead_opening_blur_loop import BODY,INIT,expand


def sample_case():
    code=[(53,3,(0x3e800000,0x3f000000,0,0x3f800000)*7),INIT,*BODY,(62,0,())]
    instructions=[dict(opcode=o,control=c,arguments=a,extensions=(),offset=i)
                  for i,(o,c,a) in enumerate(code)]
    return dict(instructions=instructions),dict(sites=[dict(offset=5,route={"name":"_MainTex"})])


class OpeningBlurLoopTest(unittest.TestCase):
    def test_unroll_seven_and_keep_distinct_alpha(self):
        p,r=sample_case()
        normalized,sites=expand(p,r)
        self.assertEqual(len(sites["sites"]),7)
        self.assertEqual(len({i["offset"] for i in sites["sites"]}),7)
        self.assertEqual(sum(x["opcode"]==69 for x in normalized["instructions"]),7)
        for row in normalized["instructions"]:
            if row["opcode"]==50:
                self.assertEqual(row["arguments"][4:9],(0x4002,0x3e800000,0x3e800000,
                                                        0x3e800000,0x3f800000))

    def test_refuses_changed_loop_control_or_ambiguous_sampler(self):
        p,r=sample_case()
        for index in (1,3,4,7,8):
            mutated=deepcopy(p)
            mutated["instructions"][index]["control"]^=1
            with self.assertRaisesRegex(ValueError,"opening_blur_loop_shape"):
                expand(mutated,r)
        with self.assertRaisesRegex(ValueError,"opening_blur_loop_shape"):
            expand(p,dict(sites=r["sites"]*2))
