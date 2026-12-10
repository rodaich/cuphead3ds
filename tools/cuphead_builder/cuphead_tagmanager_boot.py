"""Generate a local ARM11 TagManager initializer from the user's Unity installation.

Source is intentionally returned to the caller, not logged or attached to CI
artifacts. Call the initializer on a fresh arena before executing game code;
discard the arena on failure rather than continuing with incomplete tables.
"""
import struct

try:
    from .cuphead_physics_settings import read_settings_roots, StageIndexError
except ImportError:
    from cuphead_physics_settings import read_settings_roots, StageIndexError


def table_words(tree):
    if not isinstance(tree, dict):
        raise StageIndexError("original TagManager typetree is missing")
    layers, tags = tree.get("layers"), tree.get("tags")
    if type(layers) is not list or len(layers) != 32 or type(tags) is not list or len(tags) > 1024:
        raise StageIndexError("original TagManager tables have invalid lengths")

    def words(names, allow_empty):
        result, seen = [], set()
        for name in names:
            if type(name) is not str or (not name and not allow_empty):
                raise StageIndexError("invalid original TagManager name")
            try:
                raw = name.encode("utf-16-le", errors="strict")
            except UnicodeEncodeError:
                raise StageIndexError("invalid original TagManager Unicode") from None
            count = len(raw) // 2
            if count > 65535:
                raise StageIndexError("original TagManager name exceeds runtime limit")
            if raw and raw in seen:
                raise StageIndexError("duplicate original TagManager name")
            seen.add(raw)
            result.append(struct.unpack(f"<{count}H", raw))
        return result

    return words(layers, True), words(tags, False)


def emit_tagmanager_initializer(tree):
    layers, tags = table_words(tree)
    lines = ['#include "cuphead_unity_layers.h"',
             '#include "cuphead_managed_string.h"',
             "int cup_install_publish_tagmanager(void)", "{",
             "    const unsigned char *layers[32];"]
    if tags:
        lines.append(f"    const unsigned char *tags[{len(tags)}];")
    for table, values in (("layers", layers), ("tags", tags)):
        for idx, units in enumerate(values):
            if not units:
                lines.append(f"    {table}[{idx}] = 0;")
                continue
            name = f"{table}_{idx}"
            payload = ", ".join(f"0x{unit:04x}u" for unit in units)
            lines += [f"    static const uint16_t {name}[] = {{ {payload} }};",
                      f"    {table}[{idx}] = cup_rt_intern_string({name}, {len(units)}u);",
                      f"    if (!{table}[{idx}]) return 0;"]
    tag_arg = "tags" if tags else "0"
    lines += ["    return cup_u_publish_layer_names(layers) &&",
              f"           cup_u_publish_project_tags({tag_arg}, {len(tags)}u);", "}"]
    return "\n".join(lines) + "\n"


def read_tagmanager_initializer(install, loader=None):
    _, tags = read_settings_roots(install, loader=loader)
    return emit_tagmanager_initializer(tags)
