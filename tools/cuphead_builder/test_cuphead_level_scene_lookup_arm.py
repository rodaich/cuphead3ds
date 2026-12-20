import os
import unittest

from . import cuphead_level_scene_lookup_arm as arm


# Subtraction wraps, so a switch over level-0xffffffff matches 0xffffffff and 0.
CODE={
    0:("arg",None,1),1:("const",-1,2),2:("sub",None,3),3:("switch",(9,10),4),
    4:("arg",None,5),5:("const",13,6),6:("eq",11,7),7:("br",12,None),
    9:("return",(65,),None),10:("return",(66,),None),11:("return",(67,),None),
    12:("return",(),None),
}


class LevelSceneLookupArmTests(unittest.TestCase):
    def test_wrap_selectors_and_default(self):
        t=arm.solve(CODE)
        self.assertEqual(t.entries,((0,(66,)),(13,(67,)),(0xffffffff,(65,))))
        self.assertEqual(t.default,())

    def test_first_branch_wins_when_selectors_overlap(self):
        t=arm.solve(CODE | {5:("const",0,6)})
        self.assertEqual(dict(t.entries)[0],(66,))

    def test_rejects_bad_control_flow_and_stack(self):
        for change in ({7:("br",0,None)}, {6:("eq",999,7)}, {2:("sub",None,0)},
                       {5:("unsupported",0,6)}, {3:("switch",(5,10),4)}):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError,"lookup_unverified"):
                arm.solve(CODE | change)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"needs ARM11 compiler")
    def test_arm11_interns_exact_utf16_and_empty_default(self):
        t=arm.solve(CODE)
        arm.verify_arm11(arm.emit(t),t,os.environ["ARM11_CC"])
