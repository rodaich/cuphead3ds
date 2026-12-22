"""Stage graph regressions, with a real synthetic Unity 2017 binary path."""
import json
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace

try:
    from .cuphead_stage_graph import StageIndexError, stage_graph, script_header, RELEASE_ROOT_ORDER_ABSENT
    from .test_stage_index import make_serialized_settings
except ImportError:
    from cuphead_stage_graph import StageIndexError, stage_graph, script_header, RELEASE_ROOT_ORDER_ABSENT
    from test_stage_index import make_serialized_settings


def ptr(path_id, file_id=0):
    return {"m_FileID": file_id, "m_PathID": path_id}


def tiny_objects():
    return [
        (1, "GameObject", {"m_Name": "Fixture", "m_Component": [
            {"component": ptr(2)}, {"component": ptr(3)}
        ]}),
        (2, "Transform", {"m_GameObject": ptr(1), "m_Father": ptr(0), "m_Children": [],
                          "m_LocalPosition": {"x": 3.5, "y": 2.0, "z": 0.0}}),
        (3, "BoxCollider2D", {"m_GameObject": ptr(1), "m_Material": ptr(2, file_id=1),
                              "m_IsTrigger": False, "m_Size": {"x": 2.0, "y": 3.0},
                              "never_emit_a_blob": b"not exportable"}),
    ]


def fixture_loader(rows, *, external="archive:/CAB-demo/sharedassets1.assets",level_name="level1"):
    serialized = SimpleNamespace(name=level_name,
                                 externals=[SimpleNamespace(path=external, guid=bytes(range(16)), type=0)])
    level = []
    for pid, kind, tree in rows:
        level.append(SimpleNamespace(path_id=pid, type=SimpleNamespace(name=kind), assets_file=serialized,
                                     parse_as_dict=lambda t=tree: t))
    settings = SimpleNamespace(type=SimpleNamespace(name="BuildSettings"),
                               parse_as_dict=lambda: {"scenes": ["Assets/Z.unity", "Assets/A.unity"]})

    def loader(path):
        return SimpleNamespace(objects=[settings] if Path(path).name == "globalgamemanagers" else level)

    return loader


def make_level(path):
    from UnityPy.helpers.Tpk import get_typetree_node
    from UnityPy.helpers.TypeTreeHelper import write_typetree
    from UnityPy.helpers.UnityVersion import UnityVersion
    from UnityPy.streams import EndianBinaryWriter

    def default(node):
        if node.m_Type == "string":
            return ""
        if node.m_Type == "bool":
            return False
        if node.m_Children and node.m_Children[0].m_Type == "Array":
            return []
        if node.m_Children:
            return {child.m_Name: default(child) for child in node.m_Children}
        return 0

    version = "2017.4.40f1"
    data = EndianBinaryWriter(endian="<")
    meta = EndianBinaryWriter(endian="<")
    classes = (1, 4, 61)
    meta.write_string_to_null(version)
    meta.write_int(19)
    meta.write_boolean(False)
    meta.write_int(len(classes))
    for cid in classes:
        meta.write_int(cid)
        meta.write_boolean(False)
        meta.write_short(-1)
        meta.write(bytes(16))
    meta.write_int(len(classes))
    for idx, (cid, (pid, _, tree)) in enumerate(zip(classes, tiny_objects())):
        data.align_stream(16)
        offset = data.Position
        node = get_typetree_node(cid, UnityVersion.from_str(version))
        values = default(node) | tree
        write_typetree(values, node, data)
        meta.align_stream()
        meta.write_long(pid)
        meta.write_u_int(offset)
        meta.write_u_int(data.Position - offset)
        meta.write_int(idx)
    meta.write_int(0)  # Script count.
    meta.write_int(1)  # External table.
    meta.write_string_to_null("")
    meta.write(bytes(range(16)))
    meta.write_int(0)
    meta.write_string_to_null("archive:/CAB-demo/sharedassets1.assets")
    meta.write_string_to_null("")
    metadata, payload = meta.bytes, data.bytes
    offset = (20 + len(metadata) + 15) & ~15
    path.write_bytes(struct.pack(">4I", len(metadata), offset + len(payload), 17, offset)
                     + bytes(4) + metadata + bytes(offset - 20 - len(metadata)) + payload)


class StageGraphTests(unittest.TestCase):
    def test_mono_header_uses_serialized_abi_not_parser_version_repr(self):
        try:
            from UnityPy.helpers import Tpk
        except ImportError:
            self.skipTest("UnityPy is not installed")
        decoded = {"m_GameObject": ptr(11), "m_Script": ptr(12, 1), "m_Enabled": 1,
                   "unverified_payload": 77}
        obj = SimpleNamespace(assets_file=SimpleNamespace(unity_version="2017.4.40f1"),
                              read_typetree=lambda **kwargs: decoded)
        # Older UnityPy uses a tuple. Newer UnityVersion exposes fields and
        # its string rendering does not necessarily represent every field.
        current = SimpleNamespace(major=2017, minor=4, build=40, type_number=1,
                                  type=SimpleNamespace(name="f"))
        for version in ((2017, 4, 40, 1), current):
            with self.subTest(version=version), patch.object(Tpk, "get_typetree_node") as schema:
                obj.version = version
                self.assertEqual(script_header(obj), {k:v for k,v in decoded.items()
                                                     if k != "unverified_payload"})
                self.assertIs(schema.call_args.args[1], version)
        for file_version, version in (("2018.4.40f1", current), ("2017.4.40p1", current),
                                      ("2017.4.40p1", (2017, 4, 40, 1)),
                                      ("2017.4.40f1", (2017, 4, 39, 1)),
                                      ("2017.4.40f1", (2017, 4, 40, True))):
            with self.subTest(file_version=file_version, version=version), patch.object(
                    Tpk, "get_typetree_node") as schema:
                obj.assets_file.unity_version, obj.version = file_version, version
                with self.assertRaisesRegex(ValueError, "header ABI"):
                    script_header(obj)
                schema.assert_not_called()

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.data = self.root / "Cuphead_Data"
        self.data.mkdir()
        (self.data / "globalgamemanagers").write_bytes(b"fixture")
        (self.data / "level1").write_bytes(b"fixture")

    def test_pointer_namespaces_and_fields(self):
        result = stage_graph(self.root, "1", loader=fixture_loader(tiny_objects()))
        self.assertEqual(result["transform_roots"], [2])
        self.assertTrue(result["summary"]["local_closed"])
        self.assertFalse(result["summary"]["fully_closed"])
        self.assertEqual(result["summary"]["reference_status"],
                         {"null": 1, "resolved_local": 4, "unresolved_external": 1})
        collider = result["objects"][2]
        self.assertEqual(collider["fields"]["m_Size"], {"x": 2.0, "y": 3.0})
        self.assertNotIn("never_emit_a_blob", collider["fields"])
        edge = next(r for r in collider["references"] if r["field"] == "/m_Material")
        self.assertEqual(edge["status"], "unresolved_external")
        self.assertNotIn("target_type", edge)  # path 2 exists only in the local namespace!
        self.assertEqual(result["external_files"][0]["guid"], bytes(range(16)).hex())

    def test_scene_zero_camera_render_words_stay_private(self):
        (self.data / "level0").write_bytes(b"fixture")
        values={"m_GameObject":ptr(1),"m_ClearFlags":2,"m_TargetDisplay":0,"m_TargetTexture":ptr(0),
                "m_BackGroundColor":{"r":0.25,"g":0.5,"b":0.75,"a":1.0},
                "m_NormalizedViewPortRect":{"x":0.0,"y":0.0,"width":1.0,"height":1.0}}
        items=tiny_objects()
        items[0][2]["m_Component"].append({"component":ptr(4)})
        items.append((4,"Camera",values))
        loader=fixture_loader(items,level_name="level0")
        private={}
        public=stage_graph(self.root,"0",loader=loader,private_boot_camera_render=private)
        self.assertEqual(private,{("level0",4):(2,0,0,0,0,0x3e800000,0x3f000000,0x3f400000,
                                                0x3f800000,0,0,0x3f800000,0x3f800000)})
        cam=next(row for row in public["objects"] if row["type"]=="Camera")
        self.assertNotIn("m_BackGroundColor",cam["fields"])
        self.assertNotIn("m_NormalizedViewPortRect",cam["fields"])
        with self.assertRaises(StageIndexError):
            stage_graph(self.root,"1",loader=loader,private_boot_camera_render={})

    def test_cycle_missing_and_malformed_refs_are_not_closed(self):
        items = tiny_objects()
        items[1][2]["m_Father"] = ptr(2)
        items[1][2]["m_Children"] = [ptr(2), ptr(123)]
        items[2][2]["other"] = ptr(3, file_id=9)
        items[2][2]["bad/key~"] = ptr("3")
        graph = stage_graph(self.root, "Assets/A.unity", loader=fixture_loader(items))
        self.assertEqual(graph["transform_roots"], [])
        self.assertIn("transform_parent_cycle", {issue["issue"] for issue in graph["graph_issues"]})
        self.assertEqual(graph["summary"]["reference_status"]["unresolved_local"], 1)
        self.assertEqual(graph["summary"]["reference_status"]["invalid_file_id"], 1)
        self.assertFalse(graph["summary"]["local_closed"])
        self.assertIn("/bad~1key~0", [r["field"] for r in graph["objects"][2]["references"]])

    def test_unity_default_resource_requires_exact_guid_and_local_file(self):
        path = self.data / "Resources" / "unity default resources"
        path.parent.mkdir()
        path.write_bytes(b"fixture")
        base = fixture_loader(tiny_objects(), external="library/unity default resources")
        edge = base(str(self.data / "level1")).objects[0].assets_file.externals[0]
        source = SimpleNamespace(name=path.name)
        material = SimpleNamespace(path_id=2, assets_file=source,
                                   type=SimpleNamespace(name="Material"))

        def load(name):
            if Path(name) == path:
                return SimpleNamespace(file=source, objects=[material])
            return base(name)

        def unresolved():
            return stage_graph(self.root, "1", loader=load, resolve_externals=True)["summary"]["unresolved_references"]

        self.assertEqual(unresolved(), 1)
        edge.guid = bytes.fromhex("00000000000000000e00000000000000")
        self.assertEqual(unresolved(), 0)
        edge.path = "../Resources/unity default resources"
        self.assertEqual(unresolved(), 1)
        edge.path = "library/unity default resources"
        path.unlink()
        self.assertEqual(unresolved(), 1)
        path.symlink_to(self.data / "level1")
        self.assertEqual(unresolved(), 1)

    def test_opt_in_exact_external_file_and_namespace(self):
        external_path = self.data / "sharedassets1.assets"
        external_path.write_bytes(b"fixture")
        base_loader = fixture_loader(tiny_objects(), external=external_path.name)
        level = base_loader(str(self.data / "level1"))
        level.objects[0].assets_file.externals[0].guid = bytes(16)
        external_file = SimpleNamespace(name=external_path.name)
        ext = SimpleNamespace(path_id=2, assets_file=external_file,
                              type=SimpleNamespace(name="PhysicsMaterial2D"))
        opens = []

        def load(path):
            if Path(path).resolve() == external_path.resolve():
                opens.append(path)
                return SimpleNamespace(file=external_file, objects=[ext])
            return base_loader(path)

        default = stage_graph(self.root, "1", loader=load)
        self.assertEqual(default["summary"]["unresolved_references"], 1)
        self.assertEqual(opens, [])
        enabled = stage_graph(self.root, "1", loader=load, resolve_externals=True)
        self.assertEqual(enabled["summary"]["reference_status"]["resolved_external"], 1)
        self.assertEqual(enabled["external_targets"], [{"path_id": 2, "target_file": external_path.name,
                                                         "target_type": "PhysicsMaterial2D"}])
        self.assertFalse(enabled["summary"]["fully_closed"], enabled)
        self.assertEqual(len(opens), 1)
        level.objects[0].assets_file.externals[0].guid = b"x" * 16
        reject = stage_graph(self.root, "1", loader=load, resolve_externals=True)
        edge = next(x for x in reject["objects"][2]["references"] if x["field"] == "/m_Material")
        self.assertEqual(edge["reason"], "unverified_external_guid_or_type")
        self.assertEqual(len(opens), 1)

    def test_mono_script_header_keeps_link_but_does_not_claim_full_graph(self):
        loader = fixture_loader(tiny_objects() + [(4, "MonoBehaviour", {})])
        level = loader(str(self.data / "level1"))
        mono = level.objects[-1]
        def stripped():
            raise ValueError("script-specific tree stripped")
        mono.parse_as_dict = stripped
        def fixed_loader(path):
            return level if Path(path).name == "level1" else loader(path)
        with patch(stage_graph.__module__ + ".script_header",
                   return_value={"m_Script": ptr(812, 1), "m_GameObject": ptr(1), "m_Enabled": 1}):
            result = stage_graph(self.root, "1", loader=fixed_loader)
        self.assertEqual(result["summary"]["script_header_only"], 1)
        self.assertFalse(result["summary"]["fully_closed"], result)
        script = result["objects"][-1]
        self.assertEqual(script["status"], "script_header")
        self.assertEqual(script["references"][0]["path_id"], 812)

    def test_error_and_duplicate_object(self):
        items = tiny_objects()
        with self.assertRaisesRegex(StageIndexError, "duplicate local Unity path ID"):
            stage_graph(self.root, "1", loader=fixture_loader([*items, items[0]]))
        items[1][2]["m_LocalPosition"]["x"] = float("nan")
        graph = stage_graph(self.root, "1", loader=fixture_loader(items))
        self.assertEqual(graph["summary"]["typetree_errors"], 1)
        self.assertFalse(graph["summary"]["fully_closed"])
        json.dumps(graph, allow_nan=False)

    def test_cli_real_unitypy_file_and_strict_mode(self):
        try:
            import UnityPy  # noqa: F401
        except ImportError:
            self.skipTest("UnityPy optional for this binary fixture")
        make_serialized_settings(self.data / "globalgamemanagers",
                                 ["Assets/Z.unity", "Assets/A.unity"])
        make_level(self.data / "level1")
        cmd = [sys.executable, str(Path(__file__).with_name("cuphead_stage_graph.py")),
               str(self.root), "--scene", "assets/a.unity"]
        valid = subprocess.run(cmd, text=True, capture_output=True, timeout=20)
        self.assertEqual(valid.returncode, 0, valid.stderr)
        report = json.loads(valid.stdout)
        # UnityPy file handles are scoped to the finished subprocess, so
        # cleanup can also remove these files on Windows.
        tr=next(row for row in report["objects"] if row["type"]=="Transform")
        self.assertNotIn("m_RootOrder",tr["fields"])
        self.assertEqual(tr.get("root_order_storage"),RELEASE_ROOT_ORDER_ABSENT)
        self.assertEqual(report["summary"]["types"], {"BoxCollider2D": 1, "GameObject": 1, "Transform": 1})
        self.assertEqual(report["transform_roots"], [2])
        self.assertEqual(report["objects"][2]["fields"]["m_Size"], {"x": 2.0, "y": 3.0})
        self.assertTrue(report["summary"]["local_closed"], report)
        strict = subprocess.run([*cmd, "--require-closed", "--summary-only"],
                                text=True, capture_output=True, timeout=20)
        self.assertEqual(strict.returncode, 2, strict.stderr)
        self.assertNotIn("external_files", json.loads(strict.stdout))
        self.assertIn("unresolved", strict.stderr)
