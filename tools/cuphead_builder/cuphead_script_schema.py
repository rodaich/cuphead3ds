"""Recover stripped Unity 2017 MonoBehaviour fields from verified local DLLs."""
from collections import Counter
from contextlib import contextmanager
import re

try:
    from .cuphead_strict_tree_bytes import MAX_BYTES, TREE_EXTENT_PHASES, TreeBytesError, exact_tree_bytes
except ImportError:
    from cuphead_strict_tree_bytes import MAX_BYTES, TREE_EXTENT_PHASES, TreeBytesError, exact_tree_bytes

HEADER = ("m_GameObject", "m_Enabled", "m_Script", "m_Name")
ASSEMBLY_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*")
VERSION = re.compile(r"2017\.\d+\.\d+[abfp]\d+")


class ScriptSchemaError(ValueError):
    pass


# Only these fixed codes may cross the public diagnostic boundary.
SCHEMA_PHASES = frozenset({
    "generator_import_unverified", "monoscript_decode_unverified",
    "managed_inventory_unverified", "generator_construct_unverified",
    "generator_load_assembly_unverified", "generator_lookup_unverified",
    "monobehaviour_stock_unverified", "stock_header_decode_unverified",
    "generator_tree_merge_unverified", "payload_decode_unverified",
    "payload_byte_extent_unverified", "payload_local_input_unverified",
    "payload_local_budget_unverified", "payload_local_schema_unverified", "payload_local_boolean_unverified",
    "payload_local_text_unverified", "payload_local_reader_unverified",
    "dialoguer_backend_disagreement_unverified",
}) | TREE_EXTENT_PHASES


@contextmanager
def schema_phase(label):
    if label not in SCHEMA_PHASES:
        raise ValueError("invalid schema diagnostic phase")
    try:
        yield
    except ScriptSchemaError:
        raise
    except Exception as exc:
        # Do not propagate identities, byte counts or text from library failures.
        if label == "payload_decode_unverified" and isinstance(exc, ValueError) and re.fullmatch(
                r"Expected to read [0-9]+ bytes, but only read [0-9]+ bytes", str(exc)):
            label = "payload_byte_extent_unverified"
        raise ScriptSchemaError(label) from None


def require(condition, reason):
    if not condition:
        raise ScriptSchemaError(reason)


def stock_plus_suffix(stock, generated):
    from UnityPy.helpers.TypeTreeNode import TypeTreeNode
    head = list(stock.m_Children)
    supplied = list(generated.m_Children)
    require(tuple(n.m_Name for n in head) == HEADER and
            tuple(n.m_Name for n in supplied[:len(HEADER)]) == HEADER,
            "generator_header_mismatch")
    tail = supplied[len(HEADER):]
    keys = [n.m_Name for n in tail]
    require(keys and all(keys) and len(set(keys)) == len(keys) and not set(keys).intersection(HEADER),
            "missing_or_ambiguous_custom_schema")
    # The generator's base header can decode the wrong script PPtr while
    # consuming the correct byte count. Preserve the original Unity ABI.
    root = TypeTreeNode(stock.m_Level, stock.m_Type, stock.m_Name, stock.m_ByteSize,
                        stock.m_Version, [*head, *tail], m_MetaFlag=stock.m_MetaFlag)
    return root, keys


def decode_strict(obj, stock, generated, *, linked_dialoguer=False):
    with schema_phase("stock_header_decode_unverified"):
        header = obj.read_typetree(nodes=stock, check_read=False)
    require(isinstance(header, dict) and set(HEADER) <= header.keys(), "invalid_stock_header")
    with schema_phase("generator_tree_merge_unverified"):
        tree, keys = stock_plus_suffix(stock, generated)
    if linked_dialoguer:
        # The accelerated UnityPy reader may fail on a generated nested tree.
        # Use bounded object-local bytes for this one exact managed identity.
        with schema_phase("payload_local_reader_unverified"):
            size=obj.byte_size
            require(type(size) is int and 0<size<=MAX_BYTES and type(obj.byte_start) is int
                    and obj.byte_start>=0 and obj.byte_start%4==0,"payload_local_input_unverified")
            data=obj.get_raw_data()
            require(type(data) is bytes and len(data)==size,"payload_local_input_unverified")
            try:
                decoded=exact_tree_bytes(tree,data,obj.reader.endian)
            except TreeBytesError as exc:
                raise ScriptSchemaError(str(exc)) from None
    else:
        with schema_phase("payload_decode_unverified"):
            decoded = obj.read_typetree(nodes=tree, check_read=True)
    require(isinstance(decoded, dict) and set(HEADER).union(keys) <= decoded.keys()
            and all(decoded[key] == header[key] for key in HEADER), "generated_payload_mismatch")
    return decoded, keys


def linked_dialoguer_decode(primary, alternatives):
    try:
        return primary()
    except ScriptSchemaError as refusal:
        if str(refusal) not in TREE_EXTENT_PHASES:
            raise
        agreed=None
        for alternate in alternatives:
            try:
                value=alternate()
            except ScriptSchemaError:
                continue
            if agreed is not None and agreed!=value:
                raise ScriptSchemaError("dialoguer_backend_disagreement_unverified") from None
            agreed=value
        if agreed is None:
            raise refusal from None
        return agreed


class ManagedScriptSchemas:
    def __init__(self, data):
        self.managed = data / "Managed"
        self.assemblies = None
        self.generators = {}

    def _inventory(self):
        import dnfile
        from pefile import PEFormatError
        require(self.managed.is_dir() and not self.managed.is_symlink(), "managed_directory_unverified")
        assemblies = {}
        for path in sorted(self.managed.iterdir()):
            if path.suffix.casefold() != ".dll" or path.is_symlink() or not path.is_file():
                continue
            blob = path.read_bytes()
            try:
                pe = dnfile.dnPE(data=blob)
                if not pe.net or not pe.net.mdtables:
                    continue
                tables = pe.net.mdtables
                if not tables.Assembly or len(tables.Assembly.rows) != 1:
                    continue
                name = str(tables.Assembly.rows[0].Name)
                if not ASSEMBLY_NAME.fullmatch(name) or path.name.casefold() != (name + ".dll").casefold():
                    continue
                types = Counter((str(row.TypeNamespace), str(row.TypeName))
                                for row in (tables.TypeDef.rows if tables.TypeDef else ()))
            except (AttributeError, ValueError, TypeError, PEFormatError):
                continue
            key = name.casefold()
            require(key not in assemblies, "ambiguous_managed_assembly")
            assemblies[key] = name, blob, types
        return assemblies

    def decode(self, obj, script):
        with schema_phase("generator_import_unverified"):
            from UnityPy.enums import ClassIDType
            from UnityPy.helpers.Tpk import get_typetree_node
            from UnityPy.helpers.TypeTreeGenerator import TypeTreeGenerator

        version = getattr(obj.assets_file, "unity_version", None)
        require(isinstance(version, str) and VERSION.fullmatch(version), "unity_2017_version_unverified")
        require(script.type.name == "MonoScript", "script_reference_type_mismatch")
        with schema_phase("monoscript_decode_unverified"):
            parser = getattr(script, "parse_as_dict", None) or script.read_typetree
            info = parser()
            name, ns, cls = [info.get(k) for k in ("m_AssemblyName", "m_Namespace", "m_ClassName")]
        require(all(isinstance(value, str) for value in (name, ns, cls)), "monoscript_identity_missing")
        if name.lower().endswith(".dll"):
            name = name[:-4]
        require(ASSEMBLY_NAME.fullmatch(name) and cls and "/" not in cls and "+" not in cls,
                "monoscript_identity_invalid")
        if self.assemblies is None:
            with schema_phase("managed_inventory_unverified"):
                self.assemblies = self._inventory()
        binding = self.assemblies.get(name.casefold())
        require(binding is not None and binding[2][ns, cls] == 1, "managed_script_type_unverified")
        qualified=f"{ns}.{cls}" if ns else cls
        linked_dialoguer=(binding[0]=="Assembly-CSharp" and
                          qualified=="DialoguerEditor.DialogueEditorMasterObjectWrapper")
        with schema_phase("monobehaviour_stock_unverified"):
            stock=get_typetree_node(ClassIDType.MonoBehaviour,obj.version)

        def decode_backend(backend=None):
            generator=self.generators.get(version) if backend is None else None
            if generator is None:
                with schema_phase("generator_construct_unverified"):
                    generator=TypeTreeGenerator(version) if backend is None else TypeTreeGenerator(version,generator=backend)
                with schema_phase("generator_load_assembly_unverified"):
                    for _,binary,_ in self.assemblies.values():
                        generator.load_dll(binary)
                if backend is None:
                    self.generators[version]=generator
            with schema_phase("generator_lookup_unverified"):
                generated=generator.get_nodes_up(binding[0]+".dll",qualified)
            return decode_strict(obj,stock,generated,linked_dialoguer=linked_dialoguer)

        if linked_dialoguer:
            return linked_dialoguer_decode(decode_backend,(
                lambda:decode_backend("AssetStudio"),lambda:decode_backend("AssetRipper")))
        return decode_backend()
