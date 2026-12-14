# PC/managed-code to ARM11: research and implementation checkpoint

Date: 2026-12-14. This is a generic compatibility and toolchain investigation.
It does not reconstruct or publish proprietary application content. No commercial
game is validated as playable by the synthetic tests described here.

## Findings

| Reference (pinned sources) | What it actually demonstrates | Transferable lesson |
|---|---|---|
| [SR](https://github.com/M-HT/SR/blob/ac690ddf3010bc3d2c875cb1b5e8da4f53a8d5b3/README.md) | DOS/Windows binary static translation to native targets, including 32-bit ARM on Linux; no 3DS target verified | Separate translated functions, ABI mapping, adapters, and local inputs |
| [Recomp Toolkit](https://github.com/wraitii/recomp-toolkit/blob/05392effc17c354a7315fd0102d2a304925be80d/README.md) / [architecture](https://github.com/wraitii/recomp-toolkit/blob/05392effc17c354a7315fd0102d2a304925be80d/docs/architecture.md) | 32-bit Windows binary recompilation for desktop ARM, with host services and a fallback JIT; no ARM11 target verified | Typed host API boundary, exact-version metadata, runtime diagnostics; do not transplant desktop GPU or JIT |
| [NSMBWii-3DS-Recomp](https://github.com/itsinspector/NSMBWii-3DS-Recomp/blob/3e7b067f5040df2b6c5a7b8dbfe54487e1c4aa70/README.md) / [performance report](https://github.com/itsinspector/NSMBWii-3DS-Recomp/blob/3e7b067f5040df2b6c5a7b8dbfe54487e1c4aa70/docs/3DS_PERFORMANCE_REPORT.md) | Project reports native Wii PowerPC-to-C recompilation on New 3DS, with menus and slow levels; numbers are from Azahar, not physical hardware | Separate native target, frame and draw counters, state-aware batching, memory-budget measurements |
| [Dusklight-3DS](https://github.com/EstebanPdN/dusklight-3ds/blob/a6f8ab0940578e69bac19b8479fc1ac39db24c50/README.md) / [toolchain](https://github.com/EstebanPdN/dusklight-3ds/blob/a6f8ab0940578e69bac19b8479fc1ac39db24c50/Source/platforms/3ds/compile/devkitarm.cmake) | Native community 3DS port with a compatibility renderer; more direct model renderer remains a separate development route | Explicit platform boundary and diagnostic/release profiles; offline preparation; progressively replace bottlenecks |
| [IL2C](https://github.com/kekyo/IL2C/blob/96209edf60a4b11a8b4adc229b51786898571625/README.md) / [opcode matrix](https://github.com/kekyo/IL2C/blob/96209edf60a4b11a8b4adc229b51786898571625/docs/supported-opcodes.md) | Experimental ECMA-335-to-C translator for small environments, not an established Unity/3DS backend | Typed execution frames, object/reference ABI, per-opcode coverage and tests; documented gaps rule out assuming full substitution |
| [Unity 2017.3 IL2CPP documentation](https://docs.unity.cn/2017.3/Documentation/Manual/IL2CPP.html) | Official historical backend supported Nintendo 3DS: managed IL to C++ to native | Confirms the architectural route, not access to a licensed SDK or an automatic conversion of an installed PC game |
| [Mono static/full AOT design](https://github.com/dotnet/runtime/blob/main/docs/design/mono/aot.md) | Cross-AOT needs target runtime offsets, object registration and a full managed runtime | Candidate comparison only; ARM support is not proof of Horizon support |
| [nanoFramework architecture](https://docs.nanoframework.net/content/architecture/) | Compact CLR with hardware/platform adapters | Modular runtime, explicit memory constraints; not drop-in Unity compatibility |
| [Homebrodot](https://github.com/Homebrodot) / [Godot 4 3DS prototype](https://github.com/SeleDreams/godot-4-3ds) | Alternative native game engine targets; Godot 4 prototype describes headless scripting with unfinished renderer | Useful platform examples, but migration to another scripting language is not recompilation |
| [DevilutionX](https://github.com/diasurgical/DevilutionX/blob/080011e4c8ae82d07c943fa92561e26d920cae28/README.md) / [OpenLara releases](https://github.com/XProger/OpenLara/releases) | Existing source/engine ports to 3DS, not arbitrary Windows binary translation | Narrow platform adapters and separately supplied application data |
| [devkitPro 3DS examples](https://github.com/devkitPro/3ds-examples/blob/be2001fee08cf8ec7d3366e095e83f6f75da8942/templates/application/Makefile) / [Citro2D](https://github.com/devkitPro/citro2d/blob/147b02aae021da61b1f620446ad2892ecc45411e/README.md) | Native ARM11 build template, GPU 2D/atlas interfaces, input, audio and physics examples | Use supported hardware APIs rather than emulating a desktop graphics stack |
| [UnityPy](https://github.com/UnityPy-Org) / [AssetRipper](https://github.com/AssetRipper/AssetRipper) | Unity serialization analysis tools | Validate local, authorized metadata and reference integrity; neither provides Unity runtime execution |

The source files above are inspection references, not copied third-party source.
No license compatibility or performance guarantee is implied for importing a
dependency. The checked-in implementation is independently written.

## Native compiler configuration

For the homebrew SDK, compare the devkitPro application template, the pinned
Dusklight toolchain, and the NSMBWii makefile. The compatible baseline is ARMv6K,
mpcore tuning, VFP hard-float, soft thread-pointer handling, word relocations,
and optimization at O2. Link with the 3DS homebrew specifications and libctru.
Do not switch to ARMv7/NEON, desktop JIT, or unsafe fast-math. Use a separate
freestanding ARM1176 test build that links libgcc and no OS library.

Record actual compiler, SDK, ELF/MAP sizes and app mode per build. A 3DSX compile
does not prove the scene fits in a particular hardware memory mode. Measure
peak arena capacity, linear/GPU memory and per-frame time on the actual target.
Evaluate higher-memory packaging only if measured allocations require it.

## Decision

Keep the existing managed-IL-to-C path and add explicit, capability-scoped
native service interfaces. Avoid replacing the compiler wholesale or emulating
Windows/Direct3D on the console. Diagnostic execution can be blocked by one
external call; treating it as a success or returning a fabricated object
would hide the real missing dependency.

For a prototype graph, use immutable descriptors; allocate all native nodes,
then resolve typed references; reject invalid or unknown bindings; preserve
the template; roll back incomplete allocation. This two-stage approach is
consistent with the generic scene instantiation concepts in
[Unity's Instantiate API](https://docs.unity3d.com/530/Documentation/ScriptReference/Object.Instantiate.html)
and [Godot PackedScene](https://docs.godotengine.org/en/latest/classes/class_packedscene.html).
Hierarchy activation and callbacks are a separate boundary; see
[Unity 2017.3 execution order](https://docs.unity.cn/2017.3/Documentation/Manual/ExecutionOrder.html).

## Implemented reusable checkpoint

- AOT can lower the exact generic one-argument Instantiate signature when
  an explicitly audited local type has a registered prototype factory. It
  rejects a missing binding, wrong argument type, wrong assembly/signature,
  or unsupported type rather than assuming a factory exists.
- The single-threaded native arena materializes bounded immutable graphs and
  rewires their declared 32-bit internal edges. Invalid descriptors, stale
  generation keys, wrong type and exhausted capacity are rejected. Reference
  rows must be sorted by owner and field offset. No unbounded traversal,
  arbitrary pointer dereference, external refs, Unity lifecycle, GC, or asset
  decoding is supplied by the graph service.
- A fresh synthetic scene graph uses two custom nodes, a cyclic internal
  reference, two independent clones, and failed-allocation rollback checks.
  Test both direct call and a typed resource lookup followed by a clone.
- Host and ARM1176 CPU checks test the same source. A second asset-free 3DSX
  links the real graph implementation (rather than the historical fixture's
  mocked allocator); its Azahar run must write an explicit success marker.
- Interpretation: successful synthetic compilation or clone does not prove
  commercial application startup, scene loading, audio playback, GPU
  rendering or gameplay. A private metadata probe remains fail-closed unless
  a real factory is bound.

## Platform strategy after the generic runtime milestone

1. Validate factory, callback ordering and activation with authored synthetic
   scenes: require an explicit graph, registry, two valid clones and fixed
   tick behavior. No implicit fallback to guessed layouts.
2. Test rendering independently: Citro2D for sprite/atlas commands and
   Citro3D for shader-dependent operations; measure submissions, state changes
   and frame time. Preserve transparent draw order when batching.
3. Test audio, input, storage, timing and memory separately. Begin with a
   simple native single-threaded path; move work to separate cores only
   after profiling confirms the bottleneck and ownership/lifetime rules
   are validated.
4. Validate end-to-end load, scene transition, first frame, sustained update,
   responsive controls and memory use. Test on Azahar then on New 3DS. Track
   each milestone independently; a successful link or object count is not
   a playable scene.
