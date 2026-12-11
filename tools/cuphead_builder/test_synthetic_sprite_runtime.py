import pathlib
import subprocess
import tempfile
import unittest
import shutil
from synthetic_scene_runtime import SCENE_RUNTIME, FIXTURE_ROWS, scene_bytes
from synthetic_sprite_runtime import SPRITE_RUNTIME, SPRITES, sprite_bytes

@unittest.skipUnless(shutil.which("cc"), "host C compiler required")
class SpriteRendererTests(unittest.TestCase):
    def test_external_renderer(self):
        with tempfile.TemporaryDirectory() as td:
            p=pathlib.Path(td)
            (p/"scene.bin").write_bytes(scene_bytes(FIXTURE_ROWS))
            (p/"sprite.bin").write_bytes(sprite_bytes(SPRITES))
            (p/"code.c").write_text(SCENE_RUNTIME+SPRITE_RUNTIME+r"""
static unsigned char fb[VIEW_W*VIEW_H*3];
int main(int argc,char **argv) {
    if (argc != 3) return 99;
    int result=render_scene(fb,argv[1],argv[2]);
    if (result) return result;
    return scene_crc(fb,sizeof(fb))==0x8a525514u ? 0 : 66;
}
""")
            subprocess.run(["cc","-std=c99","-O2",str(p/"code.c"),"-o",str(p/"test")],check=True)
            def run(data):
                (p/"sprite.bin").write_bytes(data)
                return subprocess.run([str(p/"test"),str(p/"scene.bin"),str(p/"sprite.bin")]).returncode
            data=sprite_bytes(SPRITES)
            self.assertEqual(run(data),0)
            self.assertEqual(run(data[:-1]),62)
            self.assertEqual(run(data+b"\x00"),62)
            self.assertEqual(run(data[:-1]+bytes([data[-1]^1])),62)
            self.assertEqual(run(sprite_bytes([(99,*SPRITES[0][1:])])),64)
            self.assertEqual(run(sprite_bytes([SPRITES[0],SPRITES[0]])),64)
            self.assertEqual(run(sprite_bytes([(1,0,0,8,8,0,SPRITES[0][-1])])),63)
            self.assertEqual(run(sprite_bytes([(1,-5,-5,*SPRITES[0][3:])])),66)
