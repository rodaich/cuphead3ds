"""Host/ARM11 renderer identity binding with independent serialized namespaces."""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
import unittest

try:
    from .cuphead_prefab_sprite_runtime import encode, fixture, verify, NATIVE, SOURCES
    from .cuphead_prefab_sprite_links import SpriteLinks, Link, SpriteLinkError
except ImportError:
    from cuphead_prefab_sprite_runtime import encode, fixture, verify, NATIVE, SOURCES
    from cuphead_prefab_sprite_links import SpriteLinks, Link, SpriteLinkError


def rows():
    sprite = Link("resolved_local",("a.assets",-1,"Sprite"))
    local = Link("resolved_local",("a.assets",5,"Material"))
    other = Link("resolved_external",("b.assets",5,"Material"))
    null = Link("explicit_null")
    return (SpriteLinks(("a.assets",1,"SpriteRenderer"),sprite,(other,null,local,other),True,True),
            SpriteLinks(("b.assets",1,"SpriteRenderer"),null,(),True,True))


class SpriteRuntimeTests(unittest.TestCase):
    def test_namespace_slot_order_and_number_bits(self):
        encoded, assets=encode(rows())
        self.assertEqual(encoded[0][1],(1,0xffffffff,0xffffffff))
        self.assertEqual(encoded[0][2],((2,5,0),(0,0,0),(1,5,0),(2,5,0)))
        self.assertEqual(len(assets),3)

    def test_missing_or_forged_is_not_authored_null(self):
        r=rows()[0]
        for link in (Link("missing_local"),Link("explicit_null",("a.assets",9,"Sprite")),
                     Link("resolved_external",("a.assets",8,"Sprite")),
                     Link("resolved_local",("a.assets",6,"Material"))):
            with self.assertRaises(SpriteLinkError):
                encode([SpriteLinks(r.renderer,link,r.materials,True,True)])
        with self.assertRaises(SpriteLinkError):
            encode([r,r])

    @unittest.skipUnless(shutil.which("cc") and os.name!="nt","needs host C compiler")
    def test_native_host(self):
        with tempfile.TemporaryDirectory() as work:
            path=Path(work)
            c=path/"fixture.c"; c.write_text(fixture(rows()),encoding="ascii")
            exe=path/"fixture"
            subprocess.run(["cc","-Wall","-Wextra","-Werror","-O2","-I",str(NATIVE),
                            str(c),*(str(NATIVE/n) for n in (*SOURCES,"cuphead_object_arena.c",
                                                             "cuphead_unity_objects.c")),
                            "-o",str(exe)],check=True)
            subprocess.run([str(exe)],check=True)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"needs ARM11 cross-compiler")
    def test_native_arm11(self):
        receipt=verify(rows(),os.environ["ARM11_CC"])
        self.assertEqual(receipt["verified_rows"],2)
        self.assertFalse(receipt["covers_rendering"])
