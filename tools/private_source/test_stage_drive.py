import hashlib
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from stage_drive import InputError, parse_manifest, stage, DriveRedirect


CONTENT = b"test data"
ROW = {"path": "Test_Data/Managed/sample.dll", "id": "synthetic_file_id", "size": len(CONTENT),
       "sha256": hashlib.sha256(CONTENT).hexdigest()}


class Response(io.BytesIO):
    def __init__(self, data, media="application/octet-stream"):
        super().__init__(data)
        self.headers = {"Content-Type": media}


class DriveStagingTests(unittest.TestCase):
    def test_private_tree_and_flat_selection(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            for prefix, names, leaf in ((None, (), ROW["path"]),
                                        ("Test_Data/Managed", ("sample.dll",), "sample.dll")):
                out = path/("flat" if prefix else "tree")
                self.assertEqual(stage([ROW], out, prefix, names, opener=lambda _: Response(CONTENT)),
                                 (1, len(CONTENT)))
                self.assertEqual((out/leaf).read_bytes(), CONTENT)

    def test_failed_download_never_publishes_partial_tree(self):
        for response in (lambda _: Response(CONTENT[:-1]), lambda _: Response(CONTENT+b"X"),
                         lambda _: Response(b"x"*len(CONTENT)),
                         lambda _: Response(CONTENT, "text/html")):
            with self.subTest(response=response), TemporaryDirectory() as tmp:
                out = Path(tmp)/"tree"
                with self.assertRaises(InputError):
                    stage([ROW], out, opener=response)
                self.assertFalse(out.exists())
                self.assertFalse(list(Path(tmp).iterdir()))

    def test_rejects_traversal_and_case_duplicates(self):
        for name in ("../escape", "/absolute", "a//b", "f\\name", "C:drive", "a/./b",
                     "a\x00b", "a/../child", "a/b."):
            with self.subTest(name=name), self.assertRaises(InputError):
                parse_manifest({"version": 1, "files": [dict(ROW, path=name)]})
        for duplicate in (ROW["path"].upper(), ROW["path"]+"/other"):
            with self.assertRaises(InputError):
                parse_manifest({"version": 1, "files": [ROW, dict(ROW, path=duplicate)]})

    def test_rejects_incomplete_selection_and_existing_output(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp)/"tree"
            with self.assertRaises(InputError):
                stage([ROW], out, "Test_Data/Managed", ("missing.dll",), opener=lambda _: Response(CONTENT))
            out.mkdir()
            with self.assertRaises(InputError):
                stage([ROW], out, opener=lambda _: Response(CONTENT))

    def test_rejects_foreign_redirect_before_network(self):
        from urllib.request import Request
        for url in ("http://drive.google.com/test", "https://drive.google.com.example.com/test",
                    "https://user:pass@drive.google.com/test"):
            with self.assertRaises(InputError):
                DriveRedirect().redirect_request(Request("https://drive.usercontent.google.com/"),
                                                 None, 302, None, {}, url)


if __name__ == "__main__":
    unittest.main()
