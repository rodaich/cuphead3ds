import os
import unittest

from . import cuphead_scene_loader_prefab_arm as arm


ROWS=[dict(parent=None,active=1,rect=False,layer=0,name="test",rect_words=[],
           pose=((0,0,0),(0,0,0,0x3f800000),(0x3f800000,)*3))]
COMPONENTS=((0,0x02fffffe,4),(0,arm.OWNER,4))
CANVAS={"groups":[],"renderers":[]}


class SceneLoaderPrefabStructureTests(unittest.TestCase):
    def test_invalid_script_slot_refused(self):
        with self.assertRaisesRegex(ValueError,"prefab_structure_unverified"):
            arm.emit((ROWS,4,COMPONENTS,CANVAS,[],0))

    @unittest.skipUnless(os.getenv("ARM11_CC"),"needs ARM11 compiler")
    def test_native_structure_fixture(self):
        src=arm.emit((ROWS,4,COMPONENTS,CANVAS,[],1))
        arm.verify_arm11(src,os.environ["ARM11_CC"])
