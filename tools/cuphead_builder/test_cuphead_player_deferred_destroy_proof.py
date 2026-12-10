"""The authenticated Unity wrapper schedules, rather than immediately destroys."""
import os
from pathlib import Path
from types import SimpleNamespace
import unittest

try:
    from . import cuphead_player_deferred_destroy_proof as binding
except ImportError:
    import cuphead_player_deferred_destroy_proof as binding


def sample(delay="2200000000",callee=0x06000030):
    values=(("nop","00",None),("ldc.r4",delay,None),("stloc.0","0a",None),
            ("ldarg.0","02",None),("ldloc.0","06",None),("call","2830000006",SimpleNamespace(value=callee)),
            ("ret","2a",None))
    return [SimpleNamespace(opcode=SimpleNamespace(name=op),operand=operand,
                            get_bytes=lambda data=data: bytes.fromhex(data))
            for op,data,operand in values]


class DeferredDestroyProofTests(unittest.TestCase):
    def test_rejects_nonzero_and_wrong_target(self):
        binding.prove_zero_delay(sample(),0x06000030)
        for wrapper in (sample("220000803f"),sample(callee=0x06000031)):
            with self.assertRaisesRegex(binding.OriginalDeferredDestroyError,"wrong_delay_or_native_target"):
                binding.prove_zero_delay(wrapper,0x06000030)

    def test_requires_exact_original_deferred_destroy_when_supplied(self):
        audit,dll=(os.getenv(k) for k in ("CUPHEAD_PRIVATE_AUDIT","CUPHEAD_ORIGINAL_GAME_ASSEMBLY"))
        if not (audit and dll):
            self.skipTest("fresh original managed audit and raw DLL required")
        p=binding.prove_original_deferred_destroy(Path(dll),Path(audit))
        self.assertEqual(p["delay_binary32"],0)
        self.assertTrue(p["must_defer"])
        self.assertGreater(p["destroy_call_offset"],p["owner_read_offset"])
