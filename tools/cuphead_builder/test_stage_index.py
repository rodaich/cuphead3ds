"""Exercise the local scene-index CLI without any commercial game files."""
import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

try:
    from .cuphead_stage_index import StageIndexError, create_index, scene_entries, select_scene
except ImportError:
    from cuphead_stage_index import StageIndexError, create_index, scene_entries, select_scene


def fake_loader(rows):
    def load(path):
        objects = [SimpleNamespace(type=SimpleNamespace(name="BuildSettings"),
                                   parse_as_dict=lambda tree=tree: tree)
                   for tree in rows.get(Path(path).name, [])]
        return SimpleNamespace(objects=objects)
    return load


def make_serialized_settings(path, scenes):
    """Build a tiny Unity 2017 v17 serialized file using UnityPy's stock typetree."""
    from UnityPy.helpers.Tpk import get_typetree_node
    from UnityPy.helpers.TypeTreeHelper import write_typetree
    from UnityPy.helpers.UnityVersion import UnityVersion
    from UnityPy.streams import EndianBinaryWriter

    version = "2017.4.40f1"
    node = get_typetree_node(141, UnityVersion.from_str(version))
    payload = EndianBinaryWriter(endian="<")
    defaults = {"bool": False, "string": "", "map": [], "vector": [],
                "GUID": {f"data[{i}]": 0 for i in range(4)}}
    values = {child.m_Name: defaults[child.m_Type] for child in node.m_Children}
    values["scenes"] = scenes
    values["m_Version"] = version
    write_typetree(values, node, payload)
    data = payload.bytes
    meta = EndianBinaryWriter(endian="<")
    meta.write_string_to_null(version)
    meta.write_int(19)  # StandaloneWindows64
    meta.write_boolean(False)  # Stock typetree, no tree embedded.
    meta.write_int(1)  # Type count.
    meta.write_int(141)  # BuildSettings.
    meta.write_boolean(False)
    meta.write_short(-1)
    meta.write(bytes(16))
    meta.write_int(1)  # Object count.
    meta.align_stream()  # Header is 20 bytes, already aligned for v17.
    meta.write_long(1)  # Path ID.
    meta.write_u_int(0)  # Data offset relative to the start of data.
    meta.write_u_int(len(data))
    meta.write_int(0)  # First type.
    meta.write_int(0)  # Script count.
    meta.write_int(0)  # External reference count.
    meta.write_string_to_null("")
    metadata = meta.bytes
    data_offset = (20 + len(metadata) + 15) & ~15
    path.write_bytes(struct.pack(">4I", len(metadata), data_offset + len(data), 17, data_offset)
                     + bytes(4) + metadata + bytes(data_offset - 20 - len(metadata)) + data)


class SceneIndexTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.data = self.root / "Cuphead_Data"
        self.data.mkdir()
        (self.data / "globalgamemanagers").write_bytes(b"fixture")
        (self.data / "level1").write_bytes(b"placeholder")

    def test_scene_order_preserves_missing_level(self):
        tree = {"scenes": ["Assets/Scenes/Z.unity", r"Assets\Scenes\A.unity"],
                "m_AuthToken": "not-in-output"}
        result = create_index(self.root, loader=fake_loader({"globalgamemanagers": [tree]}))
        self.assertEqual(result["scenes"], [
            {"build_index": 0, "scene_path": "Assets/Scenes/Z.unity", "serialized_level": None},
            {"build_index": 1, "scene_path": "Assets/Scenes/A.unity", "serialized_level": "level1"},
        ])
        self.assertNotIn("not-in-output", json.dumps(result))
        self.assertEqual(select_scene(result, "assets/scenes/a.unity", require_level=True)["build_index"], 1)
        with self.assertRaisesRegex(StageIndexError, "not present"):
            select_scene(result, "0", require_level=True)
        with self.assertRaises(StageIndexError):
            select_scene(result, "A")
        with self.assertRaisesRegex(StageIndexError, "no unique"):
            select_scene(result, "9")

    def test_ambiguous_metadata_fails(self):
        tree = {"scenes": ["Assets/Scenes/Tutorial.unity"]}
        with self.assertRaisesRegex(StageIndexError, "exactly one"):
            create_index(self.data, loader=fake_loader({"globalgamemanagers": [tree, tree]}))
        with self.assertRaisesRegex(StageIndexError, "exactly one"):
            create_index(self.data, loader=fake_loader({}))
        with self.assertRaisesRegex(StageIndexError, "one recognized"):
            scene_entries({**tree, "m_Scenes": tree["scenes"]})
        with self.assertRaisesRegex(StageIndexError, "duplicate scene"):
            scene_entries({"scenes": [tree["scenes"][0], "assets/scenes/tutorial.UNITY"]})
        with self.assertRaisesRegex(StageIndexError, "editor-style"):
            scene_entries({"m_Scenes": [{"path": tree["scenes"][0], "enabled": False}]})

    def test_unsafe_paths_and_symlink_fail(self):
        for bad in ("../foo.unity", "Assets/../../foo.unity", "/foo.unity",
                    "C:/foo.unity", r"\\server\foo.unity", "Assets//foo.unity",
                    "foo\x00.unity", "Assets/ . /foo.unity"):
            with self.subTest(bad=bad), self.assertRaises(StageIndexError):
                scene_entries({"scenes": [bad]})
        file = self.data / "level1"
        file.unlink()
        if hasattr(os, "symlink"):
            try:
                file.symlink_to(self.data / "globalgamemanagers")
            except OSError:
                self.skipTest("file symlinks unavailable")
            with self.assertRaisesRegex(StageIndexError, "not a link"):
                create_index(self.data, loader=fake_loader({
                    "globalgamemanagers": [{"scenes": ["Assets/A.unity", "Assets/B.unity"]}],
                }))

    def test_subprocess_reads_real_unitypy_serialized_fixture(self):
        try:
            import UnityPy  # noqa: F401
        except ImportError:
            self.skipTest("UnityPy optional for this binary fixture")
        make_serialized_settings(self.data / "globalgamemanagers",
                                 ["Assets/Scenes/Z.unity", "Assets/Scenes/A.unity"])
        script = Path(__file__).with_name("cuphead_stage_index.py")
        args = [sys.executable, str(script), str(self.root)]
        valid = subprocess.run([*args, "--scene", "1", "--require-level"], text=True,
                               capture_output=True, timeout=20)
        self.assertEqual(valid.returncode, 0, valid.stderr)
        self.assertEqual(json.loads(valid.stdout)["scene"], {
            "build_index": 1, "scene_path": "Assets/Scenes/A.unity", "serialized_level": "level1"})
        invalid = subprocess.run([*args, "--scene", "0", "--require-level"], text=True,
                                 capture_output=True, timeout=20)
        self.assertEqual(invalid.returncode, 1)
        self.assertIn("not present", invalid.stderr)
