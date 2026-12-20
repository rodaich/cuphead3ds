import json
import pathlib
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from tools.cuphead_builder.cuphead_deep_scan import _resolve_il_operand, discover_unity_containers, scan_unity_containers, scan_managed_assemblies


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


    def test_exports_full_typetree_with_binary_descriptors(self):
        class FakeObject:
            type = SimpleNamespace(name="GameObject")
            path_id = 77

            def read(self):
                return SimpleNamespace(m_Name="CupheadRoot")

            def peek_name(self):
                return "CupheadRoot"

            def read_typetree(self):
                return {"m_Name": "CupheadRoot", "m_Enabled": True, "m_Raw": b"abc"}

        with tempfile.TemporaryDirectory() as tmp:
            data = pathlib.Path(tmp) / "Cuphead_Data"
            bundles = data / "StreamingAssets" / "AssetBundles"
            bundles.mkdir(parents=True)
            (data / "level0").write_bytes(b"serialized")
            output = pathlib.Path(tmp) / "audit"
            output.mkdir()
            fake_environment = SimpleNamespace(objects=[FakeObject()])
            with patch("tools.cuphead_builder.cuphead_deep_scan.UnityPy.load", return_value=fake_environment):
                result = scan_unity_containers(data, bundles, output)
            dump = output / "CUPHEAD-UNITY-TYPETREES.jsonl"
            self.assertEqual(result["typetree_dump"], dump.name)
            record = json.loads(dump.read_text(encoding="utf-8").splitlines()[0])
            self.assertEqual(record["path_id"], 77)
            self.assertEqual(record["typetree"]["m_Name"], "CupheadRoot")
            self.assertEqual(record["typetree"]["m_Raw"]["__binary_length__"], 3)
            self.assertEqual(len(record["typetree"]["m_Raw"]["__sha256__"]), 64)


    def test_exports_script_pointer_external_table_entry(self):
        class ScriptComponent:
            type = SimpleNamespace(name="MonoBehaviour")
            path_id = 91
            assets_file = SimpleNamespace(
                name="CAB-player",
                externals=[SimpleNamespace(path="wrong.assets"),
                           SimpleNamespace(path="archive:/CAB-scripts/CAB-scripts")],
            )

            def read(self):
                return SimpleNamespace(m_Name="")

            def read_typetree(self):
                return {"m_Script": {"m_FileID": 2, "m_PathID": 5}}

        with tempfile.TemporaryDirectory() as tmp:
            data = pathlib.Path(tmp) / "Cuphead_Data"
            bundles = data / "StreamingAssets" / "AssetBundles"
            bundles.mkdir(parents=True)
            (bundles / "atlas_player").write_bytes(b"bundle")
            out = pathlib.Path(tmp) / "audit"
            out.mkdir()
            with patch("tools.cuphead_builder.cuphead_deep_scan.UnityPy.load",
                       return_value=SimpleNamespace(objects=[ScriptComponent()])):
                result = scan_unity_containers(data, bundles, out)
            component = result["scene_graph"]["script_components"][0]
            self.assertEqual(component["serialized_file"], "CAB-player")
            self.assertEqual(component["script_external_path"], "archive:/CAB-scripts/CAB-scripts")
            self.assertEqual(component["script_path_id"], 5)



class SelectiveManagedScanTests(unittest.TestCase):
    def test_exact_direct_child_without_scanning_dependencies(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp)
            managed=root/"Managed"
            (managed/"nested").mkdir(parents=True)
            for name in ("Assembly-CSharp.dll","other.dll","nested/Assembly-CSharp.dll"):
                (managed/name).write_bytes(name.encode("ascii"))
            with patch("tools.cuphead_builder.cuphead_deep_scan.dnfile",None):
                result=scan_managed_assemblies(managed,root,assembly_filename="Assembly-CSharp.dll")
                self.assertEqual([row["file"] for row in result["assemblies"]],["Assembly-CSharp.dll"])
                full=scan_managed_assemblies(managed,root)
                self.assertEqual(len(full["assemblies"]),3)
                for name in ("nested/Assembly-CSharp.dll","../Assembly-CSharp.dll","C:Assembly-CSharp.dll"):
                    with self.subTest(name=name), self.assertRaises(ValueError):
                        scan_managed_assemblies(managed,root,assembly_filename=name)
                missing=scan_managed_assemblies(managed,root,assembly_filename="missing.dll")
                self.assertFalse(missing["assemblies"])
                self.assertTrue(missing["errors"])


class MethodSpecMetadataTests(unittest.TestCase):
    def operand(self, scope_row):
        link = lambda table, row: SimpleNamespace(table=SimpleNamespace(name=table), row=row)
        owner = SimpleNamespace(TypeNamespace="TestEngine", TypeName="Owner",
                                 ResolutionScope=link("AssemblyRef",scope_row))
        member = SimpleNamespace(Name="GenericMethod", Signature=SimpleNamespace(value=b"\x30\x01\x00\x1e\x00"),
                                  Class=link("TypeRef",owner))
        spec = SimpleNamespace(Method=link("MemberRef",member), Instantiation=SimpleNamespace(value=b"\x0a\x01\x12\x04"))
        pe = SimpleNamespace(net=SimpleNamespace(mdtables=SimpleNamespace(MethodSpec=SimpleNamespace(rows=[spec]))))
        return _resolve_il_operand(pe, SimpleNamespace(table=43,rid=1))

    def test_methodspec_retains_unsigned_scope_and_exact_key_bytes(self):
        unsigned = self.operand(SimpleNamespace(Name="UnsignedModule",PublicKey=None))
        self.assertEqual(unsigned["scope_public_key_token"],"")
        self.assertEqual(unsigned["scope_assembly"],"UnsignedModule")
        self.assertEqual(unsigned["declaring_symbol"],"TestEngine.Owner::GenericMethod")
        self.assertEqual(unsigned["instantiation_hex"],"0a011204")
        key = bytes.fromhex("0123456789abcdef")
        signed = self.operand(SimpleNamespace(Name="SignedModule",PublicKey=SimpleNamespace(value=key)))
        self.assertEqual(signed["scope_public_key_token"],key.hex())
        self.assertEqual(signed["signature_hex"],"3001001e00")

    def test_unresolved_assemblyref_does_not_look_unsigned(self):
        unresolved = self.operand(None)
        self.assertNotIn("scope_public_key_token",unresolved)
        self.assertNotIn("scope_assembly",unresolved)
        self.assertNotIn("declaring_symbol",unresolved)


if __name__ == "__main__":
    unittest.main()
