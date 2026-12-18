"""Raw exact original held-action wrapper and private Rewired proof."""
import os
from pathlib import Path
import unittest

from tools.cuphead_builder import cuphead_arm11_aot as aot
from tools.cuphead_builder import cuphead_rewired_button_proof as proof
from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11


def audit_file():
    if os.getenv("CUPHEAD_PRIVATE_AUDIT"):
        return Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
    if os.getenv("CUPHEAD_LOCAL_ARCHIVE"):
        return Path(os.environ["CUPHEAD_LOCAL_ARCHIVE"])/"methods.jsonl"
    return None


class RewiredButtonProofTests(unittest.TestCase):
    @unittest.skipUnless(audit_file() and os.getenv("ARM11_CC"),"requires authorized audit and ARM compiler")
    def test_original_wrapper_and_getter_call_exact_button_leaf(self):
        methods=aot.read_methods(audit_file(),proof.GAME)
        rows={t:methods[t] for t in (0x06004245,0x0600424d)}
        ext={"0x01000038":"Rewired.Player"}
        binding={"0x040048b9":dict(owner="PlayerInput",owner_token="0x02000ac9",
                    symbol="PlayerInput::<actions>k__BackingField",signature_hex="061280e1",
                    offset=0,object_size=4)}
        output=aot.emit_c(rows,[0x0600424d],fields=binding,enum32={"0x0200046e":"08"},
                          external_types=ext,ref_types={"0x02000ac9":"PlayerInput",**ext})
        self.assertIn("cup_rt_rewired_get_button(",output)
        run_private_arm11(output+r"""
#include "cuphead_object_arena.h"
#include "cuphead_3ds_rewired_digital.h"
static _Alignas(8) unsigned char arena[2048];
static const uint32_t actions[]={2u,3u};
static const Cup3dsDigitalAction direct[]={{2u,0x10u},{3u,0x20u}};
static int step(void *ctx,uint32_t frame) {
    unsigned char *input=ctx;
    return frame==4 && cup_aot_0600424d(input,2)==1 && cup_aot_0600424d(input,3)==0;
}
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *input=cup_rt_new(0x02000ac9u,4),*player=cup_rt_new(CUP_REWIRED_PLAYER_TAG,4);
    if (!input || !player || !cup_rt_store_ref(input,player,CUP_REWIRED_PLAYER_TAG)) return 2;
    CupRewiredButtonProfile profile={player,actions,2};
    uint32_t generation=cup_rt_generation(),unavailable=313;
    const Cup3dsHidSample sampled={generation,4,0x10u,0x10u,0x20u,91,-102,0,0};
    if (!cup_3ds_rewired_digital_bind(generation,&profile,direct,2) ||
        !cup_3ds_rewired_digital_step(&sampled,&profile,direct,2,step,input) ||
        cup_3ds_rewired_digital_step(&sampled,&profile,direct,2,step,input) ||
        cup_rt_rewired_get_button(player,2,0,&unavailable) || unavailable!=313)
        return 3;
    return 0;
}
""",os.environ["ARM11_CC"],extra_sources=("cuphead_rewired_buttons.c","cuphead_3ds_rewired_digital.c"))

    @unittest.skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT") and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                         "requires linked original game, CLR and Rewired")
    def test_authenticated_button_declarations_and_exact_linked_rewired_queries(self):
        md=proof.Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            verified=proof.prove(md,aot.read_methods(audit_file(),proof.GAME),
                                aot.read_methods(audit_file(),proof.REWIRED))
        finally:
            md.close()
        self.assertEqual(verified.receiver_typeref,0x01000038)
        self.assertGreater(len(verified.declarations),1)
        self.assertNotIn("Shoot",repr(verified))
