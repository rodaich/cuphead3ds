"""Independent serialized AudioClip plus exact companion in a synthetic UnityFS."""
from hashlib import sha256
import json
from pathlib import Path
import struct
import tempfile
import unittest

from tools.cuphead_builder.cuphead_audio_pcm import AudioPCMError
from tools.cuphead_builder.cuphead_title_bundle_pcm import extract_clip, pack_music
from tools.cuphead_builder.test_cuphead_audio_pcm import wav
from tools.cuphead_builder.test_cuphead_bundle_texture_payload import CAB, VERSION, unityfs


def clip_file(resource,nbytes):
    from UnityPy.helpers.Tpk import get_typetree_node
    from UnityPy.helpers.TypeTreeHelper import write_typetree
    from UnityPy.helpers.UnityVersion import UnityVersion
    from UnityPy.streams import EndianBinaryWriter

    payload=EndianBinaryWriter(endian="<")
    write_typetree(dict(m_Name="fixture",m_LoadType=2,m_Channels=2,m_Frequency=44100,
                       m_BitsPerSample=16,m_Length=2/44100,m_IsTrackerFormat=False,m_Ambisonic=False,
                       m_SubsoundIndex=0,m_PreloadAudioData=True,m_LoadInBackground=False,m_Legacy3D=False,
                       m_Resource=dict(m_Source=resource,m_Offset=3,m_Size=nbytes),m_CompressionFormat=0),
                   get_typetree_node(83,UnityVersion.from_str(VERSION)),payload)
    meta=VERSION.encode()+b"\0"+struct.pack("<IBIIBh",19,0,1,83,0,-1)+bytes(16)+struct.pack("<I",1)
    meta+=bytes((-len(meta))%4)+struct.pack("<qIII",-7,0,len(payload.bytes),0)+bytes(9)
    offset=(20+len(meta)+15)&~15
    return struct.pack(">4I",len(meta),offset+len(payload.bytes),17,offset)+bytes(4)+meta+bytes(offset-20-len(meta))+payload.bytes


class TitleBundlePCMTests(unittest.TestCase):
    def test_existing_pcm_decoder_reads_only_original_named_bundle_resource(self):
        try:
            import UnityPy # noqa: F401
        except ImportError:
            self.skipTest("UnityPy unavailable")
        pcm=struct.pack("<4h",200,-200,123,-321)
        wire=wav(pcm,2)
        resource=CAB+".resource"
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            path=root/"music_fixture"

            def write(source):
                package=unityfs([(CAB,clip_file(source,len(wire))),(resource,b"pad"+wire+b"end")])
                path.write_bytes(package)
                return dict(bundle=path.name,bytes=len(package),sha256=sha256(package).hexdigest(),
                            kind="AudioClip",cab=CAB,path_id=-7,key="fixture",location=1)

            row=write(f"archive:/{CAB}/{resource}")
            result=extract_clip(root,row)
            self.assertEqual((result.rate,result.channels,result.frames,result.data),(44100,2,2,pcm))
            directory=root/"private"
            self.assertEqual(pack_music(root,[row],directory),1)
            receipt=json.loads((directory/"music.json").read_text())
            self.assertEqual(receipt["entries"][0]["bundle_sha256"],row["sha256"])
            self.assertEqual((directory/"music-0000.pcm16").read_bytes(),pcm)
            with self.assertRaises(AudioPCMError):
                extract_clip(root,dict(row,path_id=-8))
            with self.assertRaises(AudioPCMError):
                extract_clip(root,dict(row,sha256="0"*64))
            bad=write(f"archive:/wrong/{resource}")
            with self.assertRaises(ValueError):
                pack_music(root,[bad],root/"failed")
            self.assertFalse((root/"failed").exists())
