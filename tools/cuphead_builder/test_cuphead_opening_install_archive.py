import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

from . import cuphead_opening_install_archive as archive


def listing(values):
    return "Type = zip\n----------\n"+ "\n\n".join(
        f"Path = {path}\nSize = {size}\n{fields}" for path,size,fields in values)


def fixture():
    return [("/".join(("Demo", "Cuphead_Data", *parts)),8,"Encrypted = -\nAttributes = A_ -rw-r--r--")
            for parts in sorted(archive.REQUIRED)]


class OpeningInstallArchiveTests(unittest.TestCase):
    def test_select_unity_data_and_ignore_player(self):
        rows=fixture()+[
            ("Demo/Cuphead.exe",4,""),("Demo/Steam_api.dll",4,""),
            ("Demo/Cuphead_Data/sharedassets1.assets.resS",4,""),
            ("Demo/Cuphead_Data/resources.resource",4,""),
            ("Demo/Cuphead_Data/Managed/Rewired_Core.dll",4,""),
            ("Demo/Cuphead_Data/StreamingAssets/AssetBundles/atlas_title",4,""),
        ]
        root,selected=archive.archive_inputs(listing(rows))
        self.assertEqual(root,("Demo","Cuphead_Data"))
        self.assertEqual({row[1] for row in selected},{p for p,_,_ in rows if p.startswith("Demo/Cuphead_Data/")
                         and "StreamingAssets" not in p})
    def test_refuse_ambiguous_or_unsupported_selected_rows(self):
        original=fixture()
        for bad in (
            original+[(original[0][0].replace("Demo","Second"),8,"")],
            original+[original[0]],
            original[1:],
            [(p,s,"Encrypted = +") for p,s,_ in original],
            [(p,s,"Attributes = A_ lrwxrwxrwx") for p,s,_ in original],
            original+[("Demo/Cuphead_Data/Managed",0,"Folder = +\nAttributes = D_ drwx------\nReparse Point = nonempty")],
        ):
            with self.subTest(rows=len(bad)), self.assertRaises(archive.StageError):
                archive.archive_inputs(listing(bad))
    def test_html_response_fails_before_extraction(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            f=path/"input"; f.write_bytes(b"<!doctype html>")
            with self.assertRaisesRegex(archive.StageError,"response_not_archive"):
                archive.stage(f,path/"output",seven="not-a-tool")
            self.assertFalse((path/"output").exists())
    @unittest.skipUnless(shutil.which("7z") or shutil.which("7zz"),"7-Zip unavailable")
    def test_real_zip_extracts_data_without_executable(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            f=path/"input.archive"
            contents={p:b"sample00" for p,_,_ in fixture()}
            with zipfile.ZipFile(f,"w",zipfile.ZIP_DEFLATED) as z:
                for p,b in contents.items():
                    z.writestr(p,b)
                z.writestr("Demo/Cuphead.exe",b"synthetic")
            out=path/"output"
            archive.stage(f,out,seven=shutil.which("7z") or shutil.which("7zz"))
            self.assertEqual({p.relative_to(out).as_posix():p.read_bytes() for p in out.rglob("*") if p.is_file()},
                             {p.removeprefix("Demo/"):b for p,b in contents.items()})


    @unittest.skipUnless(shutil.which("7z") or shutil.which("7zz"),"7-Zip unavailable")
    def test_real_solid_7z_explicit_parent_directories(self):
        seven=shutil.which("7z") or shutil.which("7zz")
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            for name,_,_ in fixture():
                member=path/name
                member.parent.mkdir(parents=True,exist_ok=True)
                member.write_bytes(b"12345678")
            (path/"Demo"/"Cuphead.exe").write_bytes(b"synthetic")
            f=path/"input.archive"
            subprocess.run([seven,"a","-t7z","-ms=on",str(f),"Demo"],cwd=path,
                           stdout=subprocess.DEVNULL,check=True)
            out=path/"output"
            archive.stage(f,out,seven=seven)
            self.assertTrue((out/"Cuphead_Data"/"level0").is_file())
            self.assertFalse((out/"Cuphead.exe").exists())
