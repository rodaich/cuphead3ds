import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.cuphead_builder.cuphead_opening_fragment_constants import emit_routes,fragment_routes
from tools.cuphead_builder.test_cuphead_opening_unity_constants import fixture,vec


class OpeningFragmentConstants(unittest.TestCase):
    def binding(self):
        authored,shader,reg,_=fixture(vec(3,0),vec(4,16))
        authored["progFragment"]=authored.pop("progVertex")
        authored["progFragment"]["m_SubPrograms"][0].update(m_TextureParams=[],m_VectorParams=[])
        tree={"m_ParsedForm":{"m_SubShaders":[{"m_Passes":[authored]*3}]}}
        plan=dict(outputs={0:{"lanes":{0:0,1:1,2:0,3:1}}},sample_sites=[],
                  nodes=[("constant",1,0,0),("constant",1,1,0),("constant",12,0,0)])
        return tree,[{"progFragment":[shader]}]*3,[{"progFragment":[reg]}]*3,[[{"plan":plan}]]*3,(
            "a","first","grain","b","c","d","e")

    def test_pixel_routes_exact_live_abi_and_stage(self):
        case=self.binding()
        first=fragment_routes(*case)[0]
        self.assertEqual([(r["variable"],r["material_key"]) for r in first],[("first",1),("second",None)])
        self.assertEqual([r["vector"] for r in first],[0,1])
        case[2][0]["progFragment"][0]["sha256"]="different"
        with self.assertRaises(ValueError): fragment_routes(*case)

    @unittest.skipUnless(shutil.which("cc"),"C compiler unavailable")
    def test_transactional_pixel_pack(self):
        native=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as d:
            tmp=Path(d)
            (tmp/"routes.c").write_bytes(emit_routes(fragment_routes(*self.binding())))
            (tmp/"main.c").write_text(r'''
#include <assert.h>
#include <string.h>
#include "cuphead_opening_fragment_constants.h"
static uint32_t epoch=1;
static int invalidate;
static unsigned char receiver;
const CupOpeningMaterialKey cup_original_opening_material_keys[7]={[1]={0,0,1}};
uint32_t cup_rt_generation(void) { return 2; }
static uint32_t active(void *ctx) { (void)ctx; return epoch; }
static int external(void *ctx,uint32_t pass,const char *cb,const char *var,uint32_t offset,uint32_t *out) {
    (void)ctx;
    assert(pass==2 && !strcmp(cb,"buffer") && !strcmp(var,"second") && offset==0);
    if (invalidate) ++epoch;
    *out=0x3f800000;
    return 1;
}
int main(void) {
    CupOpeningMaterial mat={.material=&receiver,.keys={[1]=&receiver},.sealed=1,
                            .generation=2,.epoch=1,.values={[1]={0x80000000}},.written=2};
    CupOpeningFragmentWord positions[]={{1,0,0},{1,1,0}};
    const CupOpeningFragmentPass program={.constants=positions,.constant_count=2};
    const CupOpeningFragmentConstants *r=cup_original_opening_fragment_constants+2;
    uint32_t out[]={7,8};
    assert(!cup_opening_pack_fragment_constants(&program,r,&mat,2,1,active,0,0,out,2));
    assert(out[0]==7 && out[1]==8);
    positions[1].slot=7;
    assert(!cup_opening_pack_fragment_constants(&program,r,&mat,2,1,active,external,0,out,2));
    positions[1].slot=1;
    invalidate=1;
    assert(!cup_opening_pack_fragment_constants(&program,r,&mat,2,1,active,external,0,out,2));
    assert(out[0]==7 && out[1]==8);
    invalidate=0;epoch=1;
    assert(cup_opening_pack_fragment_constants(&program,r,&mat,2,1,active,external,0,out,2));
    assert(out[0]==0x80000000 && out[1]==0x3f800000);
    return 0;
}
''',encoding="ascii")
            binary=tmp/"test"
            subprocess.run(["cc","-std=c11","-Werror","-Wall","-Wextra",*([] if os.name=="nt" else ["-fsanitize=undefined"]),
                           "-I",str(native),str(native/"cuphead_opening_fragment_constants.c"),
                           str(tmp/"routes.c"),str(tmp/"main.c"),"-o",str(binary)],check=True)
            subprocess.run([str(binary)],check=True)
