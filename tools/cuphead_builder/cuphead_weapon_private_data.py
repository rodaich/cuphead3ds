"""Generate local-only ARM11 Weapon enum enrollment from the exact original image."""
import argparse
from contextlib import redirect_stderr,redirect_stdout
import io
import json
from pathlib import Path

try:
    from .cuphead_arm11_aot import read_methods
    from .cuphead_collision_layout import Metadata
    from .cuphead_levels_private_data import exclusive_write
    from .cuphead_weapon_prefabs_enum_proof import read_private_weapon_prefabs_names
except ImportError:
    from cuphead_arm11_aot import read_methods
    from cuphead_collision_layout import Metadata
    from tools.cuphead_builder.cuphead_levels_private_data import exclusive_write
    from cuphead_weapon_prefabs_enum_proof import read_private_weapon_prefabs_names


def private_words(dll,audit):
    if not dll.is_file() or dll.is_symlink():
        raise ValueError("weapon_enum_unverified_game_image")
    md=Metadata(dll)
    try:
        names=read_private_weapon_prefabs_names(md,read_methods(audit,"Assembly-CSharp.dll"),
                                               read_methods(audit,"mscorlib.dll"))
        return tuple(x[1] for x in names.by_unsigned_value)
    finally:
        md.close()


def render_private_source(words):
    """No asset/default tables, never print the resulting C in CI."""
    if (type(words) is not tuple or len(words)!=24 or any(type(w) is not int or not 0<=w<=0xffffffff for w in words)
        or any(a>b for a,b in zip(words,words[1:]))):
        raise ValueError("weapon_enum_unverified_unsigned_words")
    values=",\n".join("    "+", ".join(f"0x{w:08x}u" for w in words[i:i+4]) for i in range(0,len(words),4))
    return ('/* PRIVATE: generated from an authorized original game image. Do not distribute. */\n'
           '#include "cuphead_ue_weapon_metadata.h"\n'
           '#include "cuphead_weapon_values.h"\n'
           '#include "cuphead_object_arena.h"\n'
           'static const uint32_t cup_weapon_source[CUP_WEAPON_VALUES_COUNT]={\n'+values+'\n};\n'
           'int cup_u_install_original_weapon_values(void) {\n'
           '    const CupWeaponValuesABI abi={cup_rt_generation(),CUP_WEAPON_TYPE_TOKEN,0x08u,'
           'CUP_WEAPON_VALUES_COUNT,cup_weapon_source};\n'
           '    return cup_u_bind_weapon_values(&abi);\n'
           '}\n').encode("ascii")


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("original_game_assembly",type=Path)
    p.add_argument("private_methods_audit",type=Path)
    p.add_argument("private_output",type=Path)
    a=p.parse_args(argv)
    try:
        with redirect_stderr(io.StringIO()),redirect_stdout(io.StringIO()):
            generated=render_private_source(private_words(a.original_game_assembly,a.private_methods_audit))
            exclusive_write(a.private_output,generated)
    except Exception:
        print(json.dumps({"status":"original_weapon_enum_metadata_unverified"}))
        return 1
    print(json.dumps({"status":"original_weapon_enum_private_native_unit_generated","entry_count":24,
                      "covers_game_bootstrap":False}))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
