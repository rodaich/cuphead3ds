"""Host contract test with official libctru loader and Citro3D headers."""
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

from tools.cuphead_builder import cuphead_opening_pica_vertex as p
from tools.cuphead_builder.test_cuphead_opening_pica_vertex import fixture


class VertexGpu(unittest.TestCase):
    @unittest.skipUnless(all(os.environ.get(x) for x in (
        "CUPHEAD_PICASSO", "CUPHEAD_CTRU_SRC", "CUPHEAD_CITRO_SRC")) and shutil.which("cc"),
        "complete SDK test inputs unavailable")
    def test_sdk_loader_uniform_order_and_program_lifetime(self):
        native = Path(__file__).with_name("native")
        ctru = Path(os.environ["CUPHEAD_CTRU_SRC"]) / "libctru"
        citro = Path(os.environ["CUPHEAD_CITRO_SRC"])
        asm, uniforms = p.emit_vertex(*fixture())
        raw = p.assemble(asm, os.environ["CUPHEAD_PICASSO"])
        with TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            pack = tmp / "pack.c"
            pack.write_bytes(p.emit_private_pack([(raw, uniforms)] * 3))
            result = tmp / "gpu"
            common = ["cc", "-std=gnu11", "-ffunction-sections", "-fdata-sections",
                      "-isystem", str(ctru / "include"), "-isystem", str(citro / "include")]
            sdk_objects = []
            for filename in ("shbin.c", "shaderProgram.c"):
                obj = tmp / (filename + ".o")
                # The pinned SDK has its own integer-shift implementation; UBSan
                # below covers this project's adapter rather than instrumenting SDK code.
                subprocess.run([*common, "-c", str(ctru / "source/gpu" / filename),
                                "-o", str(obj)], check=True)
                sdk_objects.append(str(obj))
            subprocess.run([*common, "-fsanitize=undefined", "-fno-sanitize-recover=undefined",
                "-Wall", "-Wextra", "-Werror", "-I", str(native),
                str(native / "cuphead_opening_vertex_gpu.c"),
                str(native / "cuphead_opening_vertex_pack.c"),
                str(native / "cuphead_opening_vertex_gpu_test.c"), str(pack),
                *sdk_objects, "-Wl,--gc-sections", "-o", str(result)], check=True)
            subprocess.run([str(result)], check=True)
