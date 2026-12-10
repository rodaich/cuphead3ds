import importlib.util
from pathlib import Path
import struct
import tempfile
import unittest

try:
    from .cuphead_audio_pcm import AudioPCMError, decode_loose_clip, fsb_pcm16, wav_pcm16
except ImportError:
    from cuphead_audio_pcm import AudioPCMError, decode_loose_clip, fsb_pcm16, wav_pcm16


def wav(data, channels, rate=44100):
    fmt = struct.pack("<4sIHHIIHH", b"fmt ", 16, 1, channels, rate,
                      rate*channels*2, channels*2, 16)
    tail = b"WAVE"+fmt+struct.pack("<4sI", b"data", len(data))+data
    return struct.pack("<4sI", b"RIFF",len(tail))+tail


class AudioPCMTests(unittest.TestCase):
    def test_stereo_count_frames_not_scalar_samples(self):
        data = struct.pack("<4h",123,-120,3,0)
        raw = wav(data,2)
        pcm = wav_pcm16(raw,44100,2)
        self.assertEqual((pcm.rate,pcm.channels,pcm.frames,pcm.data),(44100,2,2,data))
        for malformed in (raw[:-1], raw+b" ", raw[:32]+bytes(4)+raw[36:]):
            with self.assertRaises(AudioPCMError):
                wav_pcm16(malformed,44100,2)
        with self.assertRaises(AudioPCMError):
            wav_pcm16(raw,44100,1)

    def test_path_must_be_exact_and_bounded(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            owner = root/"sharedassets0.assets"
            owner.touch()
            resource = root/"sharedassets0.resource"
            clip = wav(bytes(8),1)
            resource.write_bytes(b"prefix"+clip+b"trail")
            meta = dict(m_Frequency=44100,m_Channels=1,m_SubsoundIndex=0,
                        m_Resource=dict(m_Source=resource.name,m_Offset=6,m_Size=len(clip)))
            self.assertEqual(decode_loose_clip(meta,owner,root).frames,4)
            for bad in ("SHAREDASSETS0.resource","../sharedassets0.resource","archive:/sharedassets0.resource"):
                with self.assertRaises(AudioPCMError):
                    decode_loose_clip(dict(meta,m_Resource=dict(meta["m_Resource"],m_Source=bad)),owner,root)
            with self.assertRaises(AudioPCMError):
                decode_loose_clip(dict(meta,m_Resource=dict(meta["m_Resource"],m_Offset=500)),owner,root)
            (root/"SHAREDASSETS0.resource").touch()
            if len(list(root.glob("*resource"))) == 2:
                with self.assertRaises(AudioPCMError):
                    decode_loose_clip(meta,owner,root)

    @unittest.skipUnless(importlib.util.find_spec("fmod_toolkit"),"optional host FMOD decoder not installed")
    def test_headless_fsb_selects_exact_subsound_bytes(self):
        pcm0 = struct.pack("<8h",1,2,3,4,5,6,7,8)
        pcm1 = struct.pack("<8h",120,-15,33,0,3,9,-12,7)
        fsb = (struct.pack("<4s6I32sQQ",b"FSB5",1,2,16,0,64,2,bytes(32),
                           (8<<34)|(8<<1),(8<<34)|(1<<7)|(8<<1))+
               pcm0+bytes(16)+pcm1+bytes(16))
        for ordinal, expected in enumerate((pcm0,pcm1)):
            decoded = fsb_pcm16(fsb,ordinal,44100,1)
            self.assertEqual((decoded.frames,decoded.data),(8,expected))
        with self.assertRaisesRegex(AudioPCMError,"subsound"):
            fsb_pcm16(fsb,2,44100,1)
        with self.assertRaisesRegex(AudioPCMError,"sections"):
            fsb_pcm16(fsb[:-1],0,44100,1)
