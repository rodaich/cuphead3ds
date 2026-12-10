import unittest

from tools.cuphead_builder import cuphead_scene_order_observation as scope


class SceneOrderObservationTests(unittest.TestCase):
    def fixture(self):
        exact={"binding_sha256":"a"*64,"engine_image_sha256":"b"*64,"unity_version":"2017.4.9f1",
               "process_word_bytes":8,"build_index":12,"frame":44}
        observed={**exact,"schema":scope.SCHEMA,"root_slots":[1,0],"component_active":[1,0,1],
                  "component_hide_flags":[0,54,0],"returned_component_slots":[2,0]}
        return exact,observed

    def test_preserves_original_order_not_slot_order(self):
        exact,observed=self.fixture()
        result=scope.verify(observed,exact,(1,0,1),(0,2),2)
        self.assertEqual(result.root_slots,(1,0))
        self.assertEqual(result.query_slots,(2,0))
        self.assertEqual(result.raw_hide_flags,(0,54,0))

    def test_refuses_different_membership_frame_or_duplicate_root(self):
        for field,value,label in (("frame",45,"source_or_frame_changed"),
                                  ("root_slots",[0,0],"root_scope"),
                                  ("returned_component_slots",[2,2],"query_scope"),
                                  ("component_active",[1,1,1],"component_scope")):
            exact,observed=self.fixture()
            observed[field]=value
            with self.subTest(field=field),self.assertRaisesRegex(scope.SceneOrderObservationError,label):
                scope.verify(observed,exact,(1,0,1),(0,2),2)
