import unittest

from tools.cuphead_builder import cuphead_3ds_digital_profile as module


class DigitalProfileTests(unittest.TestCase):
    def test_preserves_signed_id_and_explicit_physical_alias(self):
        defs=(("ActionSouth",2),("UiSouth",-1),("Unused",99))
        p=module.compile_profile(defs,{"UiSouth":"B","ActionSouth":"B"},("UiSouth","ActionSouth"))
        self.assertEqual(p.rows,((2,"B"),(0xffffffff,"B")))
        src=module.emit(p)
        self.assertEqual(src.count("KEY_B"),2)
        self.assertNotIn("Unused",src)

    def test_missing_unknown_and_analog_assignments_are_not_inferred(self):
        defs=(("Mapped",2),("Other",3))
        for assigned,scope,message in (({},("Mapped",),"incomplete"),
            ({"Mapped":"CPAD_UP"},("Mapped",),"unsupported"),
            ({"Invented":"A"},("Invented",),"incomplete")):
            with self.subTest(assigned=assigned),self.assertRaisesRegex(module.DigitalProfileError,message):
                module.compile_profile(defs,assigned,scope)
        with self.assertRaisesRegex(module.DigitalProfileError,"duplicate_action_id"):
            module.compile_profile((("One",2),("Two",2)),{"One":"A","Two":"B"},("One","Two"))
