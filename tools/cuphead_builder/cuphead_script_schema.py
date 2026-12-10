"""Recover stripped Unity 2017 MonoBehaviour fields from verified local DLLs."""
from collections import Counter
import re

HEADER = ("m_GameObject", "m_Enabled", "m_Script", "m_Name")
ASSEMBLY_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*")
VERSION = re.compile(r"2017\.\d+\.\d+[abfp]\d+")


class ScriptSchemaError(ValueError):
    pass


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


def decode_strict(obj, stock, generated):
    header = obj.read_typetree(nodes=stock, check_read=False)
    require(isinstance(header, dict) and set(HEADER) <= header.keys(), "invalid_stock_header")
    tree, keys = stock_plus_suffix(stock, generated)
    decoded = obj.read_typetree(nodes=tree, check_read=True)
    require(isinstance(decoded, dict) and set(HEADER).union(keys) <= decoded.keys()
            and all(decoded[key] == header[key] for key in HEADER), "generated_payload_mismatch")
    return decoded, keys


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
        from UnityPy.enums import ClassIDType
        from UnityPy.helpers.Tpk import get_typetree_node
        from UnityPy.helpers.TypeTreeGenerator import TypeTreeGenerator

        version = getattr(obj.assets_file, "unity_version", None)
        require(isinstance(version, str) and VERSION.fullmatch(version), "unity_2017_version_unverified")
        require(script.type.name == "MonoScript", "script_reference_type_mismatch")
        parser = getattr(script, "parse_as_dict", None) or script.read_typetree
        info = parser()
        name, ns, cls = [info.get(k) for k in ("m_AssemblyName", "m_Namespace", "m_ClassName")]
        require(all(isinstance(value, str) for value in (name, ns, cls)), "monoscript_identity_missing")
        if name.lower().endswith(".dll"):
            name = name[:-4]
        require(ASSEMBLY_NAME.fullmatch(name) and cls and "/" not in cls and "+" not in cls,
                "monoscript_identity_invalid")
        if self.assemblies is None:
            self.assemblies = self._inventory()
        binding = self.assemblies.get(name.casefold())
        require(binding is not None and binding[2][ns, cls] == 1, "managed_script_type_unverified")
        if version not in self.generators:
            generator = TypeTreeGenerator(version)
            for _, blob, _ in self.assemblies.values():
                generator.load_dll(blob)
            self.generators[version] = generator
        qualified = f"{ns}.{cls}" if ns else cls
        stock = get_typetree_node(ClassIDType.MonoBehaviour, obj.version)
        generated = self.generators[version].get_nodes_up(binding[0] + ".dll", qualified)
        return decode_strict(obj, stock, generated)
