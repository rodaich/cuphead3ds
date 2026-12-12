import unittest

from tools.cuphead_builder.cuphead_boot_noise_observation import BootNoiseObservationError, read_preawake_storage


PAYLOAD={
    "channel":-1,"autoplayBGM":1,"autoplayBGMPlaylist":0,
    "bgmSources":[],"bgmAlternates":[],
    "sounds":[{"key":"M💡","trigger":-9,"sources":[{"noLoop":0},{"noLoop":1}]}],
    "bgmPlaylist":[],
}
CAPTURE=b"""cuphead-boot-audio-preawake-v1 -1 1 0
L 0 0 0 0 0 1
L 1 0 0 0 101 1
L 2 1 1 12 -2147483648 0
G 0 -9 3 77 55357 56481
L 3 2 2 4 -1 0
S 1 0
S 2 1
L 4 3 0 7 0 0
end
"""


class BootAudioObservationTests(unittest.TestCase):
    def test_uses_observed_storage_words_not_size_or_default_capacity(self):
        rows=read_preawake_storage(CAPTURE,PAYLOAD)
        self.assertEqual([r.path for r in rows],[("bgmSources",),("bgmAlternates",),("sounds",),
                                                ("sounds",0,"sources"),("bgmPlaylist",)])
        self.assertEqual([r.capacity for r in rows],[0,0,12,4,7])
        self.assertEqual([r.version_bits for r in rows],[0,101,0x80000000,0xffffffff,0])
        self.assertEqual([r.backing_identity for r in rows],[0,0,1,2,3])

    def test_refuses_order_and_identity_mismatches(self):
        for before,after,label in (
            (b"77 55357 56481",b"77 56481 55357","group_mismatch"),
            (b"S 2 1",b"S 2 0","source_mismatch"),
            (b"S 2 1",b"S 1 1","inline_alias"),
            (b"L 3 2 2 4",b"L 3 1 2 4","backing_alias"),
            (b"L 4 3 0 7 0 0",b"L -1","null_mismatch"),
            (b"end\n",b"end\nL -1\n","trailing"),
        ):
            with self.subTest(label=label),self.assertRaisesRegex(BootNoiseObservationError,label):
                read_preawake_storage(CAPTURE.replace(before,after),PAYLOAD)

    def test_absent_and_empty_are_separate(self):
        changed={**PAYLOAD,"bgmPlaylist":None}
        self.assertEqual(len(read_preawake_storage(CAPTURE.replace(b"L 4 3 0 7 0 0",b"L -1"),changed)),4)
