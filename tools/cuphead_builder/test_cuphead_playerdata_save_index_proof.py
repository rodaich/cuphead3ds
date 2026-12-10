"""Synthetic shape checks; fixture keys are not game assets or save data."""
from hashlib import sha256
from types import SimpleNamespace as Row
import os
import unittest

try:
    from . import cuphead_playerdata_save_index_proof as proof
except ImportError:
    import cuphead_playerdata_save_index_proof as proof


def instructions(names, *, start=0, operands=None):
    return [Row(opcode=Row(name=name),offset=start+n,
                operand=Row(value=(operands or {}).get(n)))
            for n,name in enumerate(names.split())]


class SaveIndexProofTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY") and os.getenv("CUPHEAD_PRIVATE_AUDIT"),
                         "requires the linked original DLL and fresh audit")
    def test_linked_original_save_static_initializer_and_getter(self):
        result=proof.prove_original_playerdata_save_index(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"],
                                                         os.environ["CUPHEAD_PRIVATE_AUDIT"])
        self.assertEqual((result["getter"],result["key_count"]),(0x06000e83,3))

    def setUp(self):
        self.get= instructions("ldsfld ldc.i4.0 ldsfld ldlen conv.i4 ldc.i4.1 sub call ret",
                              start=0x925b4,operands={0:proof.INDEX,2:proof.KEYS,7:proof.CLAMP_MEMBER})
        self.set= instructions("ldarg.0 ldc.i4.0 ldsfld ldlen conv.i4 ldc.i4.1 sub call stsfld call callvirt ret",
                              operands={2:proof.KEYS,7:proof.CLAMP_MEMBER,8:proof.INDEX,
                                        9:proof.DATA,10:proof.LOAD_DIALOGUE})
        self.data=instructions("call call ret",operands={0:proof.GETTER,1:0x06000e88})
        self.key=instructions("ldsfld ldarg.0 ldelem.ref ret",operands={0:proof.KEYS})

    def test_wrong_getter_slot_and_reordered_set_reload_rejected(self):
        proof.verify_accesses(self.get,self.set,self.data,self.key)
        self.set[8],self.set[9]=self.set[9],self.set[8]
        with self.assertRaisesRegex(proof.SaveIndexProofError,"setter_order_changed"):
            proof.verify_accesses(self.get,self.set,self.data,self.key)
        self.set[8],self.set[9]=self.set[9],self.set[8]
        self.get[0].operand.value=proof.KEYS
        with self.assertRaisesRegex(proof.SaveIndexProofError,"getter_changed"):
            proof.verify_accesses(self.get,self.set,self.data,self.key)

    def test_cctor_exact_array_literal_order_and_zero_index(self):
        array=instructions(" ".join(proof.WINDOW),operands={
            1:proof.STRING_REF,4:proof.KEY_TOKENS[0],8:proof.KEY_TOKENS[1],12:proof.KEY_TOKENS[2],14:proof.KEYS})
        offsets=[0x94351,0x94352,0x94357,0x94358,0x94359,0x9435e,0x9435f,0x94360,
                 0x94361,0x94366,0x94367,0x94368,0x94369,0x9436e,0x9436f]
        for item, offset in zip(array,offsets):
            item.offset=offset
        tail=instructions("nop ldc.i4.0 stsfld",start=0x943a9,operands={2:proof.INDEX})
        keys=dict(zip(proof.KEY_TOKENS,("fixture-a","fixture-b","fixture-c")))
        digests=tuple(sha256(x.encode("utf-16-le")).hexdigest() for x in keys.values())
        proof.verify_initializer(array+tail,lambda _,token:keys[token],digests)
        keys[proof.KEY_TOKENS[2]]="forged"
        with self.assertRaisesRegex(proof.SaveIndexProofError,"key_literal_changed"):
            proof.verify_initializer(array+tail,lambda _,token:keys[token],digests)
        keys[proof.KEY_TOKENS[2]]="fixture-c"
        tail[1].opcode.name="ldc.i4.1"
        with self.assertRaisesRegex(proof.SaveIndexProofError,"index_default_changed"):
            proof.verify_initializer(array+tail,lambda _,token:keys[token],digests)
        duplicate=instructions("stsfld",start=1,operands={0:proof.KEYS})
        with self.assertRaisesRegex(proof.SaveIndexProofError,"write_order_changed"):
            proof.verify_initializer(duplicate+array+tail,lambda _,token:keys[token],digests)

    def test_clamp_sign_branch_and_exact_argument(self):
        code=instructions(proof.CLAMP_OPS)
        for a,b in ((3,7),(6,12),(9,12),(14,15)):
            code[a].operand=code[b].offset
        for a in (5,11):
            code[a].operand=Row(index=0)
        proof.verify_clamp(code)
        code[3].opcode.name="bge.un"
        with self.assertRaisesRegex(proof.SaveIndexProofError,"clamp_body_changed"):
            proof.verify_clamp(code)
        code[3].opcode.name="bge"
        code[5].operand.index=1
        with self.assertRaisesRegex(proof.SaveIndexProofError,"clamp_branch_changed"):
            proof.verify_clamp(code)


if __name__=="__main__":
    unittest.main()
