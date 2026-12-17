"""Bounded host-side extraction of one original AudioClip's PCM16 frames."""
from dataclasses import dataclass
from pathlib import PurePosixPath
import struct
import sys


class AudioPCMError(ValueError):
    pass


MAX_RESOURCE_BYTES = 8 * 1024 * 1024
MAX_PCM_BYTES = 4 * 1024 * 1024


def demand(ok, reason):
    if not ok:
        raise AudioPCMError(reason)


@dataclass(frozen=True, repr=False)
class PCM16:
    rate: int
    channels: int
    frames: int
    data: bytes


def dimensions(rate, channels):
    demand(type(rate) is int and 8000 <= rate <= 48000 and
           type(channels) is int and channels in (1, 2), "unsupported_original_audio_dimensions")


def make_pcm(rate, channels, data, *, max_pcm=MAX_PCM_BYTES):
    align = 2 * channels
    demand(0 < len(data) <= max_pcm and len(data) % align == 0, "invalid_original_pcm_frame_count")
    return PCM16(rate, channels, len(data) // align, bytes(data))


def wav_pcm16(payload, rate, channels, *, max_resource=MAX_RESOURCE_BYTES, max_pcm=MAX_PCM_BYTES):
    dimensions(rate, channels)
    demand(type(payload) is bytes and 44 <= len(payload) <= max_resource and
           payload[:4] == b"RIFF" and payload[8:12] == b"WAVE" and
           struct.unpack_from("<I", payload, 4)[0] == len(payload)-8, "invalid_original_pcm_wave")
    pos, fmt, data = 12, None, None
    while pos < len(payload):
        demand(pos+8 <= len(payload), "truncated_original_wave_chunk")
        label, size = struct.unpack_from("<4sI", payload, pos)
        start = pos+8
        pos = start+size+(size & 1)
        demand(pos <= len(payload), "truncated_original_wave_chunk")
        if label == b"fmt ":
            demand(fmt is None and size == 16, "unsupported_original_wave_format")
            fmt = struct.unpack_from("<HHIIHH", payload, start)
        elif label == b"data":
            demand(fmt is not None and data is None and 0 < size <= max_pcm,
                   "invalid_original_wave_data")
            data = memoryview(payload)[start:start+size]
    demand(fmt == (1, channels, rate, rate*channels*2, channels*2, 16) and data is not None,
           "unsupported_original_wave_format")
    return make_pcm(rate, channels, data, max_pcm=max_pcm)


def fsb_pcm16(payload, sub_index, rate, channels, *, max_resource=MAX_RESOURCE_BYTES, max_pcm=MAX_PCM_BYTES):
    dimensions(rate, channels)
    demand(type(payload) is bytes and 60 <= len(payload) <= max_resource and payload[:4] == b"FSB5",
           "unsupported_original_audio_payload")
    version, count, headers, names, data = struct.unpack_from("<5I", payload, 4)
    demand(version == 1 and 0 < count <= 512 and headers >= 8*count and data > 0 and
           60+headers+names+data == len(payload), "invalid_original_fsb_sections")
    demand(type(sub_index) is int and 0 <= sub_index < count, "invalid_original_fsb_subsound")
    demand(sys.byteorder == "little", "unsupported_pcm_host_byte_order")
    system = sound = None
    try:
        from fmod_toolkit.fmod import pyfmodex as f
        system = f.System()
        system.output = f.enums.OUTPUTTYPE.NOSOUND_NRT
        system.init(1, f.flags.INIT_FLAGS.NORMAL, None)
        sound = system.create_sound(payload, f.flags.MODE.OPENMEMORY | f.flags.MODE.OPENONLY,
                    exinfo=f.structure_declarations.CREATESOUNDEXINFO(
                        length=len(payload), numchannels=channels, defaultfrequency=rate))
        demand(sound.num_subsounds == count, "invalid_original_fsb_subsound_count")
        sample = sound.get_subsound(sub_index)
        info = sample.format
        demand(info.format == f.enums.SOUND_FORMAT.PCM16 and info.bits == 16 and
               info.channels == channels and sample.default_frequency == rate,
               "unsupported_original_fsb_decoded_format")
        logical_size = sample.get_length(f.enums.TIMEUNIT.PCMBYTES)
        demand(0 < logical_size <= max_pcm and logical_size % (2*channels) == 0,
               "invalid_original_pcm_frame_count")
        sample.seek_data(0)
        decoded, actual = sample.read_data(logical_size)
        demand(actual == len(decoded) == logical_size, "truncated_original_fsb_decode")
        return make_pcm(rate, channels, decoded, max_pcm=max_pcm)
    except AudioPCMError:
        raise
    except (ImportError, OSError):
        raise AudioPCMError("original_audio_host_decoder_unavailable") from None
    except Exception:
        raise AudioPCMError("original_fsb_decode_refused") from None
    finally:
        # FMOD's child is owned by the parent Sound. Do not release it twice.
        for item in (sound, system):
            if item is not None:
                try:
                    item.release()
                except Exception:
                    pass


def exact_loose_resource(source, length, offset, container, installation_data):
    demand(type(source) is str and source and "\\" not in source and ":" not in source and "\0" not in source,
           "unsupported_original_audio_resource_namespace")
    pieces = source.split("/")
    demand(all(s not in ("", ".", "..") for s in pieces) and
           not PurePosixPath(source).is_absolute(), "unsupported_original_audio_resource_namespace")
    demand(type(length) is int and type(offset) is int and
           0 < length <= MAX_RESOURCE_BYTES and 0 <= offset <= 0xffffffffffffffff-length,
           "invalid_original_audio_resource_region")
    root = installation_data.resolve()
    directory = container.parent.resolve()
    demand(not container.is_symlink() and container.is_file() and directory.is_relative_to(root),
           "unverified_original_audio_container")
    # Require the exact serialized spelling on any host; don't pick a case-fold
    # match or a similarly named resource from another Unity namespace.
    for component, piece in enumerate(pieces):
        matching = [entry for entry in directory.iterdir() if entry.name.casefold() == piece.casefold()]
        demand(len(matching) == 1 and matching[0].name == piece and not matching[0].is_symlink(),
               "unverified_original_audio_resource_identity")
        directory = matching[0]
        if component+1 < len(pieces):
            demand(directory.is_dir(), "unverified_original_audio_resource_identity")
    demand(directory.is_file() and directory.resolve().is_relative_to(root),
           "unverified_original_audio_resource_identity")
    with directory.open("rb") as stream:
        demand(offset+length <= directory.stat().st_size, "invalid_original_audio_resource_region")
        stream.seek(offset)
        region = stream.read(length)
    demand(len(region) == length, "truncated_original_audio_resource")
    return region


def decode_clip_resource(tree, read_resource, *, max_resource=MAX_RESOURCE_BYTES, max_pcm=MAX_PCM_BYTES):
    demand(isinstance(tree, dict), "unverified_original_audio_clip")
    rate, channels = tree.get("m_Frequency"), tree.get("m_Channels")
    dimensions(rate, channels)
    index, resource = tree.get("m_SubsoundIndex"), tree.get("m_Resource")
    demand(type(index) is int and index >= 0 and isinstance(resource, dict), "unverified_original_audio_clip")
    source, length, offset = (resource.get(k) for k in ("m_Source","m_Size","m_Offset"))
    demand(type(source) is str and bool(source) and type(length) is int and type(offset) is int and
           0 < length <= max_resource and 0 <= offset <= 0xffffffffffffffff-length,
           "invalid_original_audio_resource_region")
    payload = read_resource(source,offset,length)
    demand(type(payload) is bytes and len(payload)==length,"truncated_original_audio_resource")
    if payload.startswith(b"RIFF"):
        demand(index == 0, "invalid_original_wave_subsound")
        return wav_pcm16(payload, rate, channels, max_resource=max_resource, max_pcm=max_pcm)
    return fsb_pcm16(payload, index, rate, channels, max_resource=max_resource, max_pcm=max_pcm)


def decode_loose_clip(tree, container, installation_data):
    return decode_clip_resource(tree,lambda source,offset,size:
        exact_loose_resource(source,size,offset,container,installation_data))
