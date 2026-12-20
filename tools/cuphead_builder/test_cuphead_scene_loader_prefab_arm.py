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
            arm.emit((ROWS,4,COMPONENTS,CANVAS,[],0,(),(),(),(),()))

    @unittest.skipUnless(os.getenv("ARM11_CC"),"needs ARM11 compiler")
    def test_native_structure_fixture(self):
        src=arm.emit((ROWS,4,COMPONENTS,CANVAS,[],1,(),(),(),(),()))
        arm.verify_arm11(src,os.environ["ARM11_CC"])

    @unittest.skipUnless(os.getenv("ARM11_CC"),"needs ARM11 compiler")
    def test_reference_and_scalar_words_remap_in_each_clone(self):
        target=0x0200f001
        components=((0,0x02fffffe,4),(0,arm.OWNER,8),(0,target,4))
        source=arm.emit((ROWS,4,components,CANVAS,[],1,
                         ((arm.OWNER,8,0,target),),((2,0,3),),
                         ((arm.OWNER,8,4,3),),((2,0,0x80000000),),((1,arm.OWNER,1),(2,target,0))))
        arm.verify_arm11(source,os.environ["ARM11_CC"])
