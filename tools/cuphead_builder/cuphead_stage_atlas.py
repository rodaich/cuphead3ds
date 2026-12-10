"""Resolve original dynamic SpriteAtlas render data in one explicit bundle tree."""
from collections import Counter
from pathlib import PurePosixPath

try:
    from .cuphead_stage_index import StageIndexError
except ImportError:
    from cuphead_stage_index import StageIndexError


def require(condition, reason):
    if not condition:
        raise StageIndexError(reason)


def namespace(value, nested=False):
    require(isinstance(value, str) and value and not any(c in value for c in "\\:")
            and not PurePosixPath(value).is_absolute()
            and all(x not in ("", ".", "..") for x in value.split("/")) and (nested or "/" not in value),
            "invalid bundle namespace")
    return value


def render_key(value):
    require(isinstance(value, (tuple, list)) and len(value) == 2, "invalid Sprite render key")
    words, ordinal = value
    names = [f"data[{i}]" for i in range(4)]
    require(isinstance(words, dict) and set(words) == set(names)
            and all(type(words[n]) is int and 0 <= words[n] < 2**32 for n in names)
            and type(ordinal) is int and -2**63 <= ordinal < 2**63, "invalid Sprite render key")
    return tuple(words[n] for n in names) + (ordinal,)


def atlas_rows(tree):
    table = tree.get("m_RenderDataMap")
    require(isinstance(table, (list, tuple)), "invalid SpriteAtlas map")
    for row in table:
        require(isinstance(row, (tuple, list)) and len(row) == 2 and isinstance(row[1], dict),
                "invalid SpriteAtlas row")
        yield render_key(row[0]), row[1]


class DynamicAtlasIndex:
    def __init__(self, tags):
        self.tags = set(tags)
        self.matches = {}
        self.identities = set()
        self.issues = Counter()
        self.files = 0
        self.atlases = 0

    def add(self, bundle, cab, pid, tree):
        identity = (namespace(bundle, nested=True), namespace(cab), pid, "SpriteAtlas")
        require(type(pid) is int and pid and identity not in self.identities, "duplicate or invalid SpriteAtlas identity")
        self.identities.add(identity)
        tag = tree.get("m_Tag")
        require(isinstance(tag, str), "unverified SpriteAtlas tag")
        self.atlases += 1
        if tag in self.tags:
            for key, _ in atlas_rows(tree):
                self.matches.setdefault((tag, key), []).append(identity)

    def select(self, tags, key):
        require(not self.issues, "incomplete original SpriteAtlas inventory")
        require(isinstance(tags, (list, tuple)) and tags and all(isinstance(t, str) and t in self.tags for t in tags),
                "unverified dynamic SpriteAtlas tag")
        key = render_key(key)
        matches = [i for tag in set(tags) for i in self.matches.get((tag, key), ())]
        require(len(matches) == 1, "original dynamic SpriteAtlas absent or ambiguous")
        return matches[0]

    def summary(self):
        return {"files_read": self.files, "atlases_read": self.atlases,
                "complete": not self.issues, "issue_counts": dict(sorted(self.issues.items()))}


def load_bundle(path, read):
    from UnityPy import Environment
    from UnityPy.files.BundleFile import BundleFile
    from UnityPy.files.SerializedFile import SerializedFile
    from UnityPy.streams import EndianBinaryReader

    class StrictBundle(BundleFile):
        def read_files(self, reader, files):
            keys = [namespace(entry.path).casefold() for entry in files]
            require(len(keys) == len(set(keys)), "duplicate internal bundle namespace")
            super().read_files(reader, files)
            require(all(isinstance(v, (EndianBinaryReader, SerializedFile)) for v in self.files.values()),
                    "unsupported nested bundle member")

    with path.open("rb") as stream:
        require(stream.read(8) == b"UnityFS\0", "unrecognized AssetBundle signature")
        stream.seek(0)
        bundle = StrictBundle(EndianBinaryReader(stream), Environment(), name=path.name)
        return read({name: member for name, member in bundle.files.items() if isinstance(member, SerializedFile)})


class BundleAtlases:
    def __init__(self, root, tags, loader=load_bundle):
        self.index = DynamicAtlasIndex(tags)
        self.loader = loader
        self.root = root
        self.paths = {}
        require(root.is_dir() and not root.is_symlink(), "unverified AssetBundle inventory root")
        root_path = root.resolve(strict=True)
        inventory = []
        for child in root.rglob("*"):
            if child.is_symlink():
                self.index.issues["symlink_in_inventory"] += 1
                continue
            if not child.is_file() or child.name == ".DS_Store" or child.suffix.casefold() in {".manifest", ".meta"}:
                continue
            inventory.append(child)
        require(0 < len(inventory) <= 2048, "invalid AssetBundle inventory size")
        casefolded = set()
        for path in sorted(inventory):
            key = namespace(path.relative_to(root).as_posix(), nested=True)
            if key.casefold() in casefolded:
                self.index.issues["ambiguous_bundle_path"] += 1
                continue
            casefolded.add(key.casefold())
            try:
                require(path.resolve(strict=True).is_relative_to(root_path) and path.stat().st_size <= 512*1024*1024,
                        "unverified AssetBundle inventory entry")
                def scan(members):
                    for cab, member in members.items():
                        for obj in member.objects.values():
                            if obj.type.name == "SpriteAtlas":
                                self.index.add(key, cab, obj.path_id, obj.read_typetree(check_read=True))
                self.loader(path, scan)
                self.index.files += 1
                self.paths[key] = path
            except Exception as exc:
                label = str(exc) if isinstance(exc, StageIndexError) else type(exc).__name__
                self.index.issues[label] += 1

    def texture_row(self, tags, key):
        identity = self.index.select(tags, key)
        bundle, cab, pid, _ = identity
        def lookup(members):
            member = members[cab]
            atlas = member.objects[pid]
            require(atlas.type.name == "SpriteAtlas", "selected bundle object is not SpriteAtlas")
            tree = atlas.read_typetree(check_read=True)
            require(tree.get("m_Tag") in tags, "selected original SpriteAtlas tag changed")
            expected = render_key(key)
            rows = [row for k, row in atlas_rows(tree) if k == expected]
            require(len(rows) == 1, "selected original SpriteAtlas key changed")

            def texture(pointer, *, include_metadata=False):
                file_id, path_id = pointer["m_FileID"], pointer["m_PathID"]
                require(type(file_id) is int and type(path_id) is int, "invalid atlas texture pointer")
                if path_id == 0 and file_id == 0:
                    return None, None
                require(file_id == 0, "atlas texture requires verified external CAB")
                obj = member.objects.get(path_id)
                require(obj is not None and obj.type.name == "Texture2D", "atlas texture object not verified")
                identity = (bundle, cab, path_id, "Texture2D")
                metadata = None
                if include_metadata:
                    try:
                        # Parse the TypeTree header only, never decode or export image bytes.
                        parsed = obj.read_typetree(check_read=True)
                        w, h, fmt = (parsed.get(k) for k in ("m_Width", "m_Height", "m_TextureFormat"))
                        if type(w) is int and type(h) is int and type(fmt) is int and w > 0 and h > 0:
                            metadata = {"width": w, "height": h, "format": fmt}
                    except Exception:
                        pass  # Dimensions are a separate proof from the exact Texture2D PPtr.
                return identity, metadata
            tex, metadata = texture(rows[0]["texture"], include_metadata=True)
            alpha, _ = texture(rows[0]["alphaTexture"])
            return identity, tex, alpha, {**rows[0], "_texture_metadata": metadata}
        return self.loader(self.paths[bundle], lookup)
