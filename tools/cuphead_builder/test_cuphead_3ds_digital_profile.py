import unittest

from tools.cuphead_builder import cuphead_3ds_digital_profile as module


class DigitalProfileTests(unittest.TestCase):
    def test_preserves_signed_id_and_explicit_physical_alias(self):
        defs=(("ActionSouth",2),("UiSouth",-1),("Unused",99))
        p=module.compile_profile(defs,{"UiSouth":"B","ActionSouth":"B"},("UiSouth","ActionSouth"))
        self.assertEqual(p.rows,((2,"B"),(0xffffffff,"B")))
        src=module.emit(p)
        self.assertEqual(src.count("KEY_B"),2)
        self.assertNotIn("Unused",src)

    def test_missing_unknown_and_analog_assignments_are_not_inferred(self):
        defs=(("Mapped",2),("Other",3))
        for assigned,scope,message in (({},("Mapped",),"incomplete"),
            ({"Mapped":"CPAD_UP"},("Mapped",),"unsupported"),
            ({"Invented":"A"},("Invented",),"incomplete")):
            with self.subTest(assigned=assigned),self.assertRaisesRegex(module.DigitalProfileError,message):
                module.compile_profile(defs,assigned,scope)
        with self.assertRaisesRegex(module.DigitalProfileError,"duplicate_action_id"):
            module.compile_profile((("One",2),("Two",2)),{"One":"A","Two":"B"},("One","Two"))

    def test_generated_provider_binds_live_frame_without_fallback(self):
        import os
        from pathlib import Path
        import shutil
        import subprocess
        import tempfile

        cc=shutil.which("cc")
        if os.name=="nt" or not cc:
            self.skipTest("requires host C compiler")
        builder=Path(__file__).absolute().parent
        native=builder/"native"
        p=module.compile_profile((("Confirm",2),("Skip",-1)),{"Confirm":"B","Skip":"START"},("Confirm","Skip"))
        fixture=module.emit(p)+r"""
static _Alignas(8) unsigned char arena[1024];
static int step(void *p,uint32_t frame) {
    uint32_t v=5;
    return frame==1 && cup_rt_rewired_get_button(p,2,CUP_REWIRED_BUTTON_DOWN,&v) && v==1 &&
        cup_rt_rewired_get_button(p,UINT32_MAX,CUP_REWIRED_BUTTON_UP,&v) && v==1;
}
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    uint32_t generation=cup_rt_generation();
    unsigned char *player=cup_rt_new(CUP_REWIRED_PLAYER_TAG,4);
    unsigned char *wrong=cup_rt_new(0x02000012u,4);
    CupProfileDigitalOwner owner={0};
    Cup3dsHidSample s={generation,1,KEY_B,KEY_B,KEY_START,0,0,0,0};
    CupDeviceBootDigitalInput input={0};
    if (!player || !wrong || cup_profile_select_live(&owner,&s,&input) || input.profile ||
        cup_profile_bind_live(&owner,generation,wrong) ||
        !cup_profile_bind_live(&owner,generation,player) ||
        cup_profile_bind_live(&owner,generation,player))
        return 2;
    CupProfileDigitalOwner displaced=owner;
    if (cup_profile_select_live(&displaced,&s,&input) || input.profile ||
        cup_profile_select_live(&owner,&s,&input)!=CUP_DEVICE_BOOT_INPUT_DIGITAL ||
        !cup_3ds_rewired_digital_step(&s,input.profile,input.mapping,input.count,step,player))
        return 3;
    if (!cup_rt_unbind_arena(arena,generation) || !cup_rt_bind_arena(arena,sizeof arena))
        return 4;
    input=(CupDeviceBootDigitalInput){0};
    if (cup_profile_select_live(&owner,&s,&input) || input.profile)
        return 5;
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/"3ds/services").mkdir(parents=True)
            (root/"3ds/types.h").write_text("#include <stdint.h>\n",encoding="ascii")
            (root/"3ds/services/hid.h").write_text(
                "enum {KEY_B=1u<<1, KEY_START=1u<<3};\n",encoding="ascii")
            source=root/"fixture.c"
            source.write_text(fixture,encoding="ascii")
            exe=root/"fixture"
            subprocess.run([cc,"-std=c11","-Wall","-Wextra","-Werror","-fsanitize=undefined",
                            "-fno-sanitize-recover=undefined","-I",str(root),"-I",str(native),
                            "-I",str(builder/"platform"),str(source),
                            *(str(native/name) for name in ("cuphead_object_arena.c",
                                "cuphead_rewired_buttons.c","cuphead_3ds_rewired_digital.c")),
                            "-o",str(exe)],check=True)
            subprocess.run([str(exe)],check=True)
