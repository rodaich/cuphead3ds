"""Verify the exact closed static AssetLoader<T>.Instance used by startup."""
from hashlib import sha256
from pathlib import Path

from .cuphead_collision_layout import Metadata, blob, table_name, type_name
from .cuphead_stage_managed_storage import ASSET_LOADER_GAME_SHA, RawStorage
from .cuphead_transform_list_proof import CilMethodBody, _DnfileMethodBodyReader, at, check_opcodes, exact_method

GAME = "Assembly-CSharp.dll"
BASE = 0x3a4
OPEN = "15128e90011300"
CASES = (
    (0x3af, "MusicLoader", 0x1b5, "15128e9001128121"),
    (0x3b2, "SpriteAtlasLoader", 0x1c1, "15128e9001128085"),
    (0x3b3, "TextureLoader", 0x1c2, "15128e90011d1280a5"),
)


def need(ok):
    if not ok:
        raise ValueError("boot_asset_loader_original_contract")


def exact(pe, owner, rid, name, sig, digest, static, *, ops=None, edges=None, branches=None):
    m = exact_method(pe.net.mdtables, owner, rid, name, sig)
    b = CilMethodBody(_DnfileMethodBodyReader(pe, m))
    need(m.ImplFlags.miManaged and m.ImplFlags.miIL and bool(m.Flags.mdStatic) == static and
         not b.exception_handlers and sha256(b"".join(i.get_bytes() for i in b.instructions)).hexdigest() == digest)
    check_opcodes(b.instructions, ops=ops, edges=edges, branches=branches)
    return m


def prove(md):
    game = md.game
    need(sha256(game.__data__).hexdigest() == ASSET_LOADER_GAME_SHA)
    raw = RawStorage(md, ASSET_LOADER_GAME_SHA)
    t = game.net.mdtables
    base = at(t, "TypeDef", BASE)
    field = at(t, "Field", 0x150f)
    need(type_name(base) == "AssetLoader`1" and sum(f.row is field for f in base.FieldList) == 1 and
         field.Flags.fdStatic and not (field.Flags.fdLiteral or field.Flags.fdInitOnly or field.Flags.fdHasFieldRVA) and
         str(field.Name) == "Instance" and blob(field.Signature).hex() == "06" + OPEN)
    instance = at(t, "MemberRef", 0x555)
    open_owner = at(t, "TypeSpec", 0x1a1)
    need(str(instance.Name) == "Instance" and blob(instance.Signature) == blob(field.Signature) and
         table_name(instance.Class) == "TypeSpec" and instance.Class.row is open_owner and
         blob(open_owner.Signature).hex() == OPEN)
    awake = exact(game, BASE, 0xb70, "Awake", "200001",
                  "889a44f6a113ed6d522800223881ff136a9f29f20066e1e9256d1dc9b68fdfa4", False,
                  ops="ldsfld ldnull call brfalse ldstr newobj throw ldarg.0 stsfld ret",
                  edges={0:0x0a000555,2:0x0a000167,4:0x70018a4d,5:0x0a0004ec,8:0x0a000555}, branches={3:7})
    need(not awake.Flags.mdVirtual)
    exact(game, BASE, 0xb73, "GetPreloadAssetNames", "00011d0e0e",
          "c011cd0bf5b52d89fa981b4cb747fed458fb1941f5488f58c9ff55eded9c9180", True,
          edges={0:0x0a000555,1:0x0a000559,2:0x06000ba9})
    exact(game, BASE, 0xb74, "LoadAsset", "000212450e128e9c",
          "9b9472f122bb93f47474c5efdcdee5c76d82ff5461456a5604aa1dcd1c9425da", True,
          edges={0:0x0a000555,4:0x0a00055b})
    for rid, name, scope, signature in CASES:
        leaf = at(t, "TypeDef", rid)
        need(type_name(leaf) == name and table_name(leaf.Extends) == "TypeSpec" and
             leaf.Extends.row is at(t, "TypeSpec", scope) and
             blob(leaf.Extends.row.Signature).hex() == signature and
             not any(str(m.row.Name) == "Awake" for m in leaf.MethodList))
        raw.asset_loader_prefix(leaf)
    for rid, name, sig, scope in (
        (0x664, "GetPreloadAssetNames", "00011d0e0e", 0x1c1),
        (0x665, "LoadAsset", "000212450e128e9c", 0x1c1),
        (0x666, "GetPreloadAssetNames", "00011d0e0e", 0x1b5),
        (0x667, "LoadAsset", "000212450e128e9c", 0x1b5),
    ):
        m = at(t, "MemberRef", rid)
        need(str(m.Name) == name and blob(m.Signature).hex() == sig and table_name(m.Class) == "TypeSpec" and
             m.Class.row is at(t, "TypeSpec", scope))

    eq = at(t, "MemberRef", 0x167)
    need(str(eq.Name) == "op_Inequality" and blob(eq.Signature).hex() == "000202128205128205" and
         table_name(eq.Class) == "TypeRef" and eq.Class.row is at(t, "TypeRef", 0x81))
    core, obj, scope = md.resolve_ref(t, eq.Class.row)
    need(scope == "UnityEngine.CoreModule" and type_name(obj) == "UnityEngine.Object" and
         obj is at(core, "TypeDef", 0xc3))
    engine = md.load(md.directory/"UnityEngine.CoreModule.dll")
    need(engine.net.mdtables is core)
    exact(engine, 0xc3, 0xfb1, "op_Inequality", "00020212830c12830c",
          "9c9ae4d099d5b4ddf4fce0049b68f8cfd5b013d73243a3d2c9f08e4d381cf340", True,
          edges={3:0x06000f9f})
    exact(engine, 0xc3, 0xf9f, "CompareBaseObjects", "00020212830c12830c",
          "8152a6a1a6ad955d1b932b96aa52fe54b76d36c06760d8f91c8510687d60c5c2", True,
          edges={19:0x06000fa0,27:0x06000fa0})
    exact(engine, 0xc3, 0xfa0, "IsNativeObjectAlive", "00010212830c",
          "542a722c35b44ceabdbffce148e111c31777c39749e52d54c19e9c35133f82cf", True,
          edges={2:0x06000fa1,3:0x0a000002,4:0x0a000045})
    exact(engine, 0xc3, 0xfa1, "GetCachedPtr", "200018",
          "2630b10d0cce5c301e90089f6f5d6b3cc92399f4e5d07893e042e7386fc78cf6", False,
          edges={2:0x040001de})
    exception = at(t, "MemberRef", 0x4ec)
    need(str(exception.Name) == ".ctor" and blob(exception.Signature).hex() == "2001010e" and
         table_name(exception.Class) == "TypeRef")
    _, ex = raw.scoped(exception.Class.row,"mscorlib","System.Exception")
    need(sum(str(m.row.Name) == ".ctor" and blob(m.row.Signature).hex() == "2001010e" and
             not m.row.Flags.mdStatic for m in ex.MethodList) == 1)


C = r"""#include "cuphead_boot_asset_loader.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"

static uint32_t active_generation;
static unsigned char *instances[3];

static int slot(uint32_t tag)
{
    switch (tag) {
    case CUP_BOOT_MUSIC_LOADER: return 0;
    case CUP_BOOT_ATLAS_LOADER: return 1;
    case CUP_BOOT_TEXTURE_LOADER: return 2;
    default: return -1;
    }
}

CupBootLoaderAwake cup_aot_boot_asset_loader_awake(uint32_t g,unsigned char *receiver)
{
    if (!g || g!=cup_rt_generation()) return CUP_BOOT_LOADER_FAULT;
    const uint32_t tag=cup_rt_typeof(receiver);
    const int i=slot(tag);
    unsigned char *owner=0;
    if (i<0 || !cup_u_read_component_gameobject(receiver,&owner)) return CUP_BOOT_LOADER_FAULT;
    if (g==active_generation) {
        unsigned char *prior=instances[i];
        if (prior && !cup_u_is_known_component(prior,tag)) return CUP_BOOT_LOADER_FAULT;
        if (prior && !cup_u_equal(prior,0)) return CUP_BOOT_LOADER_DUPLICATE_THROW;
    } else {
        for (unsigned j=0;j<3u;++j) instances[j]=0;
        active_generation=g;
    }
    instances[i]=receiver;
    return CUP_BOOT_LOADER_PUBLISHED;
}

int cup_aot_boot_asset_loader_current(uint32_t g,uint32_t tag,unsigned char **out)
{
    const int i=slot(tag);
    if (!g || g!=cup_rt_generation() || i<0 || !out) return 0;
    *out=g==active_generation ? instances[i] : 0;
    return 1;
}

int cup_aot_boot_music_loader_current(void *context,unsigned char **out)
{
    (void)context;
    unsigned char *receiver=0,*owner=0;
    if (!out || !cup_aot_boot_asset_loader_current(cup_rt_generation(),CUP_BOOT_MUSIC_LOADER,&receiver) ||
        !receiver || !cup_u_read_component_gameobject(receiver,&owner)) return 0;
    *out=receiver;
    return 1;
}
"""


def source(assembly):
    assembly=Path(assembly)
    need(assembly.name==GAME and assembly.is_file() and not assembly.is_symlink())
    md=Metadata(assembly)
    try:
        prove(md)
    finally:
        md.close()
    return C
