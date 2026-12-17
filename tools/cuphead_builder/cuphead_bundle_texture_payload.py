"""Read dynamically routed Texture2D payloads without a global resource search."""
from __future__ import annotations

import os

import stat

try:
    from .cuphead_stage_atlas import BundleAtlases, load_bundle, namespace
except ImportError:
    from cuphead_stage_atlas import BundleAtlases, load_bundle, namespace

MAX_BUNDLE_FILE = 512 << 20
MAX_BUNDLE_DECOMPRESSED = 768 << 20


class BundleTextureError(ValueError):
    """Fixed private-safe status."""


def require(ok, status):
    if not ok:
        raise BundleTextureError(status)


def _stamp(status):
    return (status.st_dev,status.st_ino,status.st_size,status.st_mtime_ns,status.st_ctime_ns)


def read_payload_bundle(path, expected_stamp, visit, *, resource_kind="texture"):
    """Load one bounded UnityFS archive; report only exact raw member readers."""
    from UnityPy import Environment
    from UnityPy.files.BundleFile import BundleFile
    from UnityPy.files.SerializedFile import SerializedFile
    from UnityPy.streams import EndianBinaryReader

    class PayloadBundle(BundleFile):
        remaining=MAX_BUNDLE_DECOMPRESSED

        def decompress_data(self, data, size, flags, index=0):
            require(0 <= size <= self.remaining,"unverified_bundle_payload")
            self.remaining -= size
            payload=super().decompress_data(data,size,flags,index)
            require(len(payload)==size,"unverified_bundle_payload")
            return payload

        def read_files(self, reader, files):
            keys=[namespace(entry.path).casefold() for entry in files]
            require(len(keys)==len(set(keys)) and len(keys)<=4096,"unverified_bundle_namespace")
            ranges=[]
            for node in files:
                require(0<=node.offset<=reader.Length and 0<=node.size<=reader.Length-node.offset,
                        "unverified_bundle_payload")
                if node.size:
                    ranges.append((node.offset,node.offset+node.size))
            ranges.sort()
            require(all(a[1]<=b[0] for a,b in zip(ranges,ranges[1:])), "unverified_bundle_payload")
            super().read_files(reader,files)
            require(all(isinstance(v,(EndianBinaryReader,SerializedFile)) for v in self.files.values()),
                    "unverified_bundle_namespace")

    flags=os.O_RDONLY | getattr(os,"O_BINARY",0) | getattr(os,"O_NOFOLLOW",0)
    with os.fdopen(os.open(path,flags),"rb") as stream:
        before=os.fstat(stream.fileno())
        require(stat.S_ISREG(before.st_mode) and _stamp(before)==expected_stamp and
                0<before.st_size<=MAX_BUNDLE_FILE,"unverified_bundle_lineage")
        require(stream.read(8)==b"UnityFS\0","unverified_bundle_payload")
        stream.seek(0)
        bundle=PayloadBundle(EndianBinaryReader(stream),Environment(),name=path.name)
        def read_companion(cab,name,offset,size):
            require(resource_kind in ("texture","audio"),"unverified_bundle_stream_namespace")
            expected=cab+(".resS" if resource_kind=="texture" else ".resource")
            # UnityFS stream URI plus bare member are accepted only when both
            # name the exact companion of the authenticated serialized CAB.
            require(name in (expected,f"archive:/{cab}/{expected}"),
                    "unverified_bundle_stream_namespace")
            require(isinstance(bundle.files.get(expected),EndianBinaryReader),
                    "unverified_bundle_stream_namespace")
            member=bundle.files[expected]
            require(0<=offset<=member.Length and 0<size<=member.Length-offset,
                    "unverified_texture_byte_span")
            member.Position=offset
            raw=member.read_bytes(size)
            require(len(raw)==size,"unverified_texture_byte_span")
            return raw
        result=visit({n:v for n,v in bundle.files.items() if isinstance(v,SerializedFile)},read_companion)
        require(_stamp(os.fstat(stream.fileno()))==expected_stamp,"unverified_bundle_lineage")
        return result


class BundleTextureSource:
    """Only admit Texture2Ds actually emitted from verified atlas-tag/PPtr lookup."""
    def __init__(self,root,tags,atlas_loader=load_bundle,payload_loader=read_payload_bundle):
        require(root.is_dir() and not root.is_symlink(),"unverified_bundle_namespace")
        self.root=root.resolve(strict=True)
        self.receipts={}
        self.payload_loader=payload_loader
        self.source_stamps={}

        def load_atlas(path,read):
            stamp=self.check_path(path)
            result=atlas_loader(path,read)
            require(stamp==self.check_path(path),"unverified_bundle_lineage")
            key=path.relative_to(self.root).as_posix()
            if key in self.source_stamps:
                require(self.source_stamps[key]==stamp,"unverified_bundle_lineage")
            self.source_stamps[key]=stamp
            return result

        # Pin the explicitly supplied root once. The OS may spell its
        # ancestors differently (e.g. Windows short-name/temp aliases).
        # Descendants are still checked against this canonical root.
        self.atlases=BundleAtlases(self.root,tags,loader=load_atlas)

    def check_path(self,path):
        full=path.absolute()
        require(full.resolve(strict=True)==full and full.is_relative_to(self.root),
                "unverified_bundle_namespace")
        status=full.stat(follow_symlinks=False)
        require(stat.S_ISREG(status.st_mode) and 0<status.st_size<=MAX_BUNDLE_FILE,
                "unverified_bundle_namespace")
        return _stamp(status)

    def texture_row(self,tags,key):
        atlas,tex,alpha,row=self.atlases.texture_row(tags,key)
        bundle,cab,_,_=atlas
        require(not self.atlases.index.issues and bundle in self.source_stamps,
                "unverified_bundle_lineage")
        for texture in (tex,alpha):
            if texture is not None:
                require(texture[:2]==(bundle,cab) and texture[3]=="Texture2D",
                        "unverified_bundle_lineage")
                self.receipts[texture]=self.source_stamps[bundle]
        return atlas,tex,alpha,row

    def read_texture(self,identity,use):
        require(isinstance(identity,tuple) and len(identity)==4 and all(isinstance(x,str) for x in identity[:2])
                and type(identity[2]) is int and identity[2] and identity[3]=="Texture2D" and
                identity in self.receipts and not self.atlases.index.issues,
                "unverified_bundle_texture_lineage")
        bundle,cab,pid,_=identity
        path=self.atlases.paths[bundle]
        try:
            require(self.check_path(path)==self.receipts[identity], "unverified_bundle_lineage")
            def check(members,read_companion):
                member=members.get(cab)
                obj=member.objects.get(pid) if member is not None else None
                require(obj is not None and obj.assets_file is member and obj.path_id==pid and
                        obj.type.name=="Texture2D","unverified_bundle_texture_lineage")
                tree=obj.read_typetree(check_read=True)
                require(isinstance(tree,dict),"unverified_bundle_texture_lineage")
                return use(tree,obj,lambda name,off,size:read_companion(cab,name,off,size))
            return self.payload_loader(path,self.receipts[identity],check)
        except (OSError, KeyError, IndexError):
            raise BundleTextureError("unverified_bundle_texture_lineage") from None
