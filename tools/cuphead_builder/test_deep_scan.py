import pathlib
import tempfile
import unittest

from cuphead_deep_scan import discover_unity_containers


class DeepUnityDiscoveryTests(unittest.TestCase):
    def test_finds_assetbundles_and_serialized_scene_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp) / "Cuphead_Data"
            bundles = root / "StreamingAssets" / "AssetBundles"
            bundles.mkdir(parents=True)
            (bundles / "atlas_player").write_bytes(b"bundle")
            (root / "level0").write_bytes(b"level")
            (root / "sharedassets0.assets").write_bytes(b"shared")
            (root / "resources.assets").write_bytes(b"resources")
            (root / "globalgamemanagers").write_bytes(b"global")
            (root / "globalgamemanagers.assets").write_bytes(b"global-assets")
            (root / "some_audio.resource").write_bytes(b"raw-resource")
            (root / "Managed").mkdir()
            (root / "Managed" / "Assembly-CSharp.dll").write_bytes(b"not-a-unity-container")

            found = {p.name for p in discover_unity_containers(root, bundles)}
            self.assertEqual(found, {
                "atlas_player", "level0", "sharedassets0.assets",
                "resources.assets", "globalgamemanagers",
                "globalgamemanagers.assets",
            })

    def test_finds_other_serialized_extensions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp) / "Cuphead_Data"
            bundles = root / "StreamingAssets" / "AssetBundles"
            bundles.mkdir(parents=True)
            for name in ("intro.unity", "player.prefab", "extra.asset", "loose.bundle", "packed.unity3d"):
                (root / name).write_bytes(b"x")
            found = {p.name for p in discover_unity_containers(root, bundles)}
            self.assertEqual(found, {
                "intro.unity", "player.prefab", "extra.asset",
                "loose.bundle", "packed.unity3d",
            })


if __name__ == "__main__":
    unittest.main()
